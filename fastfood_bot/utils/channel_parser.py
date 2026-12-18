"""
utils/channel_parser.py
=======================
Roma Pizza (@romapizza_bukhara) Telegram kanalidan menyu postlari va medialarni
avtomatik o'qish, matndan mahsulot ma'lumotlarini ajratish (Smart Extraction)
hamda media fayllarni `media/roma_pizza/` papkasiga saqlash moduli.

Qo'llab-quvvatlanadigan rejimlar:
  1. Telethon MTProto (TG_API_ID, TG_API_HASH, TG_SESSION_STRING .env da bo'lganda):
     - Eski postlarni ommaviy import qilish (initial import)
     - Real-time yangi postlarni tinglash (events.NewMessage)
     - Albom (grouped_id), rasm va videolarni yuklab olish
     - FloodWaitError va tarmoq uzilishlarida avtomatik retry/backoff
  2. Public Telegram Web Fallback (https://t.me/s/romapizza_bukhara):
     - MTProto sessiya hali sozlanmagan bo'lsa ham ochiq kanal postlarini o'qiydi
"""

import asyncio
import hashlib
import html
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Dict, List, Optional, Tuple

import aiohttp

log = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROMA_MEDIA_DIR = os.path.join(BASE_DIR, "media", "roma_pizza")
os.makedirs(ROMA_MEDIA_DIR, exist_ok=True)

DEFAULT_CHANNEL = os.getenv("ROMA_SOURCE_CHANNEL", "romapizza_bukhara").lstrip("@").strip()


@dataclass
class ParsedProduct:
    """Kanal postidan ajratib olingan bitta taom/mahsulot tuzilmasi."""
    source_channel: str
    source_message_id: int
    title: str
    price: int
    old_price: Optional[int] = None
    description: str = ""
    category: str = "Boshqa"
    variants: List[Dict[str, Any]] = field(default_factory=list)
    image_url: Optional[str] = None
    media_type: str = "photo"
    is_active: bool = True
    is_price_list_item: bool = False
    content_hash: str = ""

    def compute_hash(self) -> str:
        payload = (
            f"{self.source_channel}:{self.source_message_id}|"
            f"{self.title}|{self.price}|{self.old_price or 0}|"
            f"{self.description}|{self.category}|"
            f"{self.variants}|{self.image_url or ''}"
        )
        self.content_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
        return self.content_hash


# ── Kategoriya aniqlash kalit so'zlari ───────────────────────────────
_CATEGORY_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("Kombo to'plamlar", (
        "kombo", "комбо", "combo", "set", "сет", "to'plam", "набор",
        "juftlik", "bazm", "oila", "2+1", "aksiya"
    )),
    ("Pitssalar", (
        "pizza", "pitssa", "пицца", "pepperoni", "пепперони", "margarita", "маргарита",
        "4 sir", "4 pishloq", "четыре сыра", "quattro", "sezar", "цезарь",
        "gavay", "гавай", "bbq", "go'shtli", "мясная", "tovuqli", "куриная",
        "calzone", "кальцоне", "diablo", "диабло"
    )),
    ("Gazaklar", (
        "fri", "фри", "naggets", "наггетс", "nugget", "strips", "стрипс",
        "kartoshka", "картоф", "noncha", "булоч", "gazak", "закуск", "snack",
        "qanotcha", "крылышк", "xalapeno", "халапеньо"
    )),
    ("Ichimliklar", (
        "cola", "кола", "fanta", "фанта", "sprite", "спрайт", "pepsi", "пепси",
        "moxito", "мохито", "mojito", "ichimlik", "напит", "suv", "вода",
        "choy", "чай", "kofe", "кофе", "sok", "сок", "sharbat", "limonad", "лимонад"
    )),
    ("Souslar", (
        "sous", "соус", "sauce", "ketchup", "кетчуп", "mayonez", "майонез",
        "sarimsoq", "чесноч", "pishloqli sous", "сырный соус"
    )),
]

# Narx regexlari: "65 000", "65,000", "65.000", "65000", "65k", "65 ming"
_PRICE_PATTERN = re.compile(
    r"(?<!\d)(\d{1,3}(?:[ .,]\d{3})+|\d{4,7}|(?:\d{1,3})[ \t]*(?:k|к|ming|тыс))[ \t]*"
    r"(?:so['’`]?m|sum|сум|uzs)?",
    re.IGNORECASE,
)

