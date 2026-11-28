from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from utils.i18n import get_text


def get_admin_keyboard(lang: str = "uz"):
    """Admin panel tugmalari — tanlangan tilda."""
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton(get_text("btn_orders_admin", lang)),
        KeyboardButton(get_text("btn_stats", lang)),
    )
    markup.add(
        KeyboardButton(get_text("btn_broadcast", lang)),
        KeyboardButton(get_text("btn_add_product", lang)),
    )
    markup.add(
        KeyboardButton(get_text("btn_promo_codes", lang)),
        KeyboardButton(get_text("btn_csv_report", lang)),
    )
    markup.add(
        KeyboardButton(get_text("btn_admin_menu", lang)),
        KeyboardButton(get_text("btn_menu_management", lang)),
    )
    markup.add(
        KeyboardButton(get_text("btn_stories_admin", lang)),
    )
    markup.add(KeyboardButton(get_text("btn_back_main", lang)))
    return markup


# ── Dinamik menyu admin klaviaturalari ───────────────────────────────────────

def get_dynamic_menu_admin_keyboard(lang: str = "uz"):
    """Admin uchun dinamik menyu boshqaruv klaviaturasi — tanlangan tilda."""
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton(get_text("btn_dm_add", lang)),
        KeyboardButton(get_text("btn_dm_price", lang)),
    )
    markup.add(
        KeyboardButton(get_text("btn_dm_delete", lang)),
        KeyboardButton(get_text("btn_dm_view", lang)),
    )
    markup.add(KeyboardButton(get_text("btn_back", lang)))
    return markup


def get_items_inline_keyboard(items: list, action: str, lang: str = "uz") -> InlineKeyboardMarkup:
    """Taomlar ro'yxatidan inline klaviatura yaratadi — tanlangan tilda."""
    markup = InlineKeyboardMarkup(row_width=1)
    for item in items:
        from utils.i18n import get_text as gt
        label = gt("search_item_label", lang, icon="🍴", name=item['name'], price=item['price'])
        callback = f"dm_{action}_{item['id']}"
        markup.add(InlineKeyboardButton(label, callback_data=callback))
    markup.add(InlineKeyboardButton(get_text("btn_cancel_inline", lang), callback_data="dm_cancel"))
    return markup


# ── Buyurtma holati tugmalari ────────────────────────────────────────────────

STATUS_LABELS = {
    "pending":    "⏳ Kutilmoqda",
    "preparing":  "🍳 Tayyorlanmoqda",
    "delivering": "🚗 Yetkazilmoqda",
    "completed":  "✅ Tugallandi",
    "cancelled":  "❌ Bekor qilingan",
}

STATUS_KEYS = {
    "pending":    "status_pending",
    "preparing":  "status_preparing",
    "delivering": "status_delivering",
    "completed":  "status_completed",
    "cancelled":  "status_cancelled",
}


def get_status_label(status: str, lang: str = "uz") -> str:
    """Buyurtma holati matnini tanlangan tilda qaytaradi."""
    key = STATUS_KEYS.get(status)
    if key:
        return get_text(key, lang)
    return STATUS_LABELS.get(status, f"⏳ {status}")


def get_order_status_keyboard(order_id: int, current_status: str, lang: str = "uz") -> InlineKeyboardMarkup:
    """Buyurtma holatini o'zgartirish uchun inline tugmalar — tanlangan tilda."""
    markup = InlineKeyboardMarkup(row_width=2)
    statuses = ["pending", "preparing", "delivering", "completed", "cancelled"]
    for s in statuses:
        if s == current_status:
            continue
        markup.insert(InlineKeyboardButton(
            get_status_label(s, lang),
            callback_data=f"adm_ordstatus_{order_id}_{s}"
        ))
    markup.add(InlineKeyboardButton(get_text("btn_orders_back", lang), callback_data="adm_orders_back"))
    return markup


# ── Stories & Reels boshqaruv klaviaturalari ─────────────────────────────

