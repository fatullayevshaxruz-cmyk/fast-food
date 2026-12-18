"""
utils/sync_service.py
=====================
@romapizza_bukhara Telegram kanalidan o'qilgan mahsulotlarni PostgreSQL/SQLite
bazasiga deduplikatsiya bilan yozish, RAM keshni (`_cache`) yangilash hamda
narxi noaniq (Draft) postlarni admin tasdiqlashi uchun xizmat moduli.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from database.connection import get_db_pool
from database.crud import clear_cache, get_categories
from utils.channel_parser import DEFAULT_CHANNEL, ParsedProduct, TelegramChannelParser

log = logging.getLogger(__name__)

_DEFAULT_CATEGORY_META = {
    "Pitssalar": ("🍕", "Пиццы", "Pizzas"),
    "Kombo to'plamlar": ("🎁", "Комбо наборы", "Combo Sets"),
    "Gazaklar": ("🍟", "Закуски", "Snacks"),
    "Ichimliklar": ("🥤", "Напитки", "Drinks"),
    "Souslar": ("🥫", "Соусы", "Sauces"),
    "Boshqa": ("🍽", "Другое", "Other"),
}


async def _ensure_category_id(category_name: str) -> int:
    """Kategoriya nomiga mos `category_id` qaytaradi, yo'q bo'lsa yaratadi."""
    cats = await get_categories()
    target_low = (category_name or "Boshqa").strip().lower()

    for c in cats:
        c_name = str(c["name"] or "").strip().lower()
        if c_name == target_low or target_low in c_name or c_name in target_low:
            return int(c["id"])

    # Topilmasa yangi kategoriya yaratamiz
    emoji, name_ru, name_en = _DEFAULT_CATEGORY_META.get(
        category_name, ("🍽", category_name, category_name)
    )
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                "INSERT INTO categories (name, emoji, name_ru, name_en) VALUES ($1, $2, $3, $4) RETURNING id",
                category_name, emoji, name_ru, name_en,
            )
            cat_id = int(row["id"])
        except Exception:
            await conn.execute(
                "INSERT INTO categories (name, emoji) VALUES ($1, $2)",
                category_name, emoji,
            )
            cat_id = await conn.fetchval(
                "SELECT id FROM categories WHERE name = $1 ORDER BY id DESC LIMIT 1",
                category_name,
            )
    clear_cache("categories")
    return int(cat_id or 1)


async def upsert_parsed_products(
    items: List[ParsedProduct],
    dry_run: bool = False,
) -> Dict[str, int]:
    """
    Ajratib olingan mahsulotlarni bazaga yozadi (deduplikatsiya bilan).
    Qaytaradi: {"scanned", "added", "updated", "drafts", "skipped"}.
    """
    stats = {"scanned": len(items), "added": 0, "updated": 0, "drafts": 0, "skipped": 0}
    if not items:
        return stats

    if dry_run:
        for it in items:
            if not it.is_active:
                stats["drafts"] += 1
            else:
                stats["added"] += 1
        return stats

    pool = await get_db_pool()
    changed = False

    for item in items:
        if not item.content_hash:
            item.compute_hash()

        cat_id = await _ensure_category_id(item.category)
        variants_str = json.dumps(item.variants, ensure_ascii=False) if item.variants else None

        desc_final = item.description or ""
        if item.variants:
            variants_line = " | ".join(f"{v['label']}: {v['price']:,} so'm" for v in item.variants)
            if variants_line and variants_line not in desc_final:
                desc_final = f"{desc_final}\n📏 {variants_line}".strip()

        async with pool.acquire() as conn:
            existing = None
            try:
                existing = await conn.fetchrow(
                    """SELECT id, content_hash, is_active FROM products
                       WHERE source_channel = $1 AND source_message_id = $2
                       LIMIT 1""",
                    item.source_channel,
                    int(item.source_message_id),
                )
            except Exception as e:
                log.warning(f"Deduplikatsiya qidiruvida xato: {e}")

            if existing:
                if existing.get("content_hash") == item.content_hash:
                    stats["skipped"] += 1
                    continue

                # Narx, rasm yoki matn o'zgargan — yangilaymiz
                await conn.execute(
                    """UPDATE products
                       SET category_id = $1,
                           name = $2,
                           description = $3,
                           price = $4,
                           old_price = $5,
                           image_url = COALESCE($6, image_url),
                           variants_json = $7,
                           media_type = $8,
                           content_hash = $9
                       WHERE id = $10""",
                    cat_id,
                    item.title,
                    desc_final,
                    int(item.price),
                    item.old_price,
                    item.image_url,
                    variants_str,
                    item.media_type,
                    item.content_hash,
                    int(existing["id"]),
                )
                stats["updated"] += 1
                changed = True
            else:
                # Yangi mahsulot qo'shish
                active_flag = bool(item.is_active and item.price > 0)
                await conn.execute(
                    """INSERT INTO products
                       (category_id, name, description, price, old_price, image_url,
                        is_active, source_channel, source_message_id, content_hash,
                        variants_json, media_type)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)""",
                    cat_id,
                    item.title,
                    desc_final,
                    int(item.price),
                    item.old_price,
                    item.image_url,
                    active_flag,
                    item.source_channel,
                    int(item.source_message_id),
                    item.content_hash,
                    variants_str,
                    item.media_type,
                )
                if active_flag:
                    stats["added"] += 1
                else:
                    stats["drafts"] += 1
                changed = True

    if changed:
        clear_cache()
        log.info(
            f"🔄 Roma Pizza menyu kesh yangilandi: +{stats['added']} yangi, "
            f"~{stats['updated']} yangilandi, 📋 {stats['drafts']} draft."
        )

    return stats


async def sync_roma_channel(
    channel: str = DEFAULT_CHANNEL,
    limit: int = 200,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """@romapizza_bukhara kanalini skanerlab bazani sinxronlaydi."""
    parser = TelegramChannelParser(channel=channel)
    items = await parser.fetch_posts(limit=limit)
    stats = await upsert_parsed_products(items, dry_run=dry_run)
    stats["channel"] = parser.channel
    stats["mode"] = "mtproto" if parser.is_mtproto_configured else "public_web"
    return stats


async def start_roma_realtime_listener():
    """Bot bilan birga fon rejimida real-time kanal listenerini ishga tushiradi."""
    parser = TelegramChannelParser(channel=DEFAULT_CHANNEL)
    if not parser.is_mtproto_configured:
        log.info("ℹ️ @romapizza_bukhara real-time listener faol emas (TG_SESSION_STRING .env da ko'rsatilmagan).")
        return

    async def _on_new_items(items: List[ParsedProduct]):
        res = await upsert_parsed_products(items)
        log.info(f"⚡ Real-time yangi post sinxronlandi: {res}")

    await parser.start_realtime_listener(_on_new_items)


# ── Admin Draft Boshqaruvi ───────────────────────────────────────────
async def get_draft_products(limit: int = 20) -> List[Dict[str, Any]]:
    """Narxi noaniq yoki tasdiqlanmagan (Draft) postlarni qaytaradi."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        try:
            rows = await conn.fetch(
                """SELECT id, name, description, price, image_url, source_channel, source_message_id
                   FROM products
                   WHERE (is_active = FALSE OR is_active = 0)
                     AND source_channel IS NOT NULL
                   ORDER BY id DESC
                   LIMIT $1""",
                limit,
            )
            return [dict(r) for r in rows]
        except Exception:
            rows = await conn.fetch(
                """SELECT id, name, description, price, image_url
                   FROM products
                   WHERE is_active = FALSE OR is_active = 0
                   ORDER BY id DESC
                   LIMIT $1""",
                limit,
            )
            return [dict(r) for r in rows]


async def approve_draft_product(product_id: int, new_price: Optional[int] = None) -> bool:
    """Draft mahsulotni faollashtiradi (va agar berilsa narxini yangilaydi)."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        if new_price is not None and new_price > 0:
            await conn.execute(
                "UPDATE products SET price = $1, is_active = TRUE WHERE id = $2",
                int(new_price),
                int(product_id),
            )
        else:
            await conn.execute(
                "UPDATE products SET is_active = TRUE WHERE id = $1",
                int(product_id),
            )
    clear_cache()
    return True


async def delete_draft_product(product_id: int) -> bool:
    """Keraksiz (masalan tabrik/reklama) draft postni bazadan o'chiradi."""
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM products WHERE id = $1", int(product_id))
    clear_cache()
    return True