# O'lcham / Variant regexi: "25 sm - 55 000", "30 sm: 69k", "Katta — 85 000"
_VARIANT_PATTERN = re.compile(
    r"^[ \t]*(?:[•\-|][ \t]*)?"
    r"(?P<label>(?:\d{2}[ \t]*(?:sm|см|cm))|(?:mini|kichik|standart|o['’`]?rta|katta|big|xl|маленьк\w*|средн\w*|больш\w*))"
    r"[ \t]*[:\-—–=]?[ \t]*"
    r"(?P<price>\d{1,3}(?:[ .,]\d{3})+|\d{4,7}|\d{1,3}[ \t]*(?:k|к|ming|тыс))"
    r"[ \t]*(?:so['’`]?m|sum|сум|uzs)?",
    re.IGNORECASE | re.MULTILINE,
)


def _normalize_price_token(raw: str) -> int:
    """'65 000', '65k', '65 ming', '65.000' -> 65000 (int)."""
    if not raw:
        return 0
    s = raw.strip().lower()
    is_k = bool(re.search(r"(?:k|к|ming|тыс)\b", s))
    digits = re.sub(r"[^\d]", "", s)
    if not digits:
        return 0
    val = int(digits)
    if is_k and val < 1000:
        val *= 1000
    # Pitssa/fastfood narxi odatda 1,000 dan 5,000,000 so'mgacha bo'ladi
    if 1000 <= val <= 5_000_000:
        return val
    return 0


def detect_category(text: str) -> str:
    low = (text or "").lower()
    for cat_name, keywords in _CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return cat_name
    return "Boshqa"


def _clean_title_line(line: str) -> str:
    """Birinchi qatordan keraksiz teg/narx qoldiqlarini tozalaydi."""
    line = re.sub(r"#\S+", "", line).strip()
    line = re.sub(r"@[A-Za-z0-9_]+", "", line).strip()
    line = re.sub(r"\s{2,}", " ", line)
    return line[:120].strip(" -–—:•|")