def get_stories_admin_menu_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Stories & Reels boshqaruv bosh menyusi inline tugmalari."""
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📋 Barcha Stories ro'yxati", callback_data="adm_st_list_0"),
        InlineKeyboardButton("➕ Yangi qo'shish", callback_data="adm_st_add_start"),
    )
    markup.add(
        InlineKeyboardButton("🎠 Aksiya Bannerlari", callback_data="adm_bn_menu"),
        InlineKeyboardButton("🔄 Standartga qaytarish", callback_data="adm_st_reset_ask"),
    )
    markup.add(
        InlineKeyboardButton("⬅️ Admin Dashboard", callback_data="adm_dash_refresh"),
    )
    return markup


def get_stories_list_keyboard(stories: list, page: int = 0, lang: str = "uz") -> InlineKeyboardMarkup:
    """Stories ro'yxati (har sahifada 5 tadan)."""
    markup = InlineKeyboardMarkup(row_width=1)
    page_size = 5
    total = len(stories)
    start = page * page_size
    end = start + page_size
    current_slice = stories[start:end]

    for st in current_slice:
        st_id = st.get("id")
        title = st.get("title") or "Nomsiz Story"
        st_type = "🎥" if st.get("type") == "video" else "📷"
        badge = st.get("badge") or ""
        lbl = f"{st_type} {title[:25]} [{badge}]"
        markup.add(InlineKeyboardButton(lbl, callback_data=f"adm_st_view_{st_id}"))

    nav_btns = []
    if page > 0:
        nav_btns.append(InlineKeyboardButton("⬅️ Oldingi", callback_data=f"adm_st_list_{page - 1}"))
    if end < total:
        nav_btns.append(InlineKeyboardButton("Keyingi ➡️", callback_data=f"adm_st_list_{page + 1}"))
    if nav_btns:
        markup.row(*nav_btns)

    markup.add(
        InlineKeyboardButton("➕ Yangi Story/Video", callback_data="adm_st_add_start"),
        InlineKeyboardButton("🔙 Stories menyusiga", callback_data="adm_stories_menu"),
    )
    return markup


def get_story_detail_keyboard(story_id: str, lang: str = "uz") -> InlineKeyboardMarkup:
    """Bitta Story uchun harakatlar."""
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📝 Sarlavhani o'zgartirish", callback_data=f"adm_st_edtitle_{story_id}"),
        InlineKeyboardButton("🏷 Nishonni o'zgartirish", callback_data=f"adm_st_edbadge_{story_id}"),
    )
    markup.add(
        InlineKeyboardButton("📄 Tavsifni o'zgartirish", callback_data=f"adm_st_edcap_{story_id}"),
        InlineKeyboardButton("🖼 Mediani almashtirish", callback_data=f"adm_st_edmedia_{story_id}"),
    )
    markup.add(
        InlineKeyboardButton("🗑 O'chirish", callback_data=f"adm_st_delask_{story_id}"),
        InlineKeyboardButton("🔙 Ro'yxatga qaytish", callback_data="adm_st_list_0"),
    )
    return markup


def get_story_type_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Story turi: Rasm yoki Video."""
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📷 Rasm (Story)", callback_data="adm_st_type_image"),
        InlineKeyboardButton("🎥 Video (Reels)", callback_data="adm_st_type_video"),
    )
    markup.add(InlineKeyboardButton("❌ Bekor qilish", callback_data="adm_stories_menu"))
    return markup


def get_banners_admin_menu_keyboard(banners: list, lang: str = "uz") -> InlineKeyboardMarkup:
    """Aksiya bannerlari menyusi va ro'yxati."""
    markup = InlineKeyboardMarkup(row_width=1)
    for b in banners:
        b_id = b.get("id")
        title = b.get("title") or "Aksiya"
        price = b.get("price") or 0
        markup.add(InlineKeyboardButton(f"🔥 {title[:30]} ({price:,} so'm) 🗑", callback_data=f"adm_bn_delask_{b_id}"))
    markup.add(
        InlineKeyboardButton("➕ Yangi Aksiya Banneri", callback_data="adm_bn_add_start"),
        InlineKeyboardButton("🔙 Stories menyusiga", callback_data="adm_stories_menu"),
    )
    return markup
