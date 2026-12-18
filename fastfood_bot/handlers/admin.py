import asyncio
import csv
import io
import logging
import random
import time
import os
from typing import Any
from datetime import datetime, date, timedelta
from aiogram import types, Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config import ADMIN_ID, WORKING_HOURS_START, WORKING_HOURS_END, COURIER_PHONE
from keyboards.admin_keyboard import (
    get_admin_keyboard, get_order_status_keyboard,
    STATUS_LABELS, get_status_label,
    get_stories_admin_menu_keyboard, get_stories_list_keyboard,
    get_story_detail_keyboard, get_story_type_keyboard,
    get_banners_admin_menu_keyboard
)
from utils.states import (
    AdminStates, AddProductStates, AdminProductStates, PromoCodeStates,
    AdminStoryStates, AdminBannerStates, AdminRomaDraftStates
)
from utils.instagram_sync import (
    get_all_stories, get_story_by_id, add_story, update_story,
    delete_story, get_all_banners, get_banner_by_id, add_banner,
    delete_banner, reset_stories_data, MEDIA_STORIES_DIR
)
from database.connection import get_db_pool
from database.crud import (
    get_categories, add_product, get_all_orders, get_order_by_id,
    get_order_items_detail, update_order_status, toggle_product_active,
    update_product_image, set_product_discount, remove_product_discount,
    get_today_stats, get_top_products, get_product, get_user_language,
    get_product_name, clear_cache, get_all_promo_codes, create_promo_code,
    delete_promo_code, toggle_promo_code, get_orders_for_export
)
from utils.i18n import get_text


def _is_admin(user_id: int) -> bool:
    if not ADMIN_ID:
        return False
    allowed = [a.strip() for a in ADMIN_ID.split(",") if a.strip()]
    return str(user_id) in allowed


def _progress_bar(current: int, total: int, length: int = 10) -> str:
    if total <= 0:
        return "░" * length + " 0%"
    ratio = min(1.0, max(0.0, current / total))
    filled = int(round(ratio * length))
    pct = int(round(ratio * 100))
    return ("▓" * filled) + ("░" * (length - filled)) + f" {pct}%"


def _uz_now_str() -> tuple:
    now_uz = datetime.utcnow() + timedelta(hours=5)
    is_open = WORKING_HOURS_START <= now_uz.hour < WORKING_HOURS_END
    status_badge = "🟢 Kafe ochiq" if is_open else "🔴 Kafe yopiq"
    return now_uz.strftime("%d.%m.%Y %H:%M"), status_badge


# ══════════════════════════════════════════════════════════════════════
# 0. /admin — KREATIV ADMIN BOSHQARUV MARKAZI
# ══════════════════════════════════════════════════════════════════════

async def _build_admin_dashboard_text() -> str:
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        users_count = await conn.fetchval("SELECT COUNT(*) FROM users") or 0
        pending_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'pending'") or 0
        prep_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'preparing'") or 0
        deliv_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'delivering'") or 0
        promos_cnt = await conn.fetchval("SELECT COUNT(*) FROM promo_codes WHERE is_active != 0") or 0

    today_orders, today_revenue = await get_today_stats()
    time_str, cafe_badge = _uz_now_str()

    return (
        f"👑 <b>ROMA PIZZA — ADMIN BOSHQARUV MARKAZI</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🕒 Toshkent vaqti: <b>{time_str}</b> | {cafe_badge}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ <b>JONLI PULS (BUGUN):</b>\n"
        f"  🛒 Bugungi buyurtmalar: <b>{today_orders} ta</b>\n"
        f"  💰 Bugungi tushum: <b>{today_revenue:,} so'm</b>\n"
        f"  👥 Jami mijozlar: <b>{users_count} nafar</b>\n"
        f"  🎟 Faol promokodlar: <b>{promos_cnt} ta</b>\n\n"
        f"🚦 <b>FAOL BUYURTMALAR HOLATI:</b>\n"
        f"  ⏳ Kutilmoqda: <b>{pending_cnt}</b> | 🍳 Oshxonada: <b>{prep_cnt}</b> | 🛵 Yo'lda: <b>{deliv_cnt}</b>\n\n"
        f"🧭 <b>BO'LIMLAR YO'RIQNOMASI:</b>\n"
        f"  📦 <b>Buyurtmalar</b> — barcha buyurtmalarni filtrlash va boshqarish\n"
        f"  📊 <b>Statistika</b> — chuqur moliyaviy tahlil, reyting va TOP-5 taomlar\n"
        f"  📢 <b>Xabar tarqatish</b> — mijozlarga kreativ reklama / aksiya yuborish\n"
        f"  ➕ <b>Mahsulot qo'shish</b> — yangi taomni 5 qadamda menyuga kiritish\n"
        f"  🎟 <b>Promo kodlar</b> — kuponlar yaratish, muzlatish va e'lon qilish\n"
        f"  📥 <b>Hisobot (CSV)</b> — Excel/CSV buxgalteriya hisobotlari va mijozlar bazasi\n"
        f"  🛠 <b>Admin menyu / Menyu boshqaruvi</b> — narx, rasm va chegirmalar"
    )


def _get_admin_dashboard_inline() -> InlineKeyboardMarkup:
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🔥 Faol buyurtmalar", callback_data="adm_ordfilter_active"),
        InlineKeyboardButton("📊 Tezkor statistika", callback_data="adm_stats_refresh"),
    )
    markup.add(
        InlineKeyboardButton("🎬 Stories & Reels boshqaruvi", callback_data="adm_stories_menu"),
        InlineKeyboardButton("🎲 Tezkor VIP Promo", callback_data="promo_random"),
    )
    markup.add(
        InlineKeyboardButton("🔄 @romapizza_bukhara dan sinxronlash", callback_data="adm_roma_sync"),
        InlineKeyboardButton("📋 Kutilayotgan importlar (Draft)", callback_data="adm_roma_drafts"),
    )
    markup.add(
        InlineKeyboardButton("🔄 Panelni yangilash", callback_data="adm_dash_refresh"),
    )
    return markup


async def cmd_admin(message: types.Message, state: FSMContext = None):
    if not _is_admin(message.from_user.id):
        return
    if state:
        await state.finish()
    lang = await get_user_language(message.from_user.id)
    text = await _build_admin_dashboard_text()
    await message.answer(
        text,
        reply_markup=get_admin_keyboard(lang),
        parse_mode="HTML"
    )
    await message.answer(
        "👇 <i>Tezkor amallar:</i>",
        reply_markup=_get_admin_dashboard_inline(),
        parse_mode="HTML"
    )


async def admin_dash_refresh_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    text = await _build_admin_dashboard_text()
    try:
        await call.message.edit_text(
            text + "\n\n👇 <i>Tezkor amallar:</i>",
            reply_markup=_get_admin_dashboard_inline(),
            parse_mode="HTML"
        )
    except Exception:
        pass
    await call.answer("🔄 Ma'lumotlar yangilandi!")


# ══════════════════════════════════════════════════════════════════════
# 1. 📊 STATISTIKA — KREATIV BIZNES ANALITIKA VA REYTING PANELI
# ══════════════════════════════════════════════════════════════════════

async def _build_creative_stats_text() -> tuple:
    pool = await get_db_pool()
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    month_ago = (date.today() - timedelta(days=30)).isoformat()

    async with pool.acquire() as conn:
        users_count = await conn.fetchval("SELECT COUNT(*) FROM users") or 0
        orders_count = await conn.fetchval("SELECT COUNT(*) FROM orders") or 0
        total_revenue = await conn.fetchval(
            "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status != 'cancelled'"
        ) or 0

        pending_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'pending'") or 0
        prep_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'preparing'") or 0
        deliv_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'delivering'") or 0
        comp_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'completed'") or 0
        canc_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'cancelled'") or 0

        week_orders = await conn.fetchval(
            "SELECT COUNT(*) FROM orders WHERE created_at >= $1 AND status != 'cancelled'", week_ago
        ) or 0
        week_rev = await conn.fetchval(
            "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE created_at >= $1 AND status != 'cancelled'", week_ago
        ) or 0

        month_orders = await conn.fetchval(
            "SELECT COUNT(*) FROM orders WHERE created_at >= $1 AND status != 'cancelled'", month_ago
        ) or 0
        month_rev = await conn.fetchval(
            "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE created_at >= $1 AND status != 'cancelled'", month_ago
        ) or 0

        dlv_orders = await conn.fetchval(
            "SELECT COUNT(*) FROM orders WHERE delivery_type = 'delivery'"
        ) or 0
        eatin_orders = await conn.fetchval(
            "SELECT COUNT(*) FROM orders WHERE delivery_type = 'eat_in'"
        ) or 0

        try:
            avg_rating = await conn.fetchval("SELECT AVG(rating) FROM order_ratings")
            ratings_cnt = await conn.fetchval("SELECT COUNT(*) FROM order_ratings") or 0
        except Exception:
            avg_rating, ratings_cnt = None, 0

    today_orders, today_revenue = await get_today_stats()
    top = await get_top_products(5)

    valid_orders = max(1, orders_count - canc_cnt)
    avg_check = int(total_revenue / valid_orders) if orders_count > 0 else 0

    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    top_text = ""
    if top:
        for i, p in enumerate(top):
            p_d = dict(p)
            medal = medals[i] if i < len(medals) else "▫️"
            qty = p_d.get("total_qty") or 0
            rev = p_d.get("total_sum") or 0
            rev_str = f" ({rev:,} so'm)" if rev else ""
            top_text += f"  {medal} <b>{p_d['name']}</b> — {qty} dona{rev_str}\n"
    else:
        top_text = "  <i>Hozircha sotuvlar tarixi yo'q</i>\n"

    rating_str = f"⭐ <b>{avg_rating:.1f} / 5.0</b> ({ratings_cnt} ta baho)" if avg_rating else "⭐ <i>Hali baholanmagan</i>"
    dlv_bar = _progress_bar(dlv_orders, max(1, orders_count), 10)
    comp_bar = _progress_bar(comp_cnt, max(1, orders_count), 10)

    text = (
        f"📊 <b>ROMA PIZZA — BIZNES ANALITIKA MARKAZI</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Jami mijozlar: <b>{users_count:,} nafar</b>\n"
        f"📦 Jami buyurtmalar: <b>{orders_count:,} ta</b>\n"
        f"💎 Umumiy oborot: <b>{total_revenue:,} so'm</b>\n"
        f"🧾 O'rtacha chek: <b>{avg_check:,} so'm</b>\n"
        f"🌟 Mijozlar mamnuniyati: {rating_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📅 <b>DAVRLAR BO'YICHA DAROMAD:</b>\n"
        f"  ☀️ <b>Bugun:</b> {today_orders} ta buyurtma — <b>{today_revenue:,} so'm</b>\n"
        f"  📆 <b>Oxirgi 7 kun:</b> {week_orders} ta — <b>{week_rev:,} so'm</b>\n"
        f"  🗓 <b>Oxirgi 30 kun:</b> {month_orders} ta — <b>{month_rev:,} so'm</b>\n\n"
        f"🚦 <b>BUYURTMALAR HOLATI:</b>\n"
        f"  ⏳ Kutilmoqda: <b>{pending_cnt}</b> | 🍳 Tayyorlanmoqda: <b>{prep_cnt}</b>\n"
        f"  🛵 Yetkazilmoqda: <b>{deliv_cnt}</b> | ✅ Tugallangan: <b>{comp_cnt}</b> | ❌ Bekor: <b>{canc_cnt}</b>\n"
        f"  📈 Muvaffaqiyat darajasi: <code>{comp_bar}</code>\n\n"
        f"🛵 <b>YETKAZIB BERISH ULUSHI:</b>\n"
        f"  🛵 Yetkazish: <b>{dlv_orders}</b> | 🍽 Shu yerda: <b>{eatin_orders}</b>\n"
        f"  📊 Nisbat: <code>{dlv_bar}</code>\n\n"
        f"🏆 <b>TOP-5 XIT TAOMLAR (BESTSELLERLAR):</b>\n"
        f"{top_text}"
    )

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🔄 Yangilash", callback_data="adm_stats_refresh"),
        InlineKeyboardButton("💬 Mijozlar fikrlari", callback_data="adm_stats_feedbacks"),
    )
    markup.add(
        InlineKeyboardButton("📥 CSV Hisobotni yuklash", callback_data="csv_exp_all"),
    )
    return text, markup


async def stats_handler(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    text, markup = await _build_creative_stats_text()
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


async def admin_stats_refresh_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    text, markup = await _build_creative_stats_text()
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await call.answer("📊 Statistika yangilandi!")


async def admin_stats_feedbacks_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            rows = await conn.fetch(
                "SELECT r.*, u.full_name FROM order_ratings r "
                "LEFT JOIN users u ON r.user_id = u.user_id "
                "ORDER BY r.created_at DESC LIMIT 10"
            )
        except Exception:
            rows = []

    if not rows:
        await call.answer("ℹ️ Hozircha mijozlardan izohli baholar kelib tushmagan.", show_alert=True)
        return

    text = "💬 <b>SO'NGGI 10 TA MIJOZ BAHOSI VA FIKRLARI:</b>\n━━━━━━━━━━━━━━━━━━━━━━\n\n"
    for r in rows:
        rd = dict(r)
        stars = "⭐" * int(rd.get("rating") or 5)
        name = rd.get("full_name") or "Mijoz"
        comment = rd.get("comment") or "<i>Izoh qoldirilmagan</i>"
        oid = rd.get("order_id") or "—"
        text += f"🧾 <b>Buyurtma #{oid}</b> | 👤 {name}\n{stars}\n💭 {comment}\n\n"

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("⬅️ Statistikaga qaytish", callback_data="adm_stats_refresh"))
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


# ══════════════════════════════════════════════════════════════════════
# 2. 📢 XABAR TARQATISH — KREATIV MARKETING VA E'LONLAR STUDIYASI
# ══════════════════════════════════════════════════════════════════════