def extract_products_from_caption(
    caption: str,
    source_channel: str,
    source_message_id: int,
    image_url: Optional[str] = None,
    media_type: str = "photo",
) -> List[ParsedProduct]:
    """
    Telegram post matnidan 1 ta mahsulot yoki ko'p qatorli menyu/narxlar ro'yxatini ajratadi.
    Narxi topilmagan postlar `is_active=False` (Draft) sifatida qaytariladi.
    """
    text = (caption or "").strip()
    if not text:
        # Matnsiz media post — Draft sifatida saqlanadi
        prod = ParsedProduct(
            source_channel=source_channel,
            source_message_id=source_message_id,
            title=f"Roma Pizza Post #{source_message_id}",
            price=0,
            description="",
            category="Boshqa",
            image_url=image_url,
            media_type=media_type,
            is_active=False,
        )
        prod.compute_hash()
        return [prod]

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # ── 1. "Narxlar ro'yxati" / ko'p mahsulotli menyu postini tekshirish ──
    price_list_items: List[Tuple[str, int]] = []
    for ln in lines:
        # O'lcham qatori bo'lmasa va "Nomi — Narxi" ko'rinishida bo'lsa
        if _VARIANT_PATTERN.search(ln):
            continue
        m_price = _PRICE_PATTERN.search(ln)
        if m_price:
            p_val = _normalize_price_token(m_price.group(1))
            name_part = _clean_title_line(ln[:m_price.start()])
            if p_val > 0 and len(name_part) >= 3:
                price_list_items.append((name_part, p_val))

    is_explicit_pricelist = any(
        kw in text.lower()
        for kw in ("narxlar ro'yxati", "прайс", "menyu", "меню", "price list")
    )
    if len(price_list_items) >= 3 or (is_explicit_pricelist and len(price_list_items) >= 2):
        results: List[ParsedProduct] = []
        for idx, (item_title, item_price) in enumerate(price_list_items):
            # Har bir menyu qatori uchun unikal sub-message ID (manfiy bo'lmagan offset)
            sub_msg_id = source_message_id * 100 + idx
            cat = detect_category(item_title)
            if cat == "Boshqa":
                cat = detect_category(text[:120])
            prod = ParsedProduct(
                source_channel=source_channel,
                source_message_id=sub_msg_id,
                title=item_title,
                price=item_price,
                description=f"@romapizza_bukhara menyusidan ({item_title})",
                category=cat,
                image_url=image_url,
                media_type=media_type,
                is_active=True,
                is_price_list_item=True,
            )
            prod.compute_hash()
            results.append(prod)
        return results

    # ── 2. Oddiy bitta mahsulot postini ajratish ─────────────────────
    title = _clean_title_line(lines[0]) if lines else f"Roma Pizza #{source_message_id}"
    if not title:
        title = f"Roma Pizza #{source_message_id}"

    # Variantlar (masalan: 25 sm - 55 000, 30 sm - 69 000, 35 sm - 85 000)
    variants: List[Dict[str, Any]] = []
    for vm in _VARIANT_PATTERN.finditer(text):
        v_label = vm.group("label").strip()
        v_price = _normalize_price_token(vm.group("price"))
        if v_label and v_price > 0:
            variants.append({"label": v_label, "price": v_price})

    # Asosiy narxlar
    all_prices = []
    for pm in _PRICE_PATTERN.finditer(text):
        val = _normalize_price_token(pm.group(1))
        if val > 0:
            all_prices.append(val)

    price = 0
    old_price: Optional[int] = None

    if variants:
        price = min(v["price"] for v in variants)
    elif len(all_prices) >= 2 and any(
        kw in text.lower() for kw in ("chegirma", "aksiya", "скидка", "eski narx", "старая цена", "off")
    ):
        price = min(all_prices)
        max_p = max(all_prices)
        if max_p > price:
            old_price = max_p
    elif all_prices:
        price = all_prices[0]

    # Tavsif (birinchi qatordan keyingi matn)
    desc_lines = lines[1:] if len(lines) > 1 else []
    desc = "\n".join(desc_lines).strip()
    desc = re.sub(r"#\S+", "", desc).strip()

    category = detect_category(f"{title}\n{desc}")
    is_active = price > 0

    prod = ParsedProduct(
        source_channel=source_channel,
        source_message_id=source_message_id,
        title=title,
        price=price,
        old_price=old_price,
        description=desc[:600],
        category=category,
        variants=variants,
        image_url=image_url,
        media_type=media_type,
        is_active=is_active,
    )
    prod.compute_hash()
    return [prod]


# ── Media fayllarni lokal yuklab olish ───────────────────────────────
async def _download_media_url(
    session: aiohttp.ClientSession,
    url: str,
    channel: str,
    msg_id: int,
    ext: str = "jpg",
) -> Optional[str]:
    if not url:
        return None
    filename = f"{channel}_{msg_id}.{ext}"
    local_path = os.path.join(ROMA_MEDIA_DIR, filename)
    web_url = f"/media/roma_pizza/{filename}"

    if os.path.exists(local_path) and os.path.getsize(local_path) > 512:
        return web_url

    for attempt in range(3):
        try:
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if data:
                        with open(local_path, "wb") as f:
                            f.write(data)
                        return web_url
        except Exception as e:
            if attempt == 2:
                log.warning(f"Media yuklashda xato ({msg_id}): {e}")
            await asyncio.sleep(1.5 * (attempt + 1))
    return url  # Agar yuklab bo'lmasa asl URL qaytadi


# ── Public Web Channel Parser (Fallback: https://t.me/s/romapizza_bukhara) ──
async def fetch_public_web_posts(
    channel: str = DEFAULT_CHANNEL,
    limit: int = 50,
) -> List[ParsedProduct]:
    """
    MTProto sessiya bo'lmaganda ochiq Telegram kanal web ko'rinishidan (t.me/s/<channel>)
    oxirgi postlarni va rasmlarni o'qib oladi.
    """
    clean_ch = channel.lstrip("@").strip()
    url = f"https://t.me/s/{clean_ch}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }

    parsed_items: List[ParsedProduct] = []
    timeout = aiohttp.ClientTimeout(total=20)

    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            html_text = ""
            for attempt in range(3):
                try:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            html_text = await resp.text()
                            break
                        log.warning(f"t.me/s/{clean_ch} status: {resp.status}")
                except Exception as e:
                    log.warning(f"t.me/s/{clean_ch} tarmoq xatosi (urinish {attempt+1}): {e}")
                    await asyncio.sleep(2 ** attempt)

            if not html_text:
                return []

            # Har bir post blokini ajratish
            blocks = re.split(r'(?=<div class="tgme_widget_message\b)', html_text)
            for blk in blocks:
                m_post = re.search(rf'data-post="{re.escape(clean_ch)}/(\d+)"', blk, re.IGNORECASE)
                if not m_post:
                    continue
                msg_id = int(m_post.group(1))

                # Matn
                m_text = re.search(
                    r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
                    blk,
                    re.DOTALL,
                )
                raw_caption = ""
                if m_text:
                    raw_html = re.sub(r"<br\s*/?>", "\n", m_text.group(1))
                    raw_caption = html.unescape(re.sub(r"<[^>]+>", "", raw_html)).strip()

                # Rasm yoki video
                media_type = "photo"
                remote_media_url = None
                m_img = re.search(r"background-image:url\('([^']+)'\)", blk)
                if m_img:
                    remote_media_url = html.unescape(m_img.group(1))
                m_vid = re.search(r'<video[^>]+src="([^"]+)"', blk)
                if m_vid:
                    remote_media_url = html.unescape(m_vid.group(1))
                    media_type = "video"

                local_url = None
                if remote_media_url:
                    ext = "mp4" if media_type == "video" else "jpg"
                    local_url = await _download_media_url(session, remote_media_url, clean_ch, msg_id, ext=ext)

                items = extract_products_from_caption(
                    caption=raw_caption,
                    source_channel=clean_ch,
                    source_message_id=msg_id,
                    image_url=local_url,
                    media_type=media_type,
                )
                parsed_items.extend(items)
                if len(parsed_items) >= limit:
                    break
    except Exception as e:
        log.error(f"fetch_public_web_posts xatosi: {e}")

    return parsed_items[:limit]