async def start_broadcast(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        users_count = await conn.fetchval("SELECT COUNT(*) FROM users") or 0

    await AdminStates.broadcast_message.set()
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_bcast_cancel"))

    await message.answer(
        f"📢 <b>ROMA PIZZA — MARKETING VA E'LONLAR STUDIYASI</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Qabul qiluvchilar auditoriyasi: <b>{users_count} nafar mijoz</b>\n\n"
        f"✨ <b>Qo'llab-quvvatlanadigan formatlar:</b>\n"
        f"  • 📝 Oddiy yoki HTML formatdagi matn\n"
        f"  • 🖼 Rasm + chiroyli izoh (caption)\n"
        f"  • 🎥 Video yoki GIF animatsiya\n"
        f"  • 🎙 Ovozli xabar (Voice)\n\n"
        f"💡 <i>Xabaringizni hozir yuboring va u barcha mijozlarga darhol yetkaziladi!</i>\n"
        f"<i>Bekor qilish uchun pastdagi tugmani bosing yoki /bekor deb yozing.</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def cancel_broadcast_cb(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    await state.finish()
    try:
        await call.message.edit_text("❌ <b>Xabar tarqatish bekor qilindi.</b>", parse_mode="HTML")
    except Exception:
        pass
    await call.answer("Bekor qilindi")


async def send_broadcast(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        await state.finish()
        return

    if message.text and message.text.strip().lower() in ("/bekor", "/cancel", "⬅️ asosiy menu", "⬅️ главное меню", "⬅️ main menu"):
        await state.finish()
        lang = await get_user_language(message.from_user.id)
        await message.answer("❌ <b>Xabar tarqatish bekor qilindi.</b>", reply_markup=get_admin_keyboard(lang), parse_mode="HTML")
        return

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        users = await conn.fetch("SELECT user_id FROM users")

    total_users = len(users)
    status_msg = await message.answer(
        f"🚀 <b>Xabar tarqatish boshlandi...</b>\n"
        f"👥 Jami auditoriya: <b>{total_users} ta</b>",
        parse_mode="HTML"
    )

    start_ts = time.time()
    sent_count = 0
    failed_count = 0

    text = message.html_text or message.caption or message.text or ""
    photo = message.photo[-1].file_id if message.photo else None
    video = message.video.file_id if message.video else None
    voice = message.voice.file_id if message.voice else None

    for i, user in enumerate(users):
        uid = user['user_id']
        try:
            if photo:
                await message.bot.send_photo(uid, photo, caption=text, parse_mode="HTML")
            elif video:
                await message.bot.send_video(uid, video, caption=text, parse_mode="HTML")
            elif voice:
                await message.bot.send_voice(uid, voice, caption=text, parse_mode="HTML")
            else:
                await message.bot.send_message(uid, text, parse_mode="HTML")
            sent_count += 1
        except Exception:
            failed_count += 1

        if (i + 1) % 20 == 0:
            await asyncio.sleep(0.8)

    elapsed = round(time.time() - start_ts, 1)
    bar = _progress_bar(sent_count, max(1, total_users), 10)
    await state.finish()

    report_text = (
        f"✅ <b>XABAR TARQATISH MUVAFFAQIYATLI YAKUNLANDI!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 Natija: <code>{bar}</code>\n"
        f"✅ Yetkazildi: <b>{sent_count} nafar mijozga</b>\n"
        f"🚫 Yetib bormadi (bloklagan): <b>{failed_count} ta</b>\n"
        f"⏱ Sarflangan vaqt: <b>{elapsed} soniya</b>"
    )
    try:
        await status_msg.edit_text(report_text, parse_mode="HTML")
    except Exception:
        await message.answer(report_text, parse_mode="HTML")


# ══════════════════════════════════════════════════════════════════════
# 3. 📦 BUYURTMALAR — KREATIV BUYURTMALAR BOSHQARUV PANELI
# ══════════════════════════════════════════════════════════════════════

async def admin_orders(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    await _show_orders_list(message)


async def _show_orders_list(message, status_filter=None):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        pending_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'pending'") or 0
        prep_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'preparing'") or 0
        deliv_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'delivering'") or 0
        comp_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'completed'") or 0
        canc_cnt = await conn.fetchval("SELECT COUNT(*) FROM orders WHERE status = 'cancelled'") or 0

        if status_filter == "active":
            orders = await conn.fetch(
                "SELECT o.*, u.full_name, u.username FROM orders o "
                "LEFT JOIN users u ON o.user_id = u.user_id "
                "WHERE o.status IN ('pending', 'preparing', 'delivering') "
                "ORDER BY o.created_at DESC LIMIT 20"
            )
        elif status_filter:
            orders = await get_all_orders(status=status_filter, limit=20)
        else:
            orders = await get_all_orders(status=None, limit=20)

    active_total = pending_cnt + prep_cnt + deliv_cnt
    filter_titles = {
        None: "📦 BARCHA BUYURTMALAR",
        "active": f"🔥 FAOL BUYURTMALAR ({active_total})",
        "pending": f"⏳ KUTILAYOTGAN BUYURTMALAR ({pending_cnt})",
        "preparing": f"🍳 TAYYORLANAYOTGAN BUYURTMALAR ({prep_cnt})",
        "delivering": f"🛵 YETKAZILAYOTGAN BUYURTMALAR ({deliv_cnt})",
        "completed": f"✅ TUGALLANGAN BUYURTMALAR ({comp_cnt})",
        "cancelled": f"❌ BEKOR QILINGAN BUYURTMALAR ({canc_cnt})",
    }
    title = filter_titles.get(status_filter, "📦 BUYURTMALAR")

    markup = InlineKeyboardMarkup(row_width=2)

    if orders:
        for o in orders:
            od = dict(o)
            oid = od['id']
            st = od.get('status') or 'pending'
            st_icon = {
                'pending': '⏳',
                'preparing': '🍳',
                'delivering': '🛵',
                'completed': '✅',
                'cancelled': '❌',
            }.get(st, '⏳')
            dlv_icon = "🍽" if od.get('delivery_type') == 'eat_in' else "🛵"
            name = od.get('full_name') or "Mijoz"
            amt = od.get('total_amount') or 0
            btn_label = f"{st_icon} #{oid} | {dlv_icon} {name[:14]} | {amt:,} so'm"
            markup.row(InlineKeyboardButton(btn_label, callback_data=f"adm_order_{oid}"))

    # Filter tugmalari
    markup.row(
        InlineKeyboardButton(f"🔥 Faol ({active_total})", callback_data="adm_ordfilter_active"),
        InlineKeyboardButton(f"⏳ Kutilmoqda ({pending_cnt})", callback_data="adm_ordfilter_pending"),
    )
    markup.row(
        InlineKeyboardButton(f"🍳 Oshxonada ({prep_cnt})", callback_data="adm_ordfilter_preparing"),
        InlineKeyboardButton(f"🛵 Yo'lda ({deliv_cnt})", callback_data="adm_ordfilter_delivering"),
    )
    markup.row(
        InlineKeyboardButton(f"✅ Tugallangan ({comp_cnt})", callback_data="adm_ordfilter_completed"),
        InlineKeyboardButton(f"❌ Bekor ({canc_cnt})", callback_data="adm_ordfilter_cancelled"),
    )
    markup.row(
        InlineKeyboardButton("📦 Barchasini ko'rish", callback_data="adm_ordfilter_all"),
    )

    if not orders:
        text = (
            f"<b>{title}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📭 <i>Ushbu bo'limda hozircha buyurtmalar yo'q.</i>\n\n"
            f"👇 Boshqa holatdagi buyurtmalarni ko'rish uchun filtrni tanlang:"
        )
    else:
        sum_listed = sum((dict(x).get('total_amount') or 0) for x in orders)
        text = (
            f"<b>{title}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📋 Ro'yxatda: <b>{len(orders)} ta</b> | 💰 Jami: <b>{sum_listed:,} so'm</b>\n"
            f"⏳ Kutilmoqda: <b>{pending_cnt}</b> | 🍳 Oshxonada: <b>{prep_cnt}</b> | 🛵 Yo'lda: <b>{deliv_cnt}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👇 <i>Batafsil ko'rish va holatini o'zgartirish uchun buyurtma ustiga bosing:</i>"
        )

    await message.answer(text, reply_markup=markup, parse_mode="HTML")


async def admin_order_filter(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    status = call.data.split("_")[2]
    try:
        await call.message.delete()
    except Exception:
        pass
    if status == "all":
        await _show_orders_list(call.message, status_filter=None)
    else:
        await _show_orders_list(call.message, status_filter=status)
    await call.answer()


async def admin_order_detail(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    order_id = int(call.data.split("_")[2])
    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("Buyurtma topilmadi.", show_alert=True)
        return

    order = dict(order_row)
    items = await get_order_items_detail(order_id)
    status = order.get('status') or 'pending'
    created = order.get('created_at')
    date_str = created.strftime('%Y-%m-%d %H:%M') if hasattr(created, 'strftime') else str(created)[:16]

    items_text = ""
    items_subtotal = 0
    lang = await get_user_language(call.from_user.id)
    for it in items:
        it_d = dict(it)
        qty = it_d.get('quantity', 1)
        price = it_d.get('price_at_time') or it_d.get('price') or 0
        items_subtotal += price * qty
        items_text += f"  ▫️ {get_product_name(it_d, lang)} × {qty} = <b>{price * qty:,} so'm</b>\n"

    note = order.get('note')
    note_text = f"\n📝 <b>Izoh:</b> <i>{note}</i>" if note else ""

    promo_code = order.get('promo_code')
    discount_amt = order.get('discount_amount') or 0
    promo_text = ""
    if discount_amt > 0:
        promo_text = (
            f"\n💵 <b>Mahsulotlar narxi:</b> {items_subtotal:,} so'm"
            f"\n🎟 <b>Promokod ({promo_code or 'PROMO'}):</b> -{discount_amt:,} so'm"
        )

    username_display = f"(@{order['username']})" if order.get('username') else ""
    phone_display = order.get('phone_number') or '—'
    from utils.helpers import resolve_human_address
    addr_display = await resolve_human_address(
        order.get('delivery_address'),
        order.get('latitude'),
        order.get('longitude'),
    ) if order.get('delivery_type') != 'eat_in' else (order.get('delivery_address') or '—')
    dlv_label = "🍽 Shu yerda" if order.get('delivery_type') == 'eat_in' else "🛵 Yetkazib berish"
    pay_method = order.get('payment_method') or "Naqd"

    text = (
        f"📋 <b>BUYURTMA TAFSILOTI #{order['id']}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🚦 <b>Holat:</b> {STATUS_LABELS.get(status, status)}\n"
        f"📅 <b>Sana:</b> {date_str}\n"
        f"👤 <b>Mijoz:</b> {order.get('full_name') or '—'} {username_display}\n"
        f"📞 <b>Telefon:</b> {phone_display}\n"
        f"🚀 <b>Turi:</b> {dlv_label}\n"
        f"📍 <b>Manzil:</b> {addr_display}\n"
        f"💳 <b>To'lov:</b> {pay_method}"
        f"{note_text}\n\n"
        f"🍛 <b>Buyurtma tarkibi:</b>\n{items_text}"
        f"{promo_text}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>JAMI SUMMA: {order.get('total_amount', 0):,} so'm</b>"
    )

    markup = get_order_status_keyboard(order_id, status, lang)
    if order.get('latitude') and order.get('longitude'):
        markup.add(InlineKeyboardButton("📍 Xaritada ko'rish (Lokatsiya)", callback_data=f"adm_ordloc_{order_id}"))

    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_order_location_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    order_id = int(call.data.split("_")[2])
    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("Buyurtma topilmadi", show_alert=True)
        return
    order = dict(order_row)
    lat = order.get("latitude")
    lon = order.get("longitude")
    if not lat or not lon:
        await call.answer("Bu buyurtmada GPS lokatsiya mavjud emas", show_alert=True)
        return
    await call.message.answer_location(latitude=float(lat), longitude=float(lon))
    await call.answer("📍 Lokatsiya yuborildi!")


async def admin_change_order_status(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    parts = call.data.split("_")
    order_id = int(parts[2])
    new_status = parts[3]

    prev_row = await get_order_by_id(order_id)
    prev_status = dict(prev_row).get("status") if prev_row else "pending"

    await update_order_status(order_id, new_status)
    await call.answer(f"✅ Holat o'zgartirildi: {STATUS_LABELS.get(new_status, new_status)}", show_alert=True)

    order_row = await get_order_by_id(order_id)
    if order_row:
        order = dict(order_row)
        user_id = order['user_id']
        user_lang = await get_user_language(user_id)

        # Agar kutilayotgan buyurtma 'preparing' qilinsa, yetkazish kanaliga ham yuboramiz
        if prev_status == "pending" and new_status == "preparing":
            from utils.helpers import send_accepted_order_to_delivery_channel
            asyncio.create_task(send_accepted_order_to_delivery_channel(call.bot, order_id))

        from handlers.order_tracking import send_order_status_update
        asyncio.create_task(send_order_status_update(
            bot=call.bot,
            user_id=user_id,
            order_id=order_id,
            new_status=new_status,
            lang=user_lang,
            delivery_type=order.get('delivery_type', 'delivery'),
            courier_phone=COURIER_PHONE if new_status == "delivering" else None,
        ))

        if new_status == "completed":
            from handlers.feedback import send_feedback_request

            async def _send_fb_delayed():
                await asyncio.sleep(3)
                await send_feedback_request(call.bot, user_id, order_id, user_lang)

            asyncio.create_task(_send_fb_delayed())

    call.data = f"adm_order_{order_id}"
    await admin_order_detail(call)


async def admin_orders_back(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    try:
        await call.message.delete()
    except Exception:
        pass
    await _show_orders_list(call.message)
    await call.answer()


# ══════════════════════════════════════════════════════════════════════
# 4. ➕ MAHSULOT QO'SHISH — KREATIV 5-BOSQICHLI TAOM KONSTRUKTORI
# ══════════════════════════════════════════════════════════════════════

async def admin_start_add_product(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    categories = await get_categories()
    if not categories:
        await message.answer("⚠️ Kategoriyalar yo'q.")
        return
    markup = InlineKeyboardMarkup(row_width=2)
    for cat in categories:
        cd = dict(cat)
        markup.insert(InlineKeyboardButton(
            f"{cd.get('emoji') or '🍽'} {cd['name']}",
            callback_data=f"adm_addprod_cat_{cd['id']}"
        ))
    markup.add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_addprod_cancel"))
    await AddProductStates.waiting_category.set()
    await message.answer(
        "➕ <b>YANGI TAOM KONSTRUKTORI</b>\n"
        "<code>[██░░░░░░░░] 1/5 qadam</code>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "📂 <b>1-qadam:</b> Taom qaysi kategoriyaga qo'shilsin?",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def admin_addprod_category(call: types.CallbackQuery, state: FSMContext):
    cat_id = int(call.data.split("_")[3])
    await state.update_data(category_id=cat_id)
    await AddProductStates.waiting_name.set()
    await call.message.edit_text(
        "➕ <b>YANGI TAOM KONSTRUKTORI</b>\n"
        "<code>[████░░░░░░] 2/5 qadam</code>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "✍️ <b>2-qadam:</b> Mahsulotning <b>nomini</b> yozing (masalan: <i>Double Roma Pizza</i>):\n\n"
        "<i>Bekor qilish uchun: /bekor</i>",
        parse_mode="HTML"
    )
    await call.answer()


async def admin_addprod_name(message: types.Message, state: FSMContext):
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer("❌ Bekor qilindi.", reply_markup=get_admin_keyboard())
        return
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("⚠️ Nom kamida 2 ta harfdan iborat bo'lishi kerak. Qaytadan yozing:")
        return
    await state.update_data(name=name)
    await AddProductStates.waiting_price.set()
    await message.answer(
        f"➕ <b>YANGI TAOM KONSTRUKTORI</b>\n"
        f"<code>[██████░░░░] 3/5 qadam</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Taom nomi: <b>{name}</b>\n\n"
        f"💰 <b>3-qadam:</b> Taom <b>narxini</b> yozing (so'mda, masalan: <code>38000</code>):",
        parse_mode="HTML"
    )


async def admin_addprod_price(message: types.Message, state: FSMContext):
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer("❌ Bekor qilindi.", reply_markup=get_admin_keyboard())
        return
    try:
        price = int(message.text.strip().replace(" ", "").replace(",", ""))
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Iltimos, musbat son kiriting (masalan: 35000):")
        return
    await state.update_data(price=price)
    await AddProductStates.waiting_description.set()
    await message.answer(
        f"➕ <b>YANGI TAOM KONSTRUKTORI</b>\n"
        f"<code>[████████░░] 4/5 qadam</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Narxi: <b>{price:,} so'm</b>\n\n"
        f"📝 <b>4-qadam:</b> Taom tarkibi va ishtahani ochuvchi <b>tavsif</b> yozing\n"
        f"<i>(O'tkazib yuborish uchun <code>-</code> yuboring):</i>",
        parse_mode="HTML"
    )


async def admin_addprod_description(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    desc = "" if message.text.strip() == "-" else message.text.strip()
    await state.update_data(description=desc)
    await AddProductStates.waiting_name_ru.set()

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("⏭ Tarjimalarni o'tkazib rasmga o'tish", callback_data="adm_addprod_skiptrans"))

    await message.answer(
        get_text("ask_name_ru", lang) + "\n\n👇 <i>Yoki tarjima bosqichlarini 1 bosishda o'tkazib yuboring:</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def admin_addprod_skip_trans_cb(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    await AddProductStates.waiting_image.set()
    await call.message.edit_text(
        "➕ <b>YANGI TAOM KONSTRUKTORI</b>\n"
        "<code>[██████████] 5/5 qadam</code>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🖼 <b>5-qadam:</b> Taom <b>rasmini</b> yuboring (Telegram rasm yoki URL manzil, rasmsiz saqlash uchun <code>-</code> yozing):",
        parse_mode="HTML"
    )
    await call.answer("Tarjimalar o'tkazib yuborildi")


async def admin_addprod_name_ru(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(name_ru=val)
    await AddProductStates.waiting_name_en.set()
    await message.answer(get_text("ask_name_en", lang), parse_mode="HTML")


async def admin_addprod_name_en(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(name_en=val)
    await AddProductStates.waiting_desc_ru.set()
    await message.answer(get_text("ask_desc_ru", lang), parse_mode="HTML")


async def admin_addprod_desc_ru(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(desc_ru=val)
    await AddProductStates.waiting_desc_en.set()
    await message.answer(get_text("ask_desc_en", lang), parse_mode="HTML")


async def admin_addprod_desc_en(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(desc_en=val)
    await AddProductStates.waiting_image.set()
    await message.answer("🖼 <b>Rasm</b> yuboring yoki URL yozing (tire = rasmsiz):", parse_mode="HTML")


async def admin_addprod_image(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text and message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang), reply_markup=get_admin_keyboard(lang))
        return
    image_url = None
    if message.photo:
        image_url = message.photo[-1].file_id
    elif message.text and message.text.strip() != "-":
        image_url = message.text.strip()
    data = await state.get_data()
    pid = await add_product(
        data["category_id"], data["name"], data["price"],
        data.get("description", ""), image_url,
        name_ru=data.get("name_ru"),
        name_en=data.get("name_en"),
        description_ru=data.get("desc_ru"),
        description_en=data.get("desc_en"),
    )
    await state.finish()

    quick_kb = InlineKeyboardMarkup(row_width=2)
    quick_kb.add(
        InlineKeyboardButton("🏷 Chegirma qo'yish", callback_data=f"admin_discount_{pid}"),
        InlineKeyboardButton("🖼 Rasmni yangilash", callback_data=f"admin_image_{pid}"),
    )

    await message.answer(
        f"🎉 <b>YANGI TAOM MENYUGA QO'SHILDI!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 ID: <b>#{pid}</b>\n"
        f"🍔 Nomi: <b>{data['name']}</b>\n"
        f"💰 Narxi: <b>{data['price']:,} so'm</b>\n"
        f"📝 Tavsif: <i>{data.get('description') or '—'}</i>\n"
        f"🖼 Rasm: {'✅ Yuklandi' if image_url else '—'}",
        parse_mode="HTML",
        reply_markup=get_admin_keyboard(lang)
    )
    await message.answer("👇 <i>Qo'shimcha tezkor sozlamalar:</i>", reply_markup=quick_kb, parse_mode="HTML")
    logging.info(f"Admin {message.from_user.id} mahsulot qo'shdi #{pid}")


async def admin_addprod_cancel(call: types.CallbackQuery, state: FSMContext):
    await state.finish()
    await call.message.edit_text("❌ Mahsulot qo'shish bekor qilindi.")
    await call.answer()


# ── Admin menyu: rasm almashish / chegirma / yashirish / tarjima ─────

async def admin_image_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    pid = int(call.data.split("_")[2])
    lang = await get_user_language(call.from_user.id)
    await state.update_data(admin_image_product_id=pid)
    await AdminProductStates.waiting_new_image.set()
    await call.message.answer(get_text("admin_image_ask", lang), parse_mode="HTML")
    await call.answer()


async def admin_image_receive(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text and message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    image_url = None
    if message.photo:
        image_url = message.photo[-1].file_id
    elif message.text:
        image_url = message.text.strip()
    if not image_url:
        await message.answer(get_text("admin_image_invalid", lang))
        return
    data = await state.get_data()
    pid = data["admin_image_product_id"]
    await update_product_image(pid, image_url)
    await state.finish()
    await message.answer(get_text("admin_image_updated", lang), parse_mode="HTML")


async def admin_discount_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    pid = int(call.data.split("_")[2])
    product = await get_product(pid)
    lang = await get_user_language(call.from_user.id)
    if not product:
        await call.answer(get_text("discount_not_found", lang), show_alert=True)
        return
    prod_d = dict(product)
    old_price = prod_d.get('old_price')
    if old_price and old_price > prod_d['price']:
        await remove_product_discount(pid)
        await call.answer(get_text("discount_removed", lang), show_alert=True)
        return
    await state.update_data(admin_discount_product_id=pid)
    await AdminProductStates.waiting_discount_price.set()
    await call.message.answer(
        get_text("discount_ask_price", lang, name=prod_d['name'], price=prod_d['price']),
        parse_mode="HTML"
    )
    await call.answer()


async def admin_discount_receive(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    try:
        new_price = int(message.text.strip().replace(" ", "").replace(",", ""))
        if new_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer(get_text("discount_invalid_price", lang))
        return
    data = await state.get_data()
    pid = data["admin_discount_product_id"]
    await set_product_discount(pid, new_price)
    await state.finish()
    await message.answer(get_text("discount_set", lang, price=new_price), parse_mode="HTML")


async def admin_toggle_product(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    pid = int(call.data.split("_")[2])
    lang = await get_user_language(call.from_user.id)
    new_status = await toggle_product_active(pid)
    if new_status is not None:
        key = "toggle_shown" if new_status else "toggle_hidden"
        await call.answer(get_text(key, lang), show_alert=True)
    else:
        await call.answer(get_text("toggle_error", lang), show_alert=True)


async def admin_translate_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    pid = int(call.data.split("_")[2])
    product = await get_product(pid)
    lang = await get_user_language(call.from_user.id)
    if not product:
        await call.answer(get_text("product_not_found", lang), show_alert=True)
        return
    await state.update_data(admin_trans_product_id=pid)
    await AdminProductStates.waiting_trans_name_ru.set()
    await call.message.answer(
        get_text("trans_start", lang, name=product['name']) + "\n\n"
        + get_text("ask_name_ru", lang),
        parse_mode="HTML"
    )
    await call.answer()


async def admin_trans_name_ru(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(trans_name_ru=val)
    await AdminProductStates.waiting_trans_name_en.set()
    await message.answer(get_text("ask_name_en", lang), parse_mode="HTML")


async def admin_trans_name_en(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(trans_name_en=val)
    await AdminProductStates.waiting_trans_desc_ru.set()
    await message.answer(get_text("ask_desc_ru", lang), parse_mode="HTML")


async def admin_trans_desc_ru(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    await state.update_data(trans_desc_ru=val)
    await AdminProductStates.waiting_trans_desc_en.set()
    await message.answer(get_text("ask_desc_en", lang), parse_mode="HTML")


async def admin_trans_desc_en(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer(get_text("admin_cancelled", lang))
        return
    val = None if message.text.strip() == "-" else message.text.strip()
    data = await state.get_data()
    pid = data["admin_trans_product_id"]
    name_ru = data.get("trans_name_ru")
    name_en = data.get("trans_name_en")
    desc_ru = data.get("trans_desc_ru")
    desc_en = val

    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """UPDATE products
                   SET name_ru = COALESCE($1, name_ru),
                       name_en = COALESCE($2, name_en),
                       description_ru = COALESCE($3, description_ru),
                       description_en = COALESCE($4, description_en)
                   WHERE id = $5""",
                name_ru, name_en, desc_ru, desc_en, pid
            )
        clear_cache()
        await state.finish()
        await message.answer(
            get_text("trans_saved", lang,
                     name_ru=name_ru or "—",
                     name_en=name_en or "—"),
            parse_mode="HTML"
        )
    except Exception as e:
        await state.finish()
        logging.error(f"Tarjima saqlash xatosi: {e}")
        await message.answer(get_text("trans_error", lang))


# ══════════════════════════════════════════════════════════════════════
# 5. 🎟 PROMO KODLAR — KREATIV AKSIYALAR VA KUPONLAR MARKAZI
# ══════════════════════════════════════════════════════════════════════

async def _build_promo_list_view():
    codes = await get_all_promo_codes()
    markup = InlineKeyboardMarkup(row_width=2)

    if not codes:
        text = (
            "🎟 <b>ROMA PIZZA — PROMOKODLAR VA AKSIYALAR MARKAZI</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "📭 <i>Hozircha promokodlar yaratilmagan.</i>\n\n"
            "💡 Mijozlarni jalb qilish uchun yangi promokod yarating yoki 1 bosishda VIP kupon generatsiya qiling!"
        )
        markup.add(
            InlineKeyboardButton("➕ Yangi kod yaratish", callback_data="promo_create"),
            InlineKeyboardButton("🎲 Avto VIP-Promo (20%)", callback_data="promo_random"),
        )
        return text, markup

    text = (
        "🎟 <b>DARXAN BURGER — PROMOKODLAR VA AKSIYALAR MARKAZI</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
    )
    for c in codes:
        cd = dict(c)
        code_str = cd['code']
        pct = cd['discount_percent']
        used = cd.get('used_count') or 0
        max_u = cd.get('max_uses') or 0
        is_act = bool(cd.get('is_active', True))

        if not is_act:
            status_badge = "⏸ To'xtatilgan"
        elif max_u > 0 and used >= max_u:
            status_badge = "🏁 Limit to'lgan"
        else:
            status_badge = "🟢 Faol"

        uses_str = f"{used}/{max_u}" if max_u > 0 else f"{used}/∞"
        text += (
            f"🎫 Kod: <code>{code_str}</code> — <b>-{pct}%</b>\n"
            f"   📊 Holat: {status_badge} | 🔢 Ishlatildi: <b>{uses_str}</b>\n\n"
        )
        toggle_lbl = f"⏸ {code_str}" if is_act else f"▶️ {code_str}"
        markup.row(
            InlineKeyboardButton(toggle_lbl, callback_data=f"promo_toggle_{code_str}"),
            InlineKeyboardButton(f"📢 E'lon qilish", callback_data=f"promo_ann_{code_str}"),
            InlineKeyboardButton(f"🗑 O'chirish", callback_data=f"promo_del_{code_str}"),
        )

    markup.row(
        InlineKeyboardButton("➕ Yangi kod yaratish", callback_data="promo_create"),
        InlineKeyboardButton("🎲 Avto VIP-Promo", callback_data="promo_random"),
    )
    return text, markup


async def admin_promo_list(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    text, markup = await _build_promo_list_view()
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


async def admin_promo_random_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    prefixes = ["ROMA", "PIZZA", "VIP", "COMBO", "HOT"]
    pct = random.choice([15, 20, 25])
    code = f"{random.choice(prefixes)}{pct}"
    await create_promo_code(code, pct, max_uses=50)
    await call.answer(f"🎉 {code} (-{pct}%) promokodi yaratildi!", show_alert=True)
    text, markup = await _build_promo_list_view()
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")


async def admin_promo_toggle_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    code = call.data.split("_", 2)[2]
    new_state = await toggle_promo_code(code)
    status_txt = "🟢 Yoqildi" if new_state else "⏸ Vaqtincha to'xtatildi"
    await call.answer(f"{code}: {status_txt}")
    text, markup = await _build_promo_list_view()
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass


async def admin_promo_announce_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    code = call.data.split("_", 2)[2]
    from database.crud import get_db_pool
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        promo = await conn.fetchrow("SELECT * FROM promo_codes WHERE code = $1", code.upper())
        users = await conn.fetch("SELECT user_id FROM users")

    if not promo:
        await call.answer("Promokod topilmadi!", show_alert=True)
        return

    pd = dict(promo)
    pct = pd['discount_percent']
    max_u = pd.get('max_uses') or 0
    limit_str = f"Faqat dastlabki <b>{max_u} ta</b> buyurtma uchun!" if max_u > 0 else "Barcha mijozlarimiz uchun amal qiladi!"

    promo_ad = (
        f"🔥 <b>ROMA PIZZADAN MAXSUS AKSIYA!</b> 🍕\n\n"
        f"Sevimli burgerlaringizga <b>{pct}% CHEGIRMA</b> e'lon qilamiz! 🎉\n\n"
        f"🎟 Maxsus promokod: <code>{code}</code>\n"
        f"⏳ {limit_str}\n\n"
        f"🏃‍♂️ Hoziroq buyurtma bering va promokodni kiriting!"
    )

    sent = 0
    for u in users:
        try:
            await call.bot.send_message(u['user_id'], promo_ad, parse_mode="HTML")
            sent += 1
        except Exception:
            pass

    await call.answer(f"📢 Aksiya {sent} ta mijozga yuborildi!", show_alert=True)


async def admin_promo_create_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    await PromoCodeStates.waiting_code.set()
    await call.message.answer(
        "🎟 <b>YANGI PROMOKOD YARATISH (1/3)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Promokod nomini yozing (masalan: <code>ROMA25</code> yoki <code>BAHOR20</code>):\n\n"
        "<i>Bekor qilish uchun: /bekor</i>",
        parse_mode="HTML"
    )
    await call.answer()


async def admin_promo_code_name(message: types.Message, state: FSMContext):
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer("❌ Bekor qilindi.")
        return
    code = message.text.strip().upper()
    if len(code) < 3:
        await message.answer("⚠️ Kod kamida 3 ta belgidan iborat bo'lishi kerak:")
        return
    await state.update_data(promo_code=code)
    await PromoCodeStates.waiting_discount.set()
    await message.answer(
        f"🎟 <b>YANGI PROMOKOD YARATISH (2/3)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Kod: <code>{code}</code>\n\n"
        f"💰 <b>Chegirma foizini yozing (1 dan 100 gacha, masalan: 20):</b>",
        parse_mode="HTML"
    )


async def admin_promo_discount(message: types.Message, state: FSMContext):
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer("❌ Bekor qilindi.")
        return
    try:
        pct = int(message.text.strip().replace("%", ""))
        if pct < 1 or pct > 100:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ 1 dan 100 gacha son yozing:")
        return
    await state.update_data(discount_percent=pct)
    await PromoCodeStates.waiting_max_uses.set()
    await message.answer(
        f"🎟 <b>YANGI PROMOKOD YARATISH (3/3)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Chegirma: <b>{pct}%</b>\n\n"
        f"🔢 <b>Necha marta ishlatilishi mumkin?</b>\n"
        f"<i>(Cheksiz qilish uchun <code>0</code> yozing):</i>",
        parse_mode="HTML"
    )


async def admin_promo_max_uses(message: types.Message, state: FSMContext):
    if message.text.strip().lower() == "/bekor":
        await state.finish()
        await message.answer("❌ Bekor qilindi.")
        return
    try:
        max_uses = int(message.text.strip())
        if max_uses < 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ 0 yoki musbat son yozing:")
        return
    data = await state.get_data()
    await create_promo_code(data['promo_code'], data['discount_percent'], max_uses)
    await state.finish()
    uses_text = f"{max_uses} marta" if max_uses > 0 else "♾ Cheksiz"
    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton("📢 Mijozlarga e'lon qilish", callback_data=f"promo_ann_{data['promo_code']}"),
    )
    await message.answer(
        f"🎉 <b>YANGI PROMOKOD MUVAFFAQIYATLI YARATILDI!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎟 Kod: <code>{data['promo_code']}</code>\n"
        f"💰 Chegirma: <b>{data['discount_percent']}%</b>\n"
        f"🔢 Foydalanish limiti: <b>{uses_text}</b>",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def admin_promo_delete(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    code = call.data.split("_", 2)[2]
    await delete_promo_code(code)
    await call.answer(f"🗑 {code} o'chirildi!", show_alert=True)
    text, markup = await _build_promo_list_view()
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════
# 6. 📥 HISOBOT (CSV) — KREATIV BUXGALTERIYA VA EKSPORT MARKAZI
# ══════════════════════════════════════════════════════════════════════

async def _send_csv_report(target_message: types.Message, period: str = "all"):
    orders = await get_orders_for_export()
    now_date = date.today()

    filtered = []
    for o in orders:
        od = dict(o)
        created_str = str(od.get('created_at') or '')[:10]
        if period == "today" and created_str != now_date.isoformat():
            continue
        if period == "week" and created_str < (now_date - timedelta(days=7)).isoformat():
            continue
        filtered.append(od)

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📅 Bugungi (CSV)", callback_data="csv_exp_today"),
        InlineKeyboardButton("📆 Haftalik (CSV)", callback_data="csv_exp_week"),
    )
    markup.add(
        InlineKeyboardButton("🗓 Barcha buyurtmalar (CSV)", callback_data="csv_exp_all"),
        InlineKeyboardButton("👥 Mijozlar bazasi (CSV)", callback_data="csv_exp_users"),
    )

    if not filtered:
        await target_message.answer(
            "📥 <b>Tanlangan davr uchun buyurtmalar topilmadi.</b>\n"
            "Boshqa davrni tanlang:",
            reply_markup=markup,
            parse_mode="HTML"
        )
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Mijoz", "Telefon", "Turi", "To'lov usuli",
        "Promokod", "Chegirma (so'm)", "Jami summa (so'm)",
        "Manzil", "Izoh", "Holat", "Sana"
    ])

    total_rev = 0
    total_disc = 0
    comp_cnt = 0
    canc_cnt = 0

    for od in filtered:
        created = od.get('created_at')
        date_str = created.strftime('%Y-%m-%d %H:%M') if hasattr(created, 'strftime') else str(created)[:16]
        d_type = "Shu yerda" if od.get('delivery_type') == 'eat_in' else "Yetkazib berish"
        st = od.get('status') or 'pending'
        amt = od.get('total_amount') or 0
        disc = od.get('discount_amount') or 0

        if st != 'cancelled':
            total_rev += amt
            total_disc += disc
        if st == 'completed':
            comp_cnt += 1
        elif st == 'cancelled':
            canc_cnt += 1

        writer.writerow([
            od.get('id'),
            od.get('full_name') or '—',
            od.get('order_phone') or od.get('user_phone') or '—',
            d_type,
            od.get('payment_method') or 'Naqd',
            od.get('promo_code') or '—',
            disc,
            amt,
            od.get('delivery_address') or '—',
            od.get('note') or '—',
            STATUS_LABELS.get(st, st),
            date_str,
        ])

    csv_bytes = output.getvalue().encode('utf-8-sig')
    doc = io.BytesIO(csv_bytes)
    doc.name = f"roma_buyurtmalar_{period}_{now_date.isoformat()}.csv"

    period_names = {
        "today": "Bugungi kun",
        "week": "Oxirgi 7 kun",
        "all": "Barcha davr",
    }

    caption = (
        f"📥 <b>ROMA PIZZA — BUXGALTERIYA HISOBOTI (CSV)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🗓 Davr: <b>{period_names.get(period, 'Barchasi')}</b>\n"
        f"📦 Jami buyurtmalar: <b>{len(filtered)} ta</b>\n"
        f"✅ Tugallangan: <b>{comp_cnt} ta</b> | ❌ Bekor: <b>{canc_cnt} ta</b>\n"
        f"🎟 Berilgan chegirmalar: <b>{total_disc:,} so'm</b>\n"
        f"💰 Sof tushum: <b>{total_rev:,} so'm</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💡 <i>Faylni Excel yoki Google Sheets dasturida ochishingiz mumkin.</i>"
    )
    await target_message.answer_document(doc, caption=caption, reply_markup=markup, parse_mode="HTML")


async def admin_csv_export(message: types.Message):
    if not _is_admin(message.from_user.id):
        return
    await _send_csv_report(message, period="all")


async def admin_csv_export_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    kind = call.data.split("_")[2]
    if kind == "users":
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            users = await conn.fetch("SELECT * FROM users ORDER BY created_at DESC")
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["User ID", "Ism", "Username", "Telefon", "Til", "Ro'yxatdan o'tgan sana"])
        for u in users:
            ud = dict(u)
            writer.writerow([
                ud.get("user_id"),
                ud.get("full_name") or "—",
                f"@{ud['username']}" if ud.get("username") else "—",
                ud.get("phone_number") or "—",
                ud.get("language") or "uz",
                str(ud.get("created_at") or "")[:16],
            ])
        doc = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        doc.name = f"roma_mijozlar_{date.today().isoformat()}.csv"
        await call.message.answer_document(
            doc,
            caption=f"👥 <b>Roma Pizza — Mijozlar bazasi</b>\nJami: <b>{len(users)} nafar</b> mijoz",
            parse_mode="HTML"
        )
        await call.answer("👥 Mijozlar bazasi yuklandi!")
        return

    await _send_csv_report(call.message, period=kind)
    await call.answer("📥 CSV hisobot tayyor!")


# ── Asosiy menuga qaytish ────────────────────────────────────────────

async def admin_back_to_main(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    await state.finish()
    from keyboards.main_menu import get_admin_main_menu
    lang = await get_user_language(message.from_user.id)
    await message.answer("🏠 <b>Asosiy menyuga qaytdingiz!</b>", reply_markup=get_admin_main_menu(lang), parse_mode="HTML")


# ══════════════════════════════════════════════════════════════════════
# 7. KAFE KANALIDAGI (-1003885234768) QABUL QILISH / BEKOR QILISH
# ══════════════════════════════════════════════════════════════════════

async def cafe_accept_order_callback(call: types.CallbackQuery):
    try:
        order_id = int(call.data.split("_")[2])
    except Exception:
        await call.answer("⚠️ Noto'g'ri buyurtma raqami", show_alert=True)
        return

    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("⚠️ Buyurtma topilmadi!", show_alert=True)
        return
    order = dict(order_row)

    current_status = order.get("status") or "pending"
    if current_status in ("preparing", "delivering", "completed"):
        await call.answer("ℹ️ Bu buyurtma allaqachon qabul qilingan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    if current_status == "cancelled":
        await call.answer("ℹ️ Bu buyurtma allaqachon bekor qilingan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return

    await update_order_status(order_id, "preparing")
    await call.answer("✅ Buyurtma qabul qilindi!", show_alert=False)

    is_eat_in = (
        order.get("delivery_type") == "eat_in"
        or (order.get("delivery_address") and "stol" in str(order.get("delivery_address", "")).lower())
    )
    from utils.helpers import get_delivery_start_keyboard
    cafe_next_kb = get_delivery_start_keyboard(order_id, is_eat_in=True) if is_eat_in else None

    try:
        orig_html = call.message.html_text or call.message.caption or call.message.text or ""
        updated_html = orig_html.replace(
            "⏳ <i>Holat: Kafe tasdiqlashi kutilmoqda...</i>",
            "✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>"
        )
        if "✅ <b>Holat:" not in updated_html:
            updated_html += "\n\n✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>"

        if call.message.caption is not None:
            await call.message.edit_caption(updated_html, parse_mode="HTML", reply_markup=cafe_next_kb)
        else:
            await call.message.edit_text(updated_html, parse_mode="HTML", reply_markup=cafe_next_kb)
    except Exception as e:
        logging.warning(f"Kanal xabarini yangilashda xatolik: {e}")
        try:
            await call.message.edit_reply_markup(reply_markup=cafe_next_kb)
        except Exception:
            pass

    user_id = order["user_id"]
    user_lang = await get_user_language(user_id)
    msg_key = "cafe_order_accepted_eat_in" if is_eat_in else "cafe_order_accepted_delivery"
    customer_msg = get_text(msg_key, user_lang, order_id=order_id)

    try:
        await call.bot.send_message(user_id, customer_msg, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Mijozga qabul qilinganlik xabarini yuborishda xato: {e}")

    from utils.helpers import send_accepted_order_to_delivery_channel
    asyncio.create_task(send_accepted_order_to_delivery_channel(call.bot, order_id))


async def cafe_reject_order_callback(call: types.CallbackQuery):
    try:
        order_id = int(call.data.split("_")[2])
    except Exception:
        await call.answer("⚠️ Noto'g'ri buyurtma raqami", show_alert=True)
        return

    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("⚠️ Buyurtma topilmadi!", show_alert=True)
        return
    order = dict(order_row)

    current_status = order.get("status") or "pending"
    if current_status == "cancelled":
        await call.answer("ℹ️ Bu buyurtma allaqachon bekor qilingan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    if current_status in ("preparing", "delivering", "completed"):
        await call.answer("ℹ️ Bu buyurtma allaqachon qabul qilingan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return

    await update_order_status(order_id, "cancelled")
    await call.answer("❌ Buyurtma bekor qilindi!", show_alert=False)

    try:
        orig_html = call.message.html_text or call.message.caption or call.message.text or ""
        updated_html = orig_html.replace(
            "⏳ <i>Holat: Kafe tasdiqlashi kutilmoqda...</i>",
            "❌ <b>Holat: BEKOR QILINDI</b>"
        )
        if "❌ <b>Holat:" not in updated_html:
            updated_html += "\n\n❌ <b>Holat: BEKOR QILINDI</b>"

        if call.message.caption is not None:
            await call.message.edit_caption(updated_html, parse_mode="HTML", reply_markup=None)
        else:
            await call.message.edit_text(updated_html, parse_mode="HTML", reply_markup=None)
    except Exception as e:
        logging.warning(f"Kanal xabarini yangilashda xatolik: {e}")
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass

    user_id = order["user_id"]
    user_lang = await get_user_language(user_id)
    customer_msg = get_text("cafe_order_rejected", user_lang, order_id=order_id)

    try:
        await call.bot.send_message(user_id, customer_msg, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Mijozga bekor qilinganlik xabarini yuborishda xato: {e}")


# ══════════════════════════════════════════════════════════════════════
# 8. YETKAZIB BERISH KANALIDAGI (-1003943860489) 2 BOSQICHLI KURYER TUGMALARI
#    1-bosqich: "🛵 Yo'lga chiqish" (dlv_start_{order_id}) -> 2-tugmaga aylanadi
#    2-bosqich: "✅ Buyurtma yetkazildi" (dlv_finish_{order_id}) -> yakunlanadi
# ══════════════════════════════════════════════════════════════════════

async def delivery_start_callback(call: types.CallbackQuery):
    """
    -1003943860489 kanalda 1-tugma ("🛵 Yo'lga chiqish") bosilganda:
      1. Buyurtma holati 'delivering' ga o'zgaradi
      2. Kanaldagi 1-tugma o'rniga ketma-ketlikda 2-tugma ("✅ Buyurtma yetkazildi") chiqadi
      3. Mijozga kreativ "Kuryer yo'lga chiqdi!" xabari boradi
    """
    try:
        order_id = int(call.data.split("_")[2])
    except Exception:
        await call.answer("⚠️ Noto'g'ri buyurtma raqami", show_alert=True)
        return

    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("⚠️ Buyurtma topilmadi!", show_alert=True)
        return
    order = dict(order_row)

    current_status = order.get("status") or "preparing"
    if current_status == "completed":
        await call.answer("ℹ️ Bu buyurtma allaqachon yetkazib berilgan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    if current_status == "cancelled":
        await call.answer("ℹ️ Bu buyurtma bekor qilingan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return

    is_eat_in = (
        order.get("delivery_type") == "eat_in"
        or (order.get("delivery_address") and "stol" in str(order.get("delivery_address", "")).lower())
    )

    await update_order_status(order_id, "delivering")
    await call.answer(
        "🍽 Buyurtma «Tayyorlandi» holatiga o'tkazildi!"
        if is_eat_in
        else "🛵 Oq yo'l! Buyurtma «Yo'lda» holatiga o'tkazildi!",
        show_alert=False,
    )

    from utils.helpers import get_delivery_complete_keyboard
    next_kb = get_delivery_complete_keyboard(order_id, is_eat_in=is_eat_in)
    courier_name = call.from_user.full_name if call.from_user else ("Ofitsiant" if is_eat_in else "Kuryer")

    try:
        orig_html = call.message.html_text or call.message.caption or call.message.text or ""
        if is_eat_in:
            status_banner = (
                f"🍽 <b>Holat: BUYURTMA TAYYORLANDI (Stolga yetkazilmoqda...)</b>\n"
                f"👨‍🍳 <b>Mas'ul:</b> {courier_name}"
            )
        else:
            status_banner = (
                f"🛵 <b>Holat: KURYER YO'LGA CHIQDI (Yetkazilmoqda...)</b>\n"
                f"🚴‍♂️ <b>Kuryer:</b> {courier_name}"
            )
        if "✅ <i>Kafe tomonidan qabul qilindi</i>" in orig_html:
            updated_html = orig_html.replace(
                "✅ <i>Kafe tomonidan qabul qilindi</i>",
                status_banner
            )
        elif "✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>" in orig_html:
            updated_html = orig_html.replace(
                "✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>",
                status_banner
            )
        else:
            updated_html = orig_html + f"\n\n{status_banner}"

        if call.message.caption is not None:
            await call.message.edit_caption(updated_html, parse_mode="HTML", reply_markup=next_kb)
        else:
            await call.message.edit_text(updated_html, parse_mode="HTML", reply_markup=next_kb)
    except Exception as e:
        logging.warning(f"Yetkazish kanali xabarini yangilashda xato: {e}")
        try:
            await call.message.edit_reply_markup(reply_markup=next_kb)
        except Exception:
            pass

    # Mijozga kreativ xabar yuborish
    user_id = order["user_id"]
    user_lang = await get_user_language(user_id)
    from utils.helpers import resolve_human_address
    address = await resolve_human_address(
        order.get("delivery_address"),
        order.get("latitude"),
        order.get("longitude"),
    ) if not is_eat_in else (order.get("delivery_address") or "Kafeda")
    courier_phone_line = f"\n📞 <b>Kuryer telefoni:</b> {COURIER_PHONE}" if (COURIER_PHONE and not is_eat_in) else ""

    if is_eat_in:
        if user_lang == "ru":
            customer_msg = (
                f"🍽🔥 <b>Отличная новость! Заказ #{order_id} готов!</b>\n\n"
                f"✨ Ваши горячие и ароматные блюда от <b>Roma Pizza</b> готовы и уже подаются к вашему столу!\n\n"
                f"🪑 <b>Стол:</b> {address}\n\n"
                f"😋 <i>Приятного аппетита!</i> 🍔"
            )
        elif user_lang == "en":
            customer_msg = (
                f"🍽🔥 <b>Great news! Order #{order_id} is ready!</b>\n\n"
                f"✨ Your hot and delicious <b>Roma Pizza</b> meal is ready and being served to your table!\n\n"
                f"🪑 <b>Table:</b> {address}\n\n"
                f"😋 <i>Bon appétit!</i> 🍔"
            )
        else:
            customer_msg = (
                f"🍽🔥 <b>Suyunchi! Buyurtma #{order_id} tayyor bo'ldi!</b>\n\n"
                f"✨ Issiqqina va xushbo'y <b>Roma Pizza</b> taomlaringiz tayyorlandi "
                f"va stolingizga olib kelinmoqda! 🚀\n\n"
                f"🪑 <b>Stol:</b> {address}\n\n"
                f"😋 <i>Yoqimli ishtaha tilaymiz!</i> 🍔"
            )
    else:
        if user_lang == "ru":
            customer_msg = (
                f"🛵💨 <b>Отличная новость! Заказ #{order_id} уже в пути!</b>\n\n"
                f"🔥 Ваши горячие и ароматные блюда от <b>Roma Pizza</b> бережно упакованы в термосумку, "
                f"и наш курьер уже мчится к вам! 🚀\n\n"
                f"📍 <b>Адрес доставки:</b> {address}"
                f"{courier_phone_line}\n\n"
                f"⏰ <i>Совсем скоро будем у вашей двери — держите телефон рядом!</i> 😋🍔"
            )
        elif user_lang == "en":
            customer_msg = (
                f"🛵💨 <b>Great news! Order #{order_id} is on the way!</b>\n\n"
                f"🔥 Your hot and delicious <b>Roma Pizza</b> meal is packed in a thermal bag "
                f"and our courier is heading straight to you! 🚀\n\n"
                f"📍 <b>Address:</b> {address}"
                f"{courier_phone_line}\n\n"
                f"⏰ <i>We will be at your door very soon!</i> 😋🍔"
            )
        else:
            customer_msg = (
                f"🛵💨 <b>Suyunchi! Buyurtma #{order_id} yo'lga chiqdi!</b>\n\n"
                f"🔥 Issiqqina va xushbo'y <b>Roma Pizza</b> taomlaringiz maxsus termo-qopga joylandi "
                f"va chaqqon kuryerimiz siz tomonga uchib ketmoqda! 🚀\n\n"
                f"📍 <b>Manzil:</b> {address}"
                f"{courier_phone_line}\n\n"
                f"⏰ <i>Tez orada eshigingiz oldida bo'lamiz, telefoningizni yaqinroq tuting!</i> 😋🍔"
            )

    try:
        await call.bot.send_message(user_id, customer_msg, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Mijozga yo'lga chiqqanlik xabarini yuborishda xato: {e}")


async def delivery_finish_callback(call: types.CallbackQuery):
    """
    -1003943860489 kanalda 2-tugma ("✅ Buyurtma yetkazildi") bosilganda:
      1. Buyurtma holati 'completed' ga o'zgaradi
      2. Kanaldagi xabar "✅ BUYURTMA MUVAFFAQIYATLI YETKAZILDI!" holatiga o'tadi va tugma yopiladi
      3. Mijozga kreativ minnatdorchilik xabari va 5 yulduzli baholash so'rovi boradi
    """
    try:
        order_id = int(call.data.split("_")[2])
    except Exception:
        await call.answer("⚠️ Noto'g'ri buyurtma raqami", show_alert=True)
        return

    order_row = await get_order_by_id(order_id)
    if not order_row:
        await call.answer("⚠️ Buyurtma topilmadi!", show_alert=True)
        return
    order = dict(order_row)

    current_status = order.get("status") or "delivering"
    if current_status == "completed":
        await call.answer("ℹ️ Bu buyurtma allaqachon yakunlangan!", show_alert=True)
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return

    await update_order_status(order_id, "completed")
    await call.answer("🎉 Barakalla! Buyurtma muvaffaqiyatli yetkazildi!", show_alert=False)

    courier_name = call.from_user.full_name if call.from_user else "Kuryer"
    time_str, _ = _uz_now_str()

    try:
        orig_html = call.message.html_text or call.message.caption or call.message.text or ""
        done_banner = (
            f"🎉 <b>Holat: BUYURTMA MUVAFFAQIYATLI YETKAZILDI! ✅</b>\n"
            f"🚴‍♂️ <b>Topshirdi:</b> {courier_name} | 🕒 <b>Vaqt:</b> {time_str}"
        )
        if "🛵 <b>Holat: KURYER YO'LGA CHIQDI (Yetkazilmoqda...)</b>" in orig_html:
            updated_html = orig_html.replace(
                "🛵 <b>Holat: KURYER YO'LGA CHIQDI (Yetkazilmoqda...)</b>",
                done_banner
            )
        elif "🍽 <b>Holat: BUYURTMA TAYYORLANDI (Stolga yetkazilmoqda...)</b>" in orig_html:
            updated_html = orig_html.replace(
                "🍽 <b>Holat: BUYURTMA TAYYORLANDI (Stolga yetkazilmoqda...)</b>",
                done_banner
            )
        elif "✅ <i>Kafe tomonidan qabul qilindi</i>" in orig_html:
            updated_html = orig_html.replace(
                "✅ <i>Kafe tomonidan qabul qilindi</i>",
                done_banner
            )
        elif "✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>" in orig_html:
            updated_html = orig_html.replace(
                "✅ <b>Holat: KAFE TOMONIDAN QABUL QILINDI</b>",
                done_banner
            )
        else:
            updated_html = orig_html + f"\n\n{done_banner}"

        if call.message.caption is not None:
            await call.message.edit_caption(updated_html, parse_mode="HTML", reply_markup=None)
        else:
            await call.message.edit_text(updated_html, parse_mode="HTML", reply_markup=None)
    except Exception as e:
        logging.warning(f"Yetkazish kanali yakuniy xabarini yangilashda xato: {e}")
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass

    # Mijozga kreativ yakuniy xabar va baholash so'rovi
    user_id = order["user_id"]
    user_lang = await get_user_language(user_id)

    if user_lang == "ru":
        customer_msg = (
            f"🎉🍔 <b>Заказ #{order_id} успешно доставлен!</b>\n\n"
            f"💖 От всей души благодарим вас за выбор <b>Roma Pizza</b>!\n"
            f"😋 Надеемся, наши горячие блюда подарят вам отличное настроение. <b>Приятного аппетита!</b> ✨\n\n"
            f"🔄 <i>Будем рады видеть вас снова!</i> ❤️"
        )
    elif user_lang == "en":
        customer_msg = (
            f"🎉🍔 <b>Order #{order_id} has been delivered!</b>\n\n"
            f"💖 Thank you so much for choosing <b>Roma Pizza</b>!\n"
            f"😋 We hope you enjoy your meal. <b>Bon appétit!</b> ✨\n\n"
            f"🔄 <i>We look forward to serving you again soon!</i> ❤️"
        )
    else:
        customer_msg = (
            f"🎉🍔 <b>Buyurtma #{order_id} muvaffaqiyatli yetkazildi!</b>\n\n"
            f"💖 <b>Roma Pizza</b>ni tanlaganingiz uchun chin qalbimizdan rahmat!\n"
            f"😋 Issiqqina taomlarimiz sizga va yaqinlaringizga manzur bo'ladi degan umiddamiz. "
            f"<b>Yoqimli ishtaha tilaymiz!</b> ✨\n\n"
            f"🔄 <i>Yana shunday mazali lahzalar uchun sizni doim kutib qolamiz!</i> ❤️"
        )

    try:
        await call.bot.send_message(user_id, customer_msg, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Mijozga yetkazilganlik xabarini yuborishda xato: {e}")

    # 3 soniyadan so'ng 5 yulduzli baholash so'rovini yuborish
    try:
        from handlers.feedback import send_feedback_request

        async def _send_fb():
            await asyncio.sleep(3)
            await send_feedback_request(call.bot, user_id, order_id, user_lang)

        asyncio.create_task(_send_fb())
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════
# 7. 🎬 STORIES & REELS BOSHQARUV MARKAZI (YANGI, TAHRIRLASH, O'CHIRISH)
# ══════════════════════════════════════════════════════════════════════

async def admin_stories_menu_handler(event: Any, state: FSMContext = None):
    """Stories va Reels boshqaruv bosh menyusi (xabar yoki callback)."""
    user_id = event.from_user.id
    if not _is_admin(user_id):
        return
    if state:
        await state.finish()

    stories = get_all_stories()
    banners = get_all_banners()
    lang = await get_user_language(user_id)

    text = (
        "🎬 <b>Stories & Reels Boshqaruv Markazi</b>\n\n"
        "Ushbu bo'lim orqali Telegram WebApp bosh sahifasidagi <b>Stories & Reels</b> "
        "videolari hamda <b>Aksiya karuseli</b> bannerlarini to'liq boshqarishingiz mumkin:\n\n"
        f"• 📹 Faol Stories & Reels soni: <b>{len(stories)} ta</b>\n"
        f"• 🎠 Aksiya bannerlari: <b>{len(banners)} ta</b>\n\n"
        "👇 <i>Quyidagi amallardan birini tanlang:</i>"
    )
    markup = get_stories_admin_menu_keyboard(lang)

    if isinstance(event, types.CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            await event.message.answer(text, reply_markup=markup, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, reply_markup=markup, parse_mode="HTML")


async def admin_stories_list_cb(call: types.CallbackQuery):
    """Stories ro'yxatini sahifalab ko'rsatish."""
    if not _is_admin(call.from_user.id):
        return
    page = int(call.data.split("_")[-1]) if call.data.split("_")[-1].isdigit() else 0
    stories = get_all_stories()
    lang = await get_user_language(call.from_user.id)

    text = (
        f"📋 <b>Barcha Stories & Reels ro'yxati ({len(stories)} ta)</b>\n\n"
        f"Kerakli Story yoki Videoni ko'rish, tahrirlash yoki o'chirish uchun pastdagi tugmani bosing:\n"
        f"<i>(Sahifa {page + 1}/{(len(stories) + 4) // 5 or 1})</i>"
    )
    markup = get_stories_list_keyboard(stories, page=page, lang=lang)
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_story_view_cb(call: types.CallbackQuery):
    """Bitta Story batafsil ko'rinishi."""
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_view_", "")
    story = get_story_by_id(story_id)
    if not story:
        await call.answer("❌ Bu story topilmadi!", show_alert=True)
        return

    lang = await get_user_language(call.from_user.id)
    st_type = "🎥 Video (Reels)" if story.get("type") == "video" else "📷 Rasm (Story)"
    text = (
        f"🎬 <b>Story Tafsilotlari:</b>\n\n"
        f"🆔 ID: <code>{story.get('id')}</code>\n"
        f"📌 Turi: <b>{st_type}</b>\n"
        f"🏷 Nishon (Badge): <b>{story.get('badge', '-')}</b>\n"
        f"📝 Sarlavha: <b>{story.get('title', '-')}</b>\n"
        f"📄 Tavsif: <i>{story.get('caption', '-')}</i>\n"
        f"🔗 Media havola: <a href='{story.get('media_url')}'>Ko'rish ↗</a>\n\n"
        f"👇 <i>Amalni tanlang:</i>"
    )
    markup = get_story_detail_keyboard(story_id, lang=lang)
    try:
        await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=False)
    except Exception:
        await call.message.answer(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


# ── Yangi Story qo'shish jarayoni ──

async def admin_story_add_start_cb(call: types.CallbackQuery, state: FSMContext):
    """Yangi Story/Video qo'shishni boshlash (turi so'raladi)."""
    if not _is_admin(call.from_user.id):
        return
    await state.finish()
    lang = await get_user_language(call.from_user.id)
    text = (
        "➕ <b>Yangi Story yoki Video (Reels) qo'shish</b>\n\n"
        "Qaysi turdagi kontent qo'shmoqchisiz?\n"
        "• <b>📷 Rasm (Story)</b> — 5 soniyalik chiroyli suratli story\n"
        "• <b>🎥 Video (Reels)</b> — Avtomatik aylanuvchi qisqa video reels"
    )
    await AdminStoryStates.choosing_type.set()
    await call.message.edit_text(text, reply_markup=get_story_type_keyboard(lang), parse_mode="HTML")
    await call.answer()


async def admin_story_type_chosen_cb(call: types.CallbackQuery, state: FSMContext):
    """Turi tanlangandan so'ng media so'rash."""
    if not _is_admin(call.from_user.id):
        return
    st_type = "video" if "video" in call.data else "image"
    await state.update_data(st_type=st_type)
    await AdminStoryStates.waiting_media.set()

    type_name = "🎥 Video" if st_type == "video" else "📷 Rasm"
    text = (
        f"✅ Tanlandi: <b>{type_name}</b>\n\n"
        f"Endi botga ushbu {type_name.lower()} faylini yuboring (Telegram orqali to'g'ridan-to'g'ri rasm/video jo'nating) "
        f"yoki internetdagi to'g'ridan-to'g'ri havolasini (URL) yozing:\n\n"
        f"<i>Bekor qilish uchun: /cancel yoki 'Bekor qilish' deb yozing.</i>"
    )
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_stories_menu"))
    await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_story_media_receive(message: types.Message, state: FSMContext):
    """Telegram photo/video yoki URL qabul qilish."""
    if not _is_admin(message.from_user.id):
        return
    if message.text and message.text.strip().lower() in ["/cancel", "bekor qilish", "cancel"]:
        await state.finish()
        await message.answer("❌ Bekor qilindi.", reply_markup=get_admin_keyboard())
        return

    media_url = ""
    thumbnail_url = ""

    if message.video:
        try:
            fn = f"story_{int(time.time())}.mp4"
            dest = os.path.join(MEDIA_STORIES_DIR, fn)
            await message.video.download(destination_file=dest)
            media_url = f"/media/stories/{fn}"
            thumbnail_url = media_url
        except Exception as e:
            logging.error(f"Video download error: {e}")
            await message.answer(f"⚠️ Videoni yuklab olishda xatolik: {e}. Iltimos qaytadan yuboring:")
            return

    elif message.photo:
        try:
            fn = f"story_{int(time.time())}.jpg"
            dest = os.path.join(MEDIA_STORIES_DIR, fn)
            await message.photo[-1].download(destination_file=dest)
            media_url = f"/media/stories/{fn}"
            thumbnail_url = media_url
        except Exception as e:
            logging.error(f"Photo download error: {e}")
            await message.answer(f"⚠️ Rasmni yuklab olishda xatolik: {e}. Iltimos qaytadan yuboring:")
            return

    elif message.text and (message.text.startswith("http://") or message.text.startswith("https://") or message.text.startswith("/media/")):
        media_url = message.text.strip()
        thumbnail_url = media_url
    else:
        await message.answer("⚠️ Iltimos, rasm/video faylini yuboring yoki to'g'ri internet havolasini (URL) kiriting:")
        return

    await state.update_data(media_url=media_url, thumbnail_url=thumbnail_url)
    await AdminStoryStates.waiting_title.set()

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_stories_menu"))
    await message.answer(
        "✅ Media qabul qilindi!\n\n"
        "Endi Story/Reels uchun <b>Sarlavha (Title)</b> kiriting:\n"
        "<i>Masalan: 🍔 Shirali Roma Pizza yoki 🌯 Issiq Tandir Lavash</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def admin_story_title_receive(message: types.Message, state: FSMContext):
    """Sarlavha qabul qilinadi, Badge (nishon) so'raladi."""
    if not _is_admin(message.from_user.id):
        return
    title = message.text.strip()
    if not title:
        await message.answer("⚠️ Iltimos, bo'sh bo'lmagan sarlavha kiriting:")
        return

    await state.update_data(title=title)
    await AdminStoryStates.waiting_badge.set()

    markup = InlineKeyboardMarkup(row_width=3)
    markup.add(
        InlineKeyboardButton("🔥 Xit", callback_data="adm_st_quickbadge_🔥 Xit"),
        InlineKeyboardButton("🍔 Burgerlar", callback_data="adm_st_quickbadge_🍔 Burgerlar"),
        InlineKeyboardButton("✨ Tandir", callback_data="adm_st_quickbadge_✨ Tandir"),
    )
    markup.add(
        InlineKeyboardButton("🍟 Karsildoq", callback_data="adm_st_quickbadge_🍟 Karsildoq"),
        InlineKeyboardButton("🥤 Ichimliklar", callback_data="adm_st_quickbadge_🥤 Ichimliklar"),
        InlineKeyboardButton("⚡ Aksiya", callback_data="adm_st_quickbadge_⚡ Aksiya"),
    )
    markup.add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_stories_menu"))

    await message.answer(
        f"✅ Sarlavha: <b>{title}</b>\n\n"
        "Endi burchakda turadigan <b>Nishon (Badge)</b> matnini kiriting yoki pastdagi tayyor variantlardan birini bosing:\n"
        "<i>(Masalan: 🔥 Xit, ⚡ Yangi, 🍔 Burgerlar)</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )


async def admin_story_quickbadge_cb(call: types.CallbackQuery, state: FSMContext):
    """Tayyor nishon bosilganda."""
    badge = call.data.replace("adm_st_quickbadge_", "")
    await state.update_data(badge=badge)
    await AdminStoryStates.waiting_caption.set()
    await call.message.edit_text(
        f"✅ Nishon: <b>{badge}</b>\n\n"
        f"Endi Story/Reels ochilganda pastda chiqadigan <b>Tavsif (Caption)</b> matnini kiriting:\n"
        f"<i>(Masalan: Olovli pechda pishgan yupqa xamir va cho'ziluvchan motsarella!)</i>",
        parse_mode="HTML"
    )
    await call.answer()


async def admin_story_badge_receive(message: types.Message, state: FSMContext):
    """Nishon matn ko'rinishida yozilganda."""
    if not _is_admin(message.from_user.id):
        return
    badge = message.text.strip()
    await state.update_data(badge=badge)
    await AdminStoryStates.waiting_caption.set()

    await message.answer(
        f"✅ Nishon: <b>{badge}</b>\n\n"
        f"Endi Story/Reels ochilganda pastda chiqadigan <b>Tavsif (Caption)</b> matnini kiriting:\n"
        f"<i>(Masalan: Olovli pechda pishgan yupqa xamir va cho'ziluvchan motsarella!)</i>",
        parse_mode="HTML"
    )


async def admin_story_caption_receive(message: types.Message, state: FSMContext):
    """Tavsif qabul qilinadi va Story to'liq saqlanadi!"""
    if not _is_admin(message.from_user.id):
        return
    caption = message.text.strip()
    data = await state.get_data()
    await state.finish()

    new_story = {
        "id": f"st_{int(time.time())}",
        "type": data.get("st_type", "image"),
        "title": data.get("title", "Roma Pizza"),
        "title_ru": data.get("title", "Roma Pizza"),
        "title_en": data.get("title", "Roma Pizza"),
        "badge": data.get("badge", "🔥 Xit"),
        "badge_ru": data.get("badge", "🔥 Хит"),
        "badge_en": data.get("badge", "🔥 Hit"),
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": data.get("thumbnail_url", ""),
        "media_url": data.get("media_url", ""),
        "duration": 5 if data.get("st_type") == "image" else 7,
        "caption": caption,
        "caption_ru": caption,
        "caption_en": caption,
    }

    add_story(new_story)

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📋 Barcha Stories", callback_data="adm_st_list_0"),
        InlineKeyboardButton("➕ Yana qo'shish", callback_data="adm_st_add_start"),
    )
    markup.add(InlineKeyboardButton("⬅️ Asosiy Stories menyusi", callback_data="adm_stories_menu"))

    await message.answer(
        f"🎉 <b>Yangi Story/Reels muvaffaqiyatli saqlandi va WebApp'ga qo'shildi!</b>\n\n"
        f"🆔 ID: <code>{new_story['id']}</code>\n"
        f"📌 Turi: <b>{'🎥 Video' if new_story['type'] == 'video' else '📷 Rasm'}</b>\n"
        f"🏷 Nishon: <b>{new_story['badge']}</b>\n"
        f"📝 Sarlavha: <b>{new_story['title']}</b>\n"
        f"📄 Tavsif: <i>{new_story['caption']}</i>\n\n"
        f"🚀 <i>Mijozlar Telegram WebApp'ni ochganda bu kontent darhol bosh sahifada ko'rinadi!</i>",
        reply_markup=markup,
        parse_mode="HTML"
    )


# ── Story o'chirish ──

async def admin_story_del_ask_cb(call: types.CallbackQuery):
    """Story o'chirishni tasdiqlashni so'rash."""
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_delask_", "")
    story = get_story_by_id(story_id)
    if not story:
        await call.answer("❌ Bu story topilmadi!", show_alert=True)
        return

    text = (
        f"⚠️ <b>Haqiqatan ham ushbu Story/Reelsni o'chirmoqchimisiz?</b>\n\n"
        f"📝 Sarlavha: <b>{story.get('title')}</b>\n"
        f"🆔 ID: <code>{story_id}</code>\n\n"
        f"<i>O'chirilgandan so'ng u darhol WebApp bosh sahifasidan ham g'oyib bo'ladi.</i>"
    )
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🗑 Ha, o'chirish", callback_data=f"adm_st_delok_{story_id}"),
        InlineKeyboardButton("❌ Yo'q, bekor qilish", callback_data=f"adm_st_view_{story_id}"),
    )
    await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_story_del_confirm_cb(call: types.CallbackQuery):
    """O'chirishni amalga oshirish."""
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_delok_", "")
    ok = delete_story(story_id)
    if ok:
        await call.answer("✅ Story muvaffaqiyatli o'chirildi!", show_alert=True)
    else:
        await call.answer("❌ Story topilmadi yoki allaqachon o'chirilgan.", show_alert=True)

    stories = get_all_stories()
    lang = await get_user_language(call.from_user.id)
    markup = get_stories_list_keyboard(stories, page=0, lang=lang)
    await call.message.edit_text(
        f"✅ <b>Story o'chirildi!</b>\n\nQolgan Stories ro'yxati ({len(stories)} ta):",
        reply_markup=markup,
        parse_mode="HTML"
    )


# ── Story tahrirlash (Sarlavha, Nishon, Tavsif, Media) ──

async def admin_story_edtitle_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_edtitle_", "")
    await state.update_data(ed_story_id=story_id)
    await AdminStoryStates.waiting_edit_title.set()

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data=f"adm_st_view_{story_id}"))
    await call.message.edit_text(
        "📝 Ushbu Story/Reels uchun <b>yangi Sarlavha (Title)</b> yozing:",
        reply_markup=markup,
        parse_mode="HTML"
    )
    await call.answer()


async def admin_story_edtitle_receive(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    data = await state.get_data()
    story_id = data.get("ed_story_id")
    await state.finish()

    new_title = message.text.strip()
    update_story(story_id, {"title": new_title, "title_ru": new_title, "title_en": new_title})

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("👁 Storyni ko'rish", callback_data=f"adm_st_view_{story_id}"))
    await message.answer(f"✅ Sarlavha <b>{new_title}</b> ga o'zgartirildi!", reply_markup=markup, parse_mode="HTML")


async def admin_story_edbadge_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_edbadge_", "")
    await state.update_data(ed_story_id=story_id)
    await AdminStoryStates.waiting_edit_badge.set()

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data=f"adm_st_view_{story_id}"))
    await call.message.edit_text(
        "🏷 Ushbu Story/Reels uchun <b>yangi Nishon (Badge)</b> kiriting (masalan: 🔥 Xit, 🍔 Burgerlar):",
        reply_markup=markup,
        parse_mode="HTML"
    )
    await call.answer()


async def admin_story_edbadge_receive(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    data = await state.get_data()
    story_id = data.get("ed_story_id")
    await state.finish()

    new_badge = message.text.strip()
    update_story(story_id, {"badge": new_badge, "badge_ru": new_badge, "badge_en": new_badge})

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("👁 Storyni ko'rish", callback_data=f"adm_st_view_{story_id}"))
    await message.answer(f"✅ Nishon <b>{new_badge}</b> ga o'zgartirildi!", reply_markup=markup, parse_mode="HTML")


async def admin_story_edcap_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_edcap_", "")
    await state.update_data(ed_story_id=story_id)
    await AdminStoryStates.waiting_edit_caption.set()

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data=f"adm_st_view_{story_id}"))
    await call.message.edit_text(
        "📄 Ushbu Story/Reels uchun <b>yangi Tavsif (Caption)</b> yozing:",
        reply_markup=markup,
        parse_mode="HTML"
    )
    await call.answer()


async def admin_story_edcap_receive(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    data = await state.get_data()
    story_id = data.get("ed_story_id")
    await state.finish()

    new_caption = message.text.strip()
    update_story(story_id, {"caption": new_caption, "caption_ru": new_caption, "caption_en": new_caption})

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("👁 Storyni ko'rish", callback_data=f"adm_st_view_{story_id}"))
    await message.answer(f"✅ Tavsif muvaffaqiyatli yangilandi!", reply_markup=markup, parse_mode="HTML")


async def admin_story_edmedia_start(call: types.CallbackQuery, state: FSMContext):
    if not _is_admin(call.from_user.id):
        return
    story_id = call.data.replace("adm_st_edmedia_", "")
    await state.update_data(ed_story_id=story_id)
    await AdminStoryStates.waiting_edit_media.set()

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("❌ Bekor qilish", callback_data=f"adm_st_view_{story_id}"))
    await call.message.edit_text(
        "🖼 <b>Yangi rasm yoki video yuboring</b> (yoki to'g'ridan-to'g'ri URL havolasini yozing):",
        reply_markup=markup,
        parse_mode="HTML"
    )
    await call.answer()


async def admin_story_edmedia_receive(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    data = await state.get_data()
    story_id = data.get("ed_story_id")

    media_url = ""
    st_type = None

    if message.video:
        try:
            fn = f"story_{int(time.time())}.mp4"
            dest = os.path.join(MEDIA_STORIES_DIR, fn)
            await message.video.download(destination_file=dest)
            media_url = f"/media/stories/{fn}"
            st_type = "video"
        except Exception as e:
            await message.answer(f"⚠️ Xatolik: {e}. Qaytadan yuboring:")
            return
    elif message.photo:
        try:
            fn = f"story_{int(time.time())}.jpg"
            dest = os.path.join(MEDIA_STORIES_DIR, fn)
            await message.photo[-1].download(destination_file=dest)
            media_url = f"/media/stories/{fn}"
            st_type = "image"
        except Exception as e:
            await message.answer(f"⚠️ Xatolik: {e}. Qaytadan yuboring:")
            return
    elif message.text and (message.text.startswith("http://") or message.text.startswith("https://") or message.text.startswith("/media/")):
        media_url = message.text.strip()
    else:
        await message.answer("⚠️ Iltimos, rasm/video faylini yuboring yoki URL kiriting:")
        return

    await state.finish()
    updates = {"media_url": media_url, "thumbnail": media_url}
    if st_type:
        updates["type"] = st_type
    update_story(story_id, updates)

    markup = InlineKeyboardMarkup().add(InlineKeyboardButton("👁 Storyni ko'rish", callback_data=f"adm_st_view_{story_id}"))
    await message.answer("✅ Story media fayli muvaffaqiyatli yangilandi!", reply_markup=markup, parse_mode="HTML")


# ── Standartga qaytarish (Reset) ──

async def admin_stories_reset_ask_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    text = (
        "🔄 <b>Barcha Stories va Bannerlarni standart holatiga qaytarish</b>\n\n"
        "Diqqat! Bu amal siz qo'shgan barcha qo'shimcha stories va bannerlarni tozalab, "
        "boshlang'ich 11 ta Stories & Reels va 3 ta standart Aksiya bannerlarini qaytaradi.\n\n"
        "Davom ettirasizmi?"
    )
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("✅ Ha, qaytarish", callback_data="adm_st_reset_ok"),
        InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_stories_menu"),
    )
    await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_stories_reset_confirm_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    reset_stories_data()
    await call.answer("✅ Standart Stories & Reels qaytarildi!", show_alert=True)
    await admin_stories_menu_handler(call)


# ── Aksiya Bannerlari Boshqaruvi ──

async def admin_banners_menu_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    banners = get_all_banners()
    lang = await get_user_language(call.from_user.id)
    text = (
        f"🎠 <b>Aksiya Karuseli Bannerlari ({len(banners)} ta)</b>\n\n"
        f"Bu bannerlar WebApp bosh sahifasining eng yuqori qismida aylanib turadi.\n"
        f"Keraksizini o'chirish uchun ustiga bosing yoki yangi banner qo'shing:"
    )
    markup = get_banners_admin_menu_keyboard(banners, lang=lang)
    await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_banner_del_ask_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    b_id = int(call.data.replace("adm_bn_delask_", ""))
    banner = get_banner_by_id(b_id)
    if not banner:
        await call.answer("❌ Banner topilmadi!", show_alert=True)
        return

    text = (
        f"⚠️ <b>Ushbu Aksiya bannerini o'chirmoqchimisiz?</b>\n\n"
        f"🔥 Sarlavha: <b>{banner.get('title')}</b>\n"
        f"💰 Narxi: <b>{banner.get('price', 0):,} so'm</b>\n"
    )
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🗑 O'chirish", callback_data=f"adm_bn_delok_{b_id}"),
        InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_bn_menu"),
    )
    await call.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await call.answer()


async def admin_banner_del_confirm_cb(call: types.CallbackQuery):
    if not _is_admin(call.from_user.id):
        return
    b_id = int(call.data.replace("adm_bn_delok_", ""))
    delete_banner(b_id)
    await call.answer("✅ Banner o'chirildi!", show_alert=True)
    await admin_banners_menu_cb(call)


# ══════════════════════════════════════════════════════════════════════
# HANDLERLARNI RO'YXATDAN O'TKAZISH
# ══════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════
# 11. @romapizza_bukhara KANAL SINXRONIZATSIYASI & DRAFT BOSHQARUVI
# ══════════════════════════════════════════════════════════════════════

async def admin_roma_sync_cb(callback: types.CallbackQuery):
    if not _is_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo'q", show_alert=True)
        return
    await callback.answer("🔄 @romapizza_bukhara sinxronlanmoqda...", show_alert=False)
    status_msg = await callback.message.answer("⏳ <b>@romapizza_bukhara</b> kanalidan menyu yuklanmoqda...", parse_mode="HTML")
    try:
        from utils.sync_service import sync_roma_channel
        res = await sync_roma_channel(limit=100)
        text = (
            f"✅ <b>@romapizza_bukhara sinxronizatsiyasi yakunlandi!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📡 Rejim: <code>{res.get('mode')}</code>\n"
            f"🔍 Skaner qilindi: <b>{res.get('scanned', 0)} ta</b>\n"
            f"🆕 Yangi qo'shildi: <b>{res.get('added', 0)} ta</b>\n"
            f"♻️ Yangilandi: <b>{res.get('updated', 0)} ta</b>\n"
            f"📋 Draft (narxsiz): <b>{res.get('drafts', 0)} ta</b>\n"
            f"⏭ O'zgarmagan: <b>{res.get('skipped', 0)} ta</b>"
        )
        kb = InlineKeyboardMarkup().add(
            InlineKeyboardButton("📋 Draftlarni ko'rish", callback_data="adm_roma_drafts"),
            InlineKeyboardButton("🔙 Dashboard", callback_data="adm_dash_refresh"),
        )
        await status_msg.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception as e:
        logging.error(f"admin_roma_sync_cb xatosi: {e}", exc_info=True)
        await status_msg.edit_text(f"⚠️ Sinxronlashda xatolik: <code>{e}</code>", parse_mode="HTML")


async def admin_roma_drafts_cb(callback: types.CallbackQuery):
    if not _is_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo'q", show_alert=True)
        return
    await callback.answer()
    from utils.sync_service import get_draft_products
    drafts = await get_draft_products(limit=15)
    if not drafts:
        await callback.message.answer(
            "✅ <b>Kutilayotgan importlar (Draft) yo'q!</b>\nBarcha postlar tasdiqlangan yoki tozalangan.",
            parse_mode="HTML",
        )
        return

    await callback.message.answer(
        f"📋 <b>Kutilayotgan importlar (Draft): {len(drafts)} ta</b>\n"
        f"<i>Narxi noaniq yoki tasdiqlanmagan postlarni 1 bosishda tasdiqlang:</i>",
        parse_mode="HTML",
    )
    for d in drafts[:10]:
        pid = d["id"]
        price_str = f"{int(d.get('price') or 0):,} so'm" if (d.get("price") or 0) > 0 else "❌ Narxsiz"
        desc = (d.get("description") or "")[:180]
        kb = InlineKeyboardMarkup(row_width=2)
        if (d.get("price") or 0) > 0:
            kb.add(InlineKeyboardButton("✅ Tasdiqlash", callback_data=f"adm_draft_ok_{pid}"))
        kb.add(
            InlineKeyboardButton("💰 Narx kiritish", callback_data=f"adm_draft_price_{pid}"),
            InlineKeyboardButton("🗑 O'chirish", callback_data=f"adm_draft_del_{pid}"),
        )
        await callback.message.answer(
            f"📌 <b>{d['name']}</b> (ID: <code>{pid}</code>)\n"
            f"💵 Narx: <b>{price_str}</b>\n"
            f"📝 {desc or 'Tavsif yo‘q'}",
            reply_markup=kb,
            parse_mode="HTML",
        )


async def admin_draft_approve_cb(callback: types.CallbackQuery):
    if not _is_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo'q", show_alert=True)
        return
    pid = int(callback.data.split("_")[-1])
    from utils.sync_service import approve_draft_product
    await approve_draft_product(pid)
    await callback.answer("✅ Menyu katalogiga qo'shildi!")
    await callback.message.edit_text(f"✅ Mahsulot (ID: <code>{pid}</code>) tasdiqlandi va faollashtirildi!", parse_mode="HTML")


async def admin_draft_delete_cb(callback: types.CallbackQuery):
    if not _is_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo'q", show_alert=True)
        return
    pid = int(callback.data.split("_")[-1])
    from utils.sync_service import delete_draft_product
    await delete_draft_product(pid)
    await callback.answer("🗑 O'chirildi!")
    await callback.message.edit_text(f"🗑 Draft (ID: <code>{pid}</code>) o'chirildi.", parse_mode="HTML")


async def admin_draft_price_start_cb(callback: types.CallbackQuery, state: FSMContext):
    if not _is_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo'q", show_alert=True)
        return
    pid = int(callback.data.split("_")[-1])
    await state.update_data(draft_product_id=pid)
    await AdminRomaDraftStates.waiting_draft_price.set()
    await callback.answer()
    await callback.message.answer(
        f"💰 Mahsulot (ID: <code>{pid}</code>) uchun narxni so'mda yozing (masalan: <code>69000</code>):\n"
        f"<i>Bekor qilish uchun /bekor yozing</i>",
        parse_mode="HTML",
    )


async def admin_draft_price_receive(message: types.Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if txt.lower() in ("/bekor", "/cancel"):
        await state.finish()
        await message.answer("❌ Bekor qilindi.")
        return
    digits = "".join(ch for ch in txt if ch.isdigit())
    if not digits or int(digits) <= 0:
        await message.answer("⚠️ Iltimos, to'g'ri narx kiriting (masalan: <code>69000</code>):", parse_mode="HTML")
        return
    price = int(digits)
    data = await state.get_data()
    pid = int(data.get("draft_product_id"))
    from utils.sync_service import approve_draft_product
    await approve_draft_product(pid, new_price=price)
    await state.finish()
    await message.answer(
        f"✅ Mahsulot (ID: <code>{pid}</code>) <b>{price:,} so'm</b> narx bilan faollashtirildi!",
        parse_mode="HTML",
    )


def register_admin_handlers(dp: Dispatcher):
    _STATS_TEXTS   = ["📊 Statistika", "📊 Статистика", "📊 Statistics"]
    _BCAST_TEXTS   = ["📢 Xabar tarqatish", "📢 Рассылка", "📢 Broadcast"]
    _BACK_TEXTS    = ["⬅️ Asosiy menu", "⬅️ Главное меню", "⬅️ Main Menu"]
    _ORDERS_TEXTS  = ["📦 Buyurtmalar", "📦 Заказы", "📦 Orders"]
    _ADDPROD_TEXTS = ["➕ Mahsulot qo'shish", "➕ Добавить продукт", "➕ Add Product"]
    _PROMO_TEXTS   = ["🎟 Promo kodlar", "🎟 Промо-коды", "🎟 Promo Codes"]
    _CSV_TEXTS     = ["📥 Hisobot (CSV)", "📥 Отчёт (CSV)", "📥 Report (CSV)"]
    _STORIES_TEXTS = ["🎬 Stories & Reels", "🎬 Stories & Reels boshqaruvi", "🎬 Управление Stories & Reels", "🎬 Stories & Reels Management"]

    # Kafe kanalidagi (-1003885234768) Qabul qilish / Bekor qilish inline tugmalari
    dp.register_callback_query_handler(
        cafe_accept_order_callback,
        lambda c: c.data and c.data.startswith("cafe_accept_"),
        state="*",
    )
    dp.register_callback_query_handler(
        cafe_reject_order_callback,
        lambda c: c.data and c.data.startswith("cafe_reject_"),
        state="*",
    )

    # Yetkazib berish kanalidagi (-1003943860489) ketma-ket 2 ta kuryer tugmasi
    dp.register_callback_query_handler(
        delivery_start_callback,
        lambda c: c.data and c.data.startswith("dlv_start_"),
        state="*",
    )
    dp.register_callback_query_handler(
        delivery_finish_callback,
        lambda c: c.data and c.data.startswith("dlv_finish_"),
        state="*",
    )

    # /admin va Dashboard yangilash
    dp.register_message_handler(cmd_admin, commands=['admin'], state="*")
    dp.register_callback_query_handler(admin_dash_refresh_cb, text="adm_dash_refresh", state="*")

    # Statistika va Fikrlar
    dp.register_message_handler(stats_handler, lambda m: m.text in _STATS_TEXTS, state="*")
    dp.register_callback_query_handler(admin_stats_refresh_cb, text="adm_stats_refresh", state="*")
    dp.register_callback_query_handler(admin_stats_feedbacks_cb, text="adm_stats_feedbacks", state="*")

    # Xabar tarqatish (Broadcast)
    dp.register_message_handler(start_broadcast, lambda m: m.text in _BCAST_TEXTS, state="*")
    dp.register_callback_query_handler(cancel_broadcast_cb, text="adm_bcast_cancel", state="*")
    dp.register_message_handler(send_broadcast, state=AdminStates.broadcast_message, content_types=types.ContentTypes.ANY)

    # Asosiy menyuga qaytish
    dp.register_message_handler(admin_back_to_main, lambda m: m.text in _BACK_TEXTS, state="*")

    # Buyurtmalar
    dp.register_message_handler(admin_orders, lambda m: m.text in _ORDERS_TEXTS, state="*")
    dp.register_callback_query_handler(
        admin_order_detail,
        lambda c: c.data and c.data.startswith("adm_order_") and not c.data.startswith("adm_ordstatus_") and not c.data.startswith("adm_ordfilter_"),
        state="*"
    )
    dp.register_callback_query_handler(admin_order_location_cb, lambda c: c.data and c.data.startswith("adm_ordloc_"), state="*")
    dp.register_callback_query_handler(admin_change_order_status, lambda c: c.data and c.data.startswith("adm_ordstatus_"), state="*")
    dp.register_callback_query_handler(admin_order_filter, lambda c: c.data and c.data.startswith("adm_ordfilter_"), state="*")
    dp.register_callback_query_handler(admin_orders_back, text="adm_orders_back", state="*")

    # Mahsulot qo'shish
    dp.register_message_handler(admin_start_add_product, lambda m: m.text in _ADDPROD_TEXTS, state="*")
    dp.register_callback_query_handler(admin_addprod_category, lambda c: c.data and c.data.startswith("adm_addprod_cat_"), state=AddProductStates.waiting_category)
    dp.register_callback_query_handler(admin_addprod_skip_trans_cb, text="adm_addprod_skiptrans", state="*")
    dp.register_callback_query_handler(admin_addprod_cancel, lambda c: c.data == "adm_addprod_cancel", state="*")
    dp.register_message_handler(admin_addprod_name, state=AddProductStates.waiting_name)
    dp.register_message_handler(admin_addprod_price, state=AddProductStates.waiting_price)
    dp.register_message_handler(admin_addprod_description, state=AddProductStates.waiting_description)
    dp.register_message_handler(admin_addprod_name_ru, state=AddProductStates.waiting_name_ru)
    dp.register_message_handler(admin_addprod_name_en, state=AddProductStates.waiting_name_en)
    dp.register_message_handler(admin_addprod_desc_ru, state=AddProductStates.waiting_desc_ru)
    dp.register_message_handler(admin_addprod_desc_en, state=AddProductStates.waiting_desc_en)
    dp.register_message_handler(admin_addprod_image, content_types=[types.ContentType.PHOTO, types.ContentType.TEXT], state=AddProductStates.waiting_image)

    # Rasm almashish, Chegirma, Yashirish, Tarjima
    dp.register_callback_query_handler(admin_image_start, lambda c: c.data and c.data.startswith("admin_image_"), state="*")
    dp.register_message_handler(admin_image_receive, content_types=[types.ContentType.PHOTO, types.ContentType.TEXT], state=AdminProductStates.waiting_new_image)
    dp.register_callback_query_handler(admin_discount_start, lambda c: c.data and c.data.startswith("admin_discount_"), state="*")
    dp.register_message_handler(admin_discount_receive, state=AdminProductStates.waiting_discount_price)
    dp.register_callback_query_handler(admin_toggle_product, lambda c: c.data and c.data.startswith("admin_toggle_"), state="*")
    dp.register_callback_query_handler(admin_translate_start, lambda c: c.data and c.data.startswith("admin_translate_"), state="*")
    dp.register_message_handler(admin_trans_name_ru, state=AdminProductStates.waiting_trans_name_ru)
    dp.register_message_handler(admin_trans_name_en, state=AdminProductStates.waiting_trans_name_en)
    dp.register_message_handler(admin_trans_desc_ru, state=AdminProductStates.waiting_trans_desc_ru)
    dp.register_message_handler(admin_trans_desc_en, state=AdminProductStates.waiting_trans_desc_en)

    # Promo kodlar
    dp.register_message_handler(admin_promo_list, lambda m: m.text in _PROMO_TEXTS, state="*")
    dp.register_callback_query_handler(admin_promo_create_start, text="promo_create", state="*")
    dp.register_callback_query_handler(admin_promo_random_cb, text="promo_random", state="*")
    dp.register_callback_query_handler(admin_promo_toggle_cb, lambda c: c.data and c.data.startswith("promo_toggle_"), state="*")
    dp.register_callback_query_handler(admin_promo_announce_cb, lambda c: c.data and c.data.startswith("promo_ann_"), state="*")
    dp.register_message_handler(admin_promo_code_name, state=PromoCodeStates.waiting_code)
    dp.register_message_handler(admin_promo_discount, state=PromoCodeStates.waiting_discount)
    dp.register_message_handler(admin_promo_max_uses, state=PromoCodeStates.waiting_max_uses)
    dp.register_callback_query_handler(admin_promo_delete, lambda c: c.data and c.data.startswith("promo_del_"), state="*")

    # CSV eksport
    dp.register_message_handler(admin_csv_export, lambda m: m.text in _CSV_TEXTS, state="*")
    dp.register_callback_query_handler(admin_csv_export_cb, lambda c: c.data and c.data.startswith("csv_exp_"), state="*")

    # 🎬 Stories & Reels va Aksiya bannerlari boshqaruvi
    dp.register_message_handler(admin_stories_menu_handler, lambda m: m.text in _STORIES_TEXTS, state="*")
    dp.register_message_handler(admin_stories_menu_handler, commands=["stories_admin"], state="*")
    dp.register_callback_query_handler(admin_stories_menu_handler, text="adm_stories_menu", state="*")

    dp.register_callback_query_handler(admin_stories_list_cb, lambda c: c.data and c.data.startswith("adm_st_list_"), state="*")
    dp.register_callback_query_handler(admin_story_view_cb, lambda c: c.data and c.data.startswith("adm_st_view_"), state="*")

    # Story qo'shish
    dp.register_callback_query_handler(admin_story_add_start_cb, text="adm_st_add_start", state="*")
    dp.register_callback_query_handler(admin_story_type_chosen_cb, lambda c: c.data and c.data.startswith("adm_st_type_"), state=AdminStoryStates.choosing_type)
    dp.register_message_handler(admin_story_media_receive, content_types=[types.ContentType.PHOTO, types.ContentType.VIDEO, types.ContentType.TEXT], state=AdminStoryStates.waiting_media)
    dp.register_message_handler(admin_story_title_receive, state=AdminStoryStates.waiting_title)
    dp.register_callback_query_handler(admin_story_quickbadge_cb, lambda c: c.data and c.data.startswith("adm_st_quickbadge_"), state=AdminStoryStates.waiting_badge)
    dp.register_message_handler(admin_story_badge_receive, state=AdminStoryStates.waiting_badge)
    dp.register_message_handler(admin_story_caption_receive, state=AdminStoryStates.waiting_caption)

    # Story o'chirish
    dp.register_callback_query_handler(admin_story_del_ask_cb, lambda c: c.data and c.data.startswith("adm_st_delask_"), state="*")
    dp.register_callback_query_handler(admin_story_del_confirm_cb, lambda c: c.data and c.data.startswith("adm_st_delok_"), state="*")

    # Story tahrirlash
    dp.register_callback_query_handler(admin_story_edtitle_start, lambda c: c.data and c.data.startswith("adm_st_edtitle_"), state="*")
    dp.register_message_handler(admin_story_edtitle_receive, state=AdminStoryStates.waiting_edit_title)

    dp.register_callback_query_handler(admin_story_edbadge_start, lambda c: c.data and c.data.startswith("adm_st_edbadge_"), state="*")
    dp.register_message_handler(admin_story_edbadge_receive, state=AdminStoryStates.waiting_edit_badge)

    dp.register_callback_query_handler(admin_story_edcap_start, lambda c: c.data and c.data.startswith("adm_st_edcap_"), state="*")
    dp.register_message_handler(admin_story_edcap_receive, state=AdminStoryStates.waiting_edit_caption)

    dp.register_callback_query_handler(admin_story_edmedia_start, lambda c: c.data and c.data.startswith("adm_st_edmedia_"), state="*")
    dp.register_message_handler(admin_story_edmedia_receive, content_types=[types.ContentType.PHOTO, types.ContentType.VIDEO, types.ContentType.TEXT], state=AdminStoryStates.waiting_edit_media)

    # Standartga qaytarish (Reset)
    dp.register_callback_query_handler(admin_stories_reset_ask_cb, text="adm_st_reset_ask", state="*")
    dp.register_callback_query_handler(admin_stories_reset_confirm_cb, text="adm_st_reset_ok", state="*")

    # Aksiya bannerlari
    dp.register_callback_query_handler(admin_banners_menu_cb, text="adm_bn_menu", state="*")
    dp.register_callback_query_handler(admin_banner_del_ask_cb, lambda c: c.data and c.data.startswith("adm_bn_delask_"), state="*")
    dp.register_callback_query_handler(admin_banner_del_confirm_cb, lambda c: c.data and c.data.startswith("adm_bn_delok_"), state="*")

    # @romapizza_bukhara sinxronizatsiya va Draft boshqaruvi
    dp.register_callback_query_handler(admin_roma_sync_cb, text="adm_roma_sync", state="*")
    dp.register_callback_query_handler(admin_roma_drafts_cb, text="adm_roma_drafts", state="*")
    dp.register_callback_query_handler(admin_draft_approve_cb, lambda c: c.data and c.data.startswith("adm_draft_ok_"), state="*")
    dp.register_callback_query_handler(admin_draft_delete_cb, lambda c: c.data and c.data.startswith("adm_draft_del_"), state="*")
    dp.register_callback_query_handler(admin_draft_price_start_cb, lambda c: c.data and c.data.startswith("adm_draft_price_"), state="*")
    dp.register_message_handler(admin_draft_price_receive, state=AdminRomaDraftStates.waiting_draft_price)