# ── Telethon MTProto Parser + Real-time Listener ─────────────────────
class TelegramChannelParser:
    """
    Telethon MTProto asosidagi @romapizza_bukhara parseri.
    API kalitlar va SESSION_STRING faqat .env dan olinadi va hech qachon loglanmaydi.
    """

    def __init__(self, channel: str = DEFAULT_CHANNEL):
        self.channel = channel.lstrip("@").strip()
        self.api_id = os.getenv("TG_API_ID", "").strip()
        self.api_hash = os.getenv("TG_API_HASH", "").strip()
        self.session_string = os.getenv("TG_SESSION_STRING", "").strip()
        self.client = None

    @property
    def is_mtproto_configured(self) -> bool:
        return bool(self.api_id and self.api_hash and self.session_string)

    async def _get_telethon_client(self):
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        if self.client and self.client.is_connected():
            return self.client

        self.client = TelegramClient(
            StringSession(self.session_string),
            int(self.api_id),
            self.api_hash,
        )
        await self.client.connect()
        if not await self.client.is_user_authorized():
            raise RuntimeError("TG_SESSION_STRING yaroqsiz yoki muddati tugagan.")
        return self.client

    async def _download_telethon_media(self, msg) -> Tuple[Optional[str], str]:
        """Telethon xabaridan rasm/videoni `media/roma_pizza/` ga yuklab oladi."""
        if not getattr(msg, "media", None):
            return None, "text"

        is_video = bool(getattr(msg, "video", None))
        ext = "mp4" if is_video else "jpg"
        media_type = "video" if is_video else "photo"
        filename = f"{self.channel}_{msg.id}.{ext}"
        local_path = os.path.join(ROMA_MEDIA_DIR, filename)
        web_url = f"/media/roma_pizza/{filename}"

        if os.path.exists(local_path) and os.path.getsize(local_path) > 512:
            return web_url, media_type

        for attempt in range(3):
            try:
                saved = await msg.download_media(file=local_path)
                if saved:
                    return web_url, media_type
            except Exception as e:
                if "FloodWait" in type(e).__name__ and hasattr(e, "seconds"):
                    await asyncio.sleep(int(e.seconds) + 1)
                else:
                    log.warning(f"Telethon media yuklashda xato (msg={msg.id}): {e}")
                    await asyncio.sleep(1.5 * (attempt + 1))
        return None, media_type

    async def fetch_posts(self, limit: int = 200) -> List[ParsedProduct]:
        """
        Kanaldagi oxirgi `limit` ta postni o'qiydi.
        Agar MTProto sozlanmagan bo'lsa, avtomatik Public Web Fallback ga o'tadi.
        """
        if not self.is_mtproto_configured:
            log.info("TG_SESSION_STRING topilmadi — Public t.me/s/ fallback orqali o'qilmoqda.")
            return await fetch_public_web_posts(self.channel, limit=limit)

        try:
            from telethon.errors import FloodWaitError
        except ImportError:
            log.warning("telethon kutubxonasi o'rnatilmagan — Public t.me/s/ fallback ishlatiladi.")
            return await fetch_public_web_posts(self.channel, limit=limit)

        results: List[ParsedProduct] = []
        seen_groups = set()

        for attempt in range(3):
            try:
                client = await self._get_telethon_client()
                entity = await client.get_entity(self.channel)
                async for msg in client.iter_messages(entity, limit=limit):
                    grouped_id = getattr(msg, "grouped_id", None)
                    caption = (getattr(msg, "message", None) or "").strip()

                    # Albom (media group) da birinchi xabar asosiy hisoblanadi
                    if grouped_id:
                        if grouped_id in seen_groups and not caption:
                            continue
                        seen_groups.add(grouped_id)

                    image_url, media_type = await self._download_telethon_media(msg)
                    if not caption and not image_url:
                        continue

                    items = extract_products_from_caption(
                        caption=caption,
                        source_channel=self.channel,
                        source_message_id=int(msg.id),
                        image_url=image_url,
                        media_type=media_type,
                    )
                    results.extend(items)
                break
            except FloodWaitError as e:
                wait_s = int(getattr(e, "seconds", 10)) + 1
                log.warning(f"Telegram FloodWaitError: {wait_s} soniya kutilmoqda...")
                await asyncio.sleep(wait_s)
            except Exception as e:
                log.error(f"Telethon fetch_posts xatosi (urinish {attempt+1}): {e}")
                if attempt < 2:
                    await asyncio.sleep(2 ** (attempt + 1))
                else:
                    log.info("MTProto xatosi sababli Public t.me/s/ fallback ishlatilmoqda.")
                    return await fetch_public_web_posts(self.channel, limit=limit)

        return results

    async def start_realtime_listener(
        self,
        on_products_callback: Callable[[List[ParsedProduct]], Coroutine[Any, Any, None]],
    ):
        """
        Real-time yangi postlarni tinglaydi (events.NewMessage).
        """
        if not self.is_mtproto_configured:
            log.info("Real-time Telegram listener o'tkazib yuborildi (TG_SESSION_STRING .env da yo'q).")
            return

        try:
            from telethon import events
            from telethon.errors import FloodWaitError
        except ImportError:
            log.warning("telethon o'rnatilmagan — real-time listener ishga tushirilmadi.")
            return

        while True:
            try:
                client = await self._get_telethon_client()
                entity = await client.get_entity(self.channel)

                @client.on(events.NewMessage(chats=entity))
                async def _on_new_post(event):
                    try:
                        msg = event.message
                        caption = (getattr(msg, "message", None) or "").strip()
                        image_url, media_type = await self._download_telethon_media(msg)
                        if not caption and not image_url:
                            return
                        items = extract_products_from_caption(
                            caption=caption,
                            source_channel=self.channel,
                            source_message_id=int(msg.id),
                            image_url=image_url,
                            media_type=media_type,
                        )
                        if items:
                            await on_products_callback(items)
                    except Exception as inner_e:
                        log.error(f"Real-time postni qayta ishlashda xato: {inner_e}")

                log.info(f"📡 @{self.channel} real-time listener ishga tushdi!")
                await client.run_until_disconnected()
            except FloodWaitError as e:
                await asyncio.sleep(int(getattr(e, "seconds", 10)) + 1)
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.warning(f"Real-time listener uzildi (15s dan keyin qayta ulanadi): {e}")
                await asyncio.sleep(15)
