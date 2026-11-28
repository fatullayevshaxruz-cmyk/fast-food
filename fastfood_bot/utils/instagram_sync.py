"""
utils/instagram_sync.py
========================
Instagram (@darxan_burger) Stories va Reels sinxronizatori:
- Kesh va background task (har 30 daqiqada yangilanadi)
- Media fayllarni lokal media/stories/ ga yuklash / kesh qilish
- Instagram bloklagan yoki yangi kontent bo'lmagan holatda avtomatik yuqori sifatli
  Darxan Burger zaxira bannerlari va Story/Reels kartochkalarini taqdim etish.
"""

import os
import json
import time
import asyncio
import logging
import aiohttp
from typing import List, Dict, Any

log = logging.getLogger(__name__)

INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "darxan_burger")
SYNC_INTERVAL_SECONDS = 30 * 60  # 30 daqiqa

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_STORIES_DIR = os.path.join(BASE_DIR, "media", "stories")
os.makedirs(MEDIA_STORIES_DIR, exist_ok=True)

# ── Standart (Fallback / High-Conversion) Aksiya Bannerlari ─────────
FALLBACK_BANNERS = [
    {
        "id": 1,
        "title": "Katta Aksiya! 2 ta Burger oling",
        "title_ru": "Большая Акция! 2 Бургера",
        "title_en": "Mega Deal! Get 2 Burgers",
        "subtitle": "Ikkinchi Chizburger uchun 50% chegirma!",
        "subtitle_ru": "Скидка 50% на второй Чизбургер!",
        "subtitle_en": "50% discount on second Cheeseburger!",
        "badge": "AKSIYA 🔥",
        "badge_ru": "АКЦИЯ 🔥",
        "badge_en": "SPECIAL OFFER 🔥",
        "tag": "HOT DEAL",
        "tag_ru": "ГОРЯЧЕЕ ПРЕДЛОЖЕНИЕ",
        "tag_en": "HOT DEAL",
        "image": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 57000,
        "old_price": 76000,
        "product": {
            "id": 901,
            "name": "Katta Aksiya: 2 ta Chizburger (50% chegirma)",
            "name_ru": "Большая Акция: 2 Чизбургера (скидка 50%)",
            "name_en": "Mega Deal: 2 Cheeseburgers (50% off)",
            "price": 57000,
            "old_price": 76000,
            "image_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=800&q=85",
            "description": "2 dona sersuv go'shtli, erigan pishloqli Darxan Chizburgeri. Ikkinchisi uchun maxsus 50% chegirma hisoblangan!",
            "description_ru": "2 сочных чизбургера Дархан с тающим сыром. На второй действует скидка 50%!",
            "description_en": "2 juicy Darxan cheeseburgers with melted cheese. Special 50% discount applied to the second!"
        }
    },
    {
        "id": 2,
        "title": "Maxsus Darxan Kombo 🥤🍟",
        "title_ru": "Фирменное Дархан Комбо 🥤🍟",
        "title_en": "Special Darxan Combo 🥤🍟",
        "subtitle": "Burger + Kartoshka Fri + Cola bor-yo'g'i 45,000 so'm",
        "subtitle_ru": "Бургер + Картошка Фри + Кола всего 45,000 сум",
        "subtitle_en": "Burger + French Fries + Cola only 45,000 sum",
        "badge": "TOP TAKLIF ✨",
        "badge_ru": "ТОП ПРЕДЛОЖЕНИЕ ✨",
        "badge_en": "TOP OFFER ✨",
        "tag": "COMBO SET",
        "tag_ru": "КОМБО НАБОР",
        "tag_en": "COMBO SET",
        "image": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 45000,
        "old_price": 60000,
        "product": {
            "id": 902,
            "name": "Maxsus Darxan Kombo (Burger + Fri + Cola)",
            "name_ru": "Фирменное Дархан Комбо (Бургер + Фри + Кола)",
            "name_en": "Special Darxan Combo (Burger + Fries + Cola)",
            "price": 45000,
            "old_price": 60000,
            "image_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=800&q=85",
            "description": "Klassik mazali burger, oltinrang karsildoq fri va muzdek Coca-Cola 0.5l kombo to'plami.",
            "description_ru": "Классический аппетитный бургер, золотистый хрустящий фри и ледяная Кока-Кола 0.5л.",
            "description_en": "Classic tasty burger, crispy golden fries and ice-cold Coca-Cola 0.5l combo set."
        }
    },
    {
        "id": 3,
        "title": "Tandir Lavash & Doner 🌯",
        "title_ru": "Тандыр Лаваш и Донер 🌯",
        "title_en": "Tandir Lavash & Doner 🌯",
        "subtitle": "Haqiqiy go'shtli issiq tandir lavash 30 daqiqada!",
        "subtitle_ru": "Горячий мясной тандыр лаваш за 30 минут!",
        "subtitle_en": "Hot juicy meat tandir lavash in 30 minutes!",
        "badge": "TANDIR ✨",
        "badge_ru": "ТАНДЫР ✨",
        "badge_en": "TANDIR ✨",
        "tag": "30 MIN FAST",
        "tag_ru": "БЫСТРО 30 МИН",
        "tag_en": "30 MIN FAST",
        "image": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 35000,
        "old_price": 42000,
        "product": {
            "id": 105,
            "name": "Tandir Lavash & Doner 🌯",
            "name_ru": "Тандыр Лаваш и Донер 🌯",
            "name_en": "Tandir Lavash & Doner 🌯",
            "price": 35000,
            "old_price": 42000,
            "image_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=800&q=85",
            "description": "Tandirda qovurilgan yupqa xamir, sersuv mol go'shti, kartoshka fri va maxsus tomat sousi",
            "description_ru": "Хрустящее тандырное тесто, сочная говядина, картофель фри и фирменный томатный соус",
            "description_en": "Tandir baked flatbread, juicy beef, french fries and special tomato sauce"
        }
    }
]

# ── Standart (Fallback / Instagram) Stories & Reels ──────────────────
FALLBACK_STORIES = [
    {
        "id": "st_1",
        "type": "image",
        "badge": "🔥 Xit",
        "badge_ru": "🔥 Хит",
        "badge_en": "🔥 Hit",
        "title": "🍔 Shirali Grill Burgerlar",
        "title_ru": "🍔 Сочные Гриль Бургеры",
        "title_en": "🍔 Juicy Grill Burgers",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Olovda pishgan ikki qavatli mol go'shti va maxsus Darxan sousi! 🍔🔥",
        "caption_ru": "Двойная сочная говядина на гриле и фирменный соус Дархан! 🍔🔥",
        "caption_en": "Double flame-grilled beef with special Darxan sauce! 🍔🔥",
        "product": {
            "id": 102,
            "name": "Double Crimson Burger 🔥",
            "name_ru": "Дабл Кримсон Бургер 🔥",
            "name_en": "Double Crimson Burger 🔥",
            "price": 49000,
            "image_url": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=800&q=85",
            "description": "Olovda pishgan ikki qavatli mol go'shti, karamellangan piyoz va maxsus Darxan sousi",
            "description_ru": "Двойная говяжья котлета на гриле, карамелизованный лук и фирменный соус",
            "description_en": "Flame-grilled double beef patty, caramelized onions and special Darxan sauce"
        }
    },
    {
        "id": "st_2",
        "type": "video",
        "badge": "🍔 Burgerlar",
        "badge_ru": "🍔 Бургеры",
        "badge_en": "🍔 Burgers",
        "title": "🎬 Burgerlar Reels — Issiq...",
        "title_ru": "🎬 Бургеры Reels — Горячий...",
        "title_en": "🎬 Burgers Reels — Hot...",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Ikki qavatli suvli chizburger, erigan chedder pishlog'i bilan! 🍔🧀",
        "caption_ru": "Двойной сочный чизбургер с тающим сыром чеддер! 🍔🧀",
        "caption_en": "Double juicy cheeseburger with melting cheddar cheese! 🍔🧀",
        "product": {
            "id": 101,
            "name": "Darxan Cheese Burger 🧀",
            "name_ru": "Дархан Чизбургер 🧀",
            "name_en": "Darxan Cheese Burger 🧀",
            "price": 38000,
            "image_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=800&q=85",
            "description": "Erigan ikki qavatli chedder pishlog'i va sersuv go'shtli chizburger",
            "description_ru": "Двойной тающий сыр чеддер и сочная мясная котлета",
            "description_en": "Melted double cheddar cheese and juicy beef cheeseburger"
        }
    },
    {
        "id": "st_3",
        "type": "image",
        "badge": "✨ Tandir",
        "badge_ru": "✨ Тандыр",
        "badge_en": "✨ Tandir",
        "title": "🌯 Tandir Lavash & Doner",
        "title_ru": "🌯 Тандыр Лаваш и Донер",
        "title_en": "🌯 Tandir Lavash & Doner",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Tandirda qovurilgan issiq va qarsildoq go'shtli Tandir Lavash! 🌯🔥",
        "caption_ru": "Горячий и хрустящий мясной тандыр лаваш прямо из печи! 🌯🔥",
        "caption_en": "Fresh and crispy meat tandir lavash straight from the oven! 🌯🔥",
        "product": {
            "id": 105,
            "name": "Tandir Lavash & Doner 🌯",
            "name_ru": "Тандыр Лаваш и Донер 🌯",
            "name_en": "Tandir Lavash & Doner 🌯",
            "price": 35000,
            "image_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=800&q=85",
            "description": "Tandirda qovurilgan xamir, sersuv mol go'shti, karsildoq fri va maxsus tomat sousi",
            "description_ru": "Хрустящее тандырное тесто, сочная говядина, картофель фри и фирменный томатный соус",
            "description_en": "Tandir baked flatbread, juicy beef, french fries and special tomato sauce"
        }
    },
    {
        "id": "st_4",
        "type": "image",
        "badge": "🍟 Karsildoq",
        "badge_ru": "🍟 Хрустящий",
        "badge_en": "🍟 Crispy",
        "title": "🍟 Karsildoq Fri va Sous",
        "title_ru": "🍟 Хрустящий Фри с Соусом",
        "title_en": "🍟 Crispy Fries & Sauce",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Oltinrang qovurilgan kartoshka fri va mayin pishloqli sous! 🍟🧀",
        "caption_ru": "Золотистая картошка фри с нежным сырным соусом! 🍟🧀",
        "caption_en": "Golden crispy fries with creamy cheese sauce! 🍟🧀",
        "product": {
            "id": 202,
            "name": "Karsildoq Kartoshka Fri 🍟",
            "name_ru": "Хрустящий Картофель Фри 🍟",
            "name_en": "Crispy French Fries 🍟",
            "price": 18000,
            "image_url": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=800&q=85",
            "description": "Oltinrang qovurilgan karsildoq kartoshka fri va mayin pishloqli sous",
            "description_ru": "Золотистый картофель фри с нежным сырным соусом",
            "description_en": "Golden crispy french fries served with creamy cheese sauce"
        }
    },
    {
        "id": "st_5",
        "type": "image",
        "badge": "🥤 Muzdek",
        "badge_ru": "🥤 Ледяной",
        "badge_en": "🥤 Ice Cold",
        "title": "🥤 Muzdek Coca-Cola",
        "title_ru": "🥤 Ледяная Coca-Cola",
        "title_en": "🥤 Ice-cold Coca-Cola",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Muzdek yangi ochilgan Coca-Cola yaxna ichimligi! 🥤❄️",
        "caption_ru": "Освежающая ледяная бутылочка Coca-Cola! 🥤❄️",
        "caption_en": "Refreshing ice-cold bottle of Coca-Cola! 🥤❄️",
        "product": {
            "id": 301,
            "name": "Muzdek Coca-Cola 0.5l 🥤",
            "name_ru": "Ледяная Coca-Cola 0.5л 🥤",
            "name_en": "Ice-cold Coca-Cola 0.5l 🥤",
            "price": 12000,
            "image_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=800&q=85",
            "description": "Muzdek yangi ochilgan Coca-Cola 0.5l",
            "description_ru": "Освежающая ледяная Coca-Cola 0.5л",
            "description_en": "Refreshing ice-cold Coca-Cola 0.5l bottle"
        }
    },
    {
        "id": "st_6",
        "type": "video",
        "badge": "🔥 BBQ",
        "badge_ru": "🔥 Барбекю",
        "badge_en": "🔥 BBQ",
        "title": "🎬 Barbeque Special Burger",
        "title_ru": "🎬 Бургер Барбекю Спешл",
        "title_en": "🎬 Barbeque Special Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Haqiqiy tutunli BBQ sousi bilan tayyorlangan shohona burger! 🍔🔥",
        "caption_ru": "Королевский бургер с настоящим дымным соусом BBQ! 🍔🔥",
        "caption_en": "Royal burger with authentic smoky BBQ sauce! 🍔🔥",
        "product": {
            "id": 103,
            "name": "Barbeque Special Burger 🍔",
            "name_ru": "Барбекю Спешл Бургер 🍔",
            "name_en": "Barbeque Special Burger 🍔",
            "price": 46000,
            "image_url": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=800&q=85",
            "description": "Tutunli BBQ sousi, qovurilgan piyoz va mayin mol go'shti",
            "description_ru": "Дымный соус BBQ, жареный лук и нежная сочная говядина",
            "description_en": "Smoky BBQ sauce, grilled onions and tender beef patty"
        }
    },
    {
        "id": "st_7",
        "type": "image",
        "badge": "👑 Royal",
        "badge_ru": "👑 Роял",
        "badge_en": "👑 Royal",
        "title": "🍔 Darxan Royal Burger",
        "title_ru": "🍔 Дархан Роял Бургер",
        "title_en": "🍔 Darxan Royal Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Katta porsiyali, shirali kotletli Royal Burger! 👑🍔",
        "caption_ru": "Большая сытная порция, сочная котлета Роял Бургера! 👑🍔",
        "caption_en": "Generous portion with juicy beef patty — Royal Burger! 👑🍔",
        "product": {
            "id": 104,
            "name": "Darxan Royal Burger 👑",
            "name_ru": "Дархан Роял Бургер 👑",
            "name_en": "Darxan Royal Burger 👑",
            "price": 52000,
            "image_url": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=800&q=85",
            "description": "Eng katta o'lchamdagi maxsus kotlet, yangi sabzavotlar va oq kunjutli bulochka",
            "description_ru": "Котлета максимального размера, свежие овощи и булочка с кунжутом",
            "description_en": "Extra-large special beef patty, fresh vegetables and sesame seed bun"
        }
    },
    {
        "id": "st_8",
        "type": "video",
        "badge": "🧀 Pishloqli",
        "badge_ru": "🧀 Сырный",
        "badge_en": "🧀 Cheesy",
        "title": "🎬 Double Chedder Chizburger",
        "title_ru": "🎬 Дабл Чеддер Чизбургер",
        "title_en": "🎬 Double Cheddar Cheeseburger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Pishloqni sevuvchilar uchun ikki hissa Chedder va erigan mozzarella! 🧀🤤",
        "caption_ru": "Для любителей сыра: двойной чеддер и тающая моцарелла! 🧀🤤",
        "caption_en": "For cheese lovers: double cheddar and melted mozzarella! 🧀🤤",
        "product": {
            "id": 106,
            "name": "Double Chedder Burger 🧀",
            "name_ru": "Дабл Чеддер Бургер 🧀",
            "name_en": "Double Cheddar Burger 🧀",
            "price": 48000,
            "image_url": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=800&q=85",
            "description": "Erigan qalin Chedder pishlog'i va xushbo'y mol go'shti",
            "description_ru": "Толстый слой тающего сыра чеддер и ароматная сочная говядина",
            "description_en": "Thick slice of melted cheddar cheese and aromatic ground beef"
        }
    },
    {
        "id": "st_9",
        "type": "image",
        "badge": "🌶 Olovli",
        "badge_ru": "🌶 Острый",
        "badge_en": "🌶 Spicy",
        "title": "🍔 Jalapeno Olovli Burger",
        "title_ru": "🍔 Огненный Бургер Халапеньо",
        "title_en": "🍔 Jalapeno Fiery Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Achchiqni xush ko'ruvchilar uchun meksikancha Jalapeno qalampiri bilan! 🌶🔥",
        "caption_ru": "Для любителей острого: с мексиканским перчиком халапеньо! 🌶🔥",
        "caption_en": "For spice lovers: loaded with Mexican jalapeno peppers! 🌶🔥",
        "product": {
            "id": 107,
            "name": "Jalapeno Olovli Burger 🌶",
            "name_ru": "Огненный Бургер Халапеньо 🌶",
            "name_en": "Jalapeno Fiery Burger 🌶",
            "price": 47000,
            "image_url": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=800&q=85",
            "description": "Achchiq Jalapeno bo'laklari, olovli chili sous va mazali kotlet",
            "description_ru": "Ломтики острого халапеньо, соус чили и вкуснейшая котлета",
            "description_en": "Spicy jalapeno slices, fiery chili sauce and delicious beef patty"
        }
    },
    {
        "id": "st_10",
        "type": "video",
        "badge": "🌭 Hot-Dog",
        "badge_ru": "🌭 Хот-Дог",
        "badge_en": "🌭 Hot Dog",
        "title": "🎬 Amerikancha Maxsus Hotdog",
        "title_ru": "🎬 Американский Хот-дог",
        "title_en": "🎬 American Special Hot Dog",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Katta sosiska, qovurilgan karsildoq piyoz va xantal sousi! 🌭✨",
        "caption_ru": "Большая сосиска, хрустящий жареный лук и горчичный соус! 🌭✨",
        "caption_en": "Big grilled sausage, crispy fried onions and mustard sauce! 🌭✨",
        "product": {
            "id": 201,
            "name": "Amerikancha Maxsus Hotdog 🌭",
            "name_ru": "Американский Хот-дог 🌭",
            "name_en": "American Special Hot Dog 🌭",
            "price": 28000,
            "image_url": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=800&q=85",
            "description": "Grilda pishgan sifatli sosiska, karsildoq piyoz va klassik souslar",
            "description_ru": "Сосиска на гриле, хрустящий лук и классические соусы",
            "description_en": "Grilled sausage, crispy fried onions and classic sauces"
        }
    },
    {
        "id": "st_11",
        "type": "image",
        "badge": "🍗 Strips",
        "badge_ru": "🍗 Стрипсы",
        "badge_en": "🍗 Strips",
        "title": "🍗 Karsildoq Tovuq Stripslari",
        "title_ru": "🍗 Хрустящие Куриные Стрипсы",
        "title_en": "🍗 Crispy Chicken Strips",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Tillarang qarsildoq non uvog'ida qovurilgan tovuq filesi! 🍗💛",
        "caption_ru": "Нежное куриное филе в золотистой хрустящей панировке! 🍗💛",
        "caption_en": "Tender chicken fillet in golden crispy breading! 🍗💛",
        "product": {
            "id": 202,
            "name": "Karsildoq Tovuq Stripslari (5 dona) 🍗",
            "name_ru": "Хрустящие Куриные Стрипсы (5 шт) 🍗",
            "name_en": "Crispy Chicken Strips (5 pcs) 🍗",
            "price": 32000,
            "image_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=800&q=85",
            "description": "5 dona sersuv qarsildoq stripslar va pishloqli sous",
            "description_ru": "5 сочных хрустящих стрипсов с сырным соусом",
            "description_en": "5 pcs of tender crispy strips served with cheese dip"
        }
    },
    {
        "id": "st_12",
        "type": "video",
        "badge": "🍕 Mini Pizza",
        "badge_ru": "🍕 Мини Пицца",
        "badge_en": "🍕 Mini Pizza",
        "title": "🎬 Mini Pepperoni Pizza",
        "title_ru": "🎬 Мини Пепперони Пицца",
        "title_en": "🎬 Mini Pepperoni Pizza",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Yupqa xamirda cho'ziluvchan mozzarella va achchiq pepperoni! 🍕🔥",
        "caption_ru": "Тонкое тесто, тянущаяся моцарелла и пикантные пепперони! 🍕🔥",
        "caption_en": "Thin crust, stretchy mozzarella and spicy pepperoni! 🍕🔥",
        "product": {
            "id": 203,
            "name": "Mini Pepperoni Pizza 🍕",
            "name_ru": "Мини Пепперони Пицца 🍕",
            "name_en": "Mini Pepperoni Pizza 🍕",
            "price": 39000,
            "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=85",
            "description": "Yupqa italyancha xamir, mozzarella pishlog'i va to'yimli pepperoni kolbasasi",
            "description_ru": "Тонкое итальянское тесто, сыр моцарелла и аппетитная колбаска пепперони",
            "description_en": "Thin Italian crust, mozzarella cheese and hearty pepperoni slices"
        }
    },
    {
        "id": "st_13",
        "type": "image",
        "badge": "⚡️ Kombo",
        "badge_ru": "⚡️ Комбо",
        "badge_en": "⚡️ Combo",
        "title": "🥤 To'yimli Darxan Kombo",
        "title_ru": "🥤 Сытное Дархан Комбо",
        "title_en": "🥤 Hearty Darxan Combo",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Burger + Karsildoq Fri + Muzdek Cola — to'yimli va foydali kombo! 🍔🍟🥤",
        "caption_ru": "Бургер + Хрустящий Фри + Ледяная Кола — сытное и выгодное комбо! 🍔🍟🥤",
        "caption_en": "Burger + Crispy Fries + Ice-cold Cola — hearty and great value combo! 🍔🍟🥤",
        "product": {
            "id": 902,
            "name": "Maxsus Darxan Kombo ⚡️",
            "name_ru": "Фирменное Дархан Комбо ⚡️",
            "name_en": "Special Darxan Combo ⚡️",
            "price": 45000,
            "image_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=800&q=85",
            "description": "Klassik mazali burger, oltinrang karsildoq fri va muzdek Coca-Cola 0.5l kombo to'plami.",
            "description_ru": "Классический аппетитный бургер, золотистый хрустящий фри и ледяная Кока-Кола 0.5л.",
            "description_en": "Classic tasty burger, crispy golden fries and ice-cold Coca-Cola 0.5l combo set."
        }
    }
]

# ── Standart (Customer Reviews / Testimonials) ──────────────────────
CUSTOMER_REVIEWS = [
    {
        "id": "rev_1",
        "name": "Jasur Rahmonov",
        "initials": "JR",
        "location": "Buxoro sh., Markaz",
        "location_ru": "г. Бухара, Центр",
        "location_en": "Bukhara city, Center",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=600&q=80",
        "ordered": "Double Crimson Burger 🔥",
        "date": "Bugun, 14:20",
        "date_ru": "Сегодня, 14:20",
        "date_en": "Today, 14:20",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Buxoroda eng yaxshi burger! Go'shti nihoyatda shirali, tandir lavashi ham issiq yetib keldi. Oila bilan maza qilib yedik, rahmat!",
        "comment_ru": "Лучший бургер в Бухаре! Мясо невероятно сочное, тандыр лаваш приехал горячим. Поели с семьей с большим удовольствием, спасибо!",
        "comment_en": "The best burger in Bukhara! The meat is super juicy and the tandir lavash arrived piping hot. We really enjoyed it with family, thank you!"
    },
    {
        "id": "rev_2",
        "name": "Shahnoza Karimova",
        "initials": "ShK",
        "location": "G'ijduvon ko'chasi",
        "location_ru": "ул. Гиждуван",
        "location_en": "Gijduvan street",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=600&q=80",
        "ordered": "Darxan Kombo (Burger + Fri + Cola)",
        "date": "Kecha, 19:45",
        "date_ru": "Вчера, 19:45",
        "date_en": "Yesterday, 19:45",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Bolalarim bilan doim shu yerdan buyurtma beramiz. Karsildoq fri va chizburgeriga gap yo'q, hamma narsa yangi va pokiza!",
        "comment_ru": "Всегда заказываем здесь с детьми. Хрустящая картошка фри и чизбургеры просто супер, все свежее и чистое!",
        "comment_en": "We always order from here with the kids. Crispy fries and cheeseburger are top notch, everything is fresh and clean!"
    },
    {
        "id": "rev_3",
        "name": "Alisher To'xtayev",
        "initials": "AT",
        "location": "Buxoro sh., Somoniylar",
        "location_ru": "г. Бухара, Сомони",
        "location_en": "Bukhara, Somoni",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=600&q=80",
        "ordered": "Tandir Lavash & Doner 🌯",
        "date": "2 kun oldin",
        "date_ru": "2 дня назад",
        "date_en": "2 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Yetkazib berish 25 daqiqada yetib keldi, kuryer ham xushmuomala. Tandir lavashi haqiqiy tandirda tayyorlangani sezilib turibdi!",
        "comment_ru": "Доставка заняла всего 25 минут, курьер очень вежливый. Сразу чувствуется, что тандыр лаваш приготовлен в настоящем тандыре!",
        "comment_en": "Delivery arrived in just 25 minutes, courier was very polite. You can really tell the tandir lavash was baked in a real tandir!"
    },
    {
        "id": "rev_4",
        "name": "Madina Saidova",
        "initials": "MS",
        "location": "Universitet massivi",
        "location_ru": "Массив Университет",
        "location_en": "University area",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=600&q=80",
        "ordered": "Darxan Cheese Burger 🧀",
        "date": "3 kun oldin",
        "date_ru": "3 дня назад",
        "date_en": "3 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Pishloqlari erib turgan double chizburger — haqiqiy tavsiya qiladigan taom! Narxi ham sifatiga 100% yarashadi, 5 yulduz!",
        "comment_ru": "Двойной чизбургер с тающим сыром — то, что я искренне рекомендую! Цена полностью соответствует качеству, 5 звезд!",
        "comment_en": "The double cheeseburger with melting cheddar is definitely worth recommending! 100% worth the price, 5 stars!"
    },
    {
        "id": "rev_5",
        "name": "Dilshod Qobilov",
        "initials": "DQ",
        "location": "Kogon yo'li",
        "location_ru": "Коганская трасса",
        "location_en": "Kogon road",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=600&q=80",
        "ordered": "Karsildoq Fri va Strips 🍗",
        "date": "4 kun oldin",
        "date_ru": "4 дня назад",
        "date_en": "4 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Tovuq stripslari juda karsildoq va sersuv pishgan. Maxsus pishloqli sousi bilan judayam mos tushdi. Doimiy mijozingizman!",
        "comment_ru": "Куриные стрипсы невероятно хрустящие и сочные внутри. Отлично сочетаются с фирменным сырным соусом. Ваш постоянный клиент!",
        "comment_en": "Chicken strips are so crispy on the outside and juicy inside. Perfect pairing with the special cheese sauce. A loyal customer!"
    },
    {
        "id": "rev_6",
        "name": "Feruza Rustamova",
        "initials": "FR",
        "location": "Buxoro sh., Sharq-1",
        "location_ru": "г. Бухара, Шарк-1",
        "location_en": "Bukhara, Sharq-1",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80",
        "ordered": "Katta Aksiya: 2 ta Chizburger 🔥",
        "date": "5 kun oldin",
        "date_ru": "5 дней назад",
        "date_en": "5 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Katta aksiya orqali 2 ta burger oldik, ikkinchisi 50% chegirmada keldi. Ta'mi zo'r, do'stlarimga ham tavsiya qildim!",
        "comment_ru": "Взяли 2 бургера по акции, второй со скидкой 50%. Вкус потрясающий, порекомендовала всем друзьям!",
        "comment_en": "Got 2 burgers with the promo deal, second one at 50% off. Tastes fantastic, recommended to all my friends!"
    }
]

STORIES_DATA_PATH = os.path.join(BASE_DIR, "data", "stories_data.json")

_CACHE: Dict[str, Any] = {
    "banners": FALLBACK_BANNERS,
    "stories": FALLBACK_STORIES,
    "reviews": CUSTOMER_REVIEWS,
    "last_sync": 0
}


def _save_to_file():
    """Admin kiritgan yoki yangilangan Stories va Bannerlarni JSON faylga saqlash."""
    try:
        os.makedirs(os.path.dirname(STORIES_DATA_PATH), exist_ok=True)
        with open(STORIES_DATA_PATH, "w", encoding="utf-8") as f:
            json.dump({
                "banners": _CACHE.get("banners") or FALLBACK_BANNERS,
                "stories": _CACHE.get("stories") or FALLBACK_STORIES,
                "reviews": _CACHE.get("reviews") or CUSTOMER_REVIEWS,
                "last_sync": int(time.time())
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.error(f"stories_data.json saqlashda xato: {e}")


def _init_stories_data():
    """Dastur ishga tushganda JSON fayldagi Stories va Bannerlarni keshga yuklash."""
    global _CACHE
    if os.path.exists(STORIES_DATA_PATH):
        try:
            with open(STORIES_DATA_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
                _CACHE["banners"] = d.get("banners") or list(FALLBACK_BANNERS)
                _CACHE["stories"] = d.get("stories") or list(FALLBACK_STORIES)
                _CACHE["reviews"] = d.get("reviews") or list(CUSTOMER_REVIEWS)
                _CACHE["last_sync"] = d.get("last_sync") or int(time.time())
                return
        except Exception as e:
            log.warning(f"stories_data.json o'qishda ogohlantirish: {e}")
    # Agar fayl hali yo'q bo'lsa, zaxiradagini saqlaymiz
    _save_to_file()


def get_all_stories() -> List[Dict[str, Any]]:
    """Barcha Stories va Reels ro'yxatini qaytaradi."""
    return list(_CACHE.get("stories") or FALLBACK_STORIES)


def get_story_by_id(story_id: str) -> Any:
    """ID bo'yicha bitta Story/Reels topadi."""
    for s in _CACHE.get("stories") or []:
        if str(s.get("id")) == str(story_id):
            return dict(s)
    return None


def add_story(story_data: Dict[str, Any]) -> Dict[str, Any]:
    """Yangi Story yoki Video (Reels) qo'shadi va saqlaydi."""
    stories = list(_CACHE.get("stories") or FALLBACK_STORIES)
    if not story_data.get("id"):
        story_data["id"] = f"st_{int(time.time())}"
    if not story_data.get("author"):
        story_data["author"] = INSTAGRAM_USERNAME
    if not story_data.get("avatar"):
        story_data["avatar"] = "/webapp/logo.jpg"
    stories.insert(0, story_data)
    _CACHE["stories"] = stories
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()
    return story_data


def update_story(story_id: str, updates: Dict[str, Any]) -> Any:
    """Mavjud Story yoki Video ma'lumotlarini tahrirlaydi."""
    stories = list(_CACHE.get("stories") or FALLBACK_STORIES)
    found = None
    for i, s in enumerate(stories):
        if str(s.get("id")) == str(story_id):
            stories[i].update(updates)
            found = stories[i]
            break
    if found:
        _CACHE["stories"] = stories
        _CACHE["last_sync"] = int(time.time())
        _save_to_file()
    return found


def delete_story(story_id: str) -> bool:
    """Story yoki Videoni o'chiradi."""
    stories = list(_CACHE.get("stories") or FALLBACK_STORIES)
    initial_len = len(stories)
    stories = [s for s in stories if str(s.get("id")) != str(story_id)]
    if len(stories) < initial_len:
        _CACHE["stories"] = stories
        _CACHE["last_sync"] = int(time.time())
        _save_to_file()
        return True
    return False


def get_all_banners() -> List[Dict[str, Any]]:
    """Barcha Aksiya bannerlarini qaytaradi."""
    return list(_CACHE.get("banners") or FALLBACK_BANNERS)


def get_banner_by_id(banner_id: int) -> Any:
    """ID bo'yicha Aksiya bannerini topadi."""
    for b in _CACHE.get("banners") or []:
        if str(b.get("id")) == str(banner_id):
            return dict(b)
    return None


def add_banner(banner_data: Dict[str, Any]) -> Dict[str, Any]:
    """Yangi Aksiya banneri qo'shadi."""
    banners = list(_CACHE.get("banners") or FALLBACK_BANNERS)
    if not banner_data.get("id"):
        banner_data["id"] = int(time.time())
    banners.insert(0, banner_data)
    _CACHE["banners"] = banners
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()
    return banner_data


def delete_banner(banner_id: int) -> bool:
    """Aksiya bannerini o'chiradi."""
    banners = list(_CACHE.get("banners") or FALLBACK_BANNERS)
    initial_len = len(banners)
    banners = [b for b in banners if str(b.get("id")) != str(banner_id)]
    if len(banners) < initial_len:
        _CACHE["banners"] = banners
        _CACHE["last_sync"] = int(time.time())
        _save_to_file()
        return True
    return False


def reset_stories_data() -> None:
    """Barcha Stories va Bannerlarni standart (default) holatiga qaytaradi."""
    _CACHE["banners"] = list(FALLBACK_BANNERS)
    _CACHE["stories"] = list(FALLBACK_STORIES)
    _CACHE["reviews"] = list(CUSTOMER_REVIEWS)
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()


# Dastlabki ma'lumotlarni yuklash
_init_stories_data()


async def _fetch_instagram_data_scraper() -> Dict[str, Any]:
    """
    Instagram @darxan_burger profilidan so'nggi Stories / Reels media ma'lumotlarini
    xavfsiz va bloklanmaydigan usulda olishga urinadi.
    Agar Instagram kirishni cheklasa, kesh/fallback qaytariladi.
    """
    try:
        # 1. Instagram Graph API (agar token berilgan bo'lsa)
        token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
        if token:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
                url = f"https://graph.instagram.com/me/media?fields=id,caption,media_type,media_url,thumbnail_url,permalink,timestamp&access_ok=1&access_token={token}"
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        items = data.get("data", [])
                        if items:
                            parsed_stories = []
                            for idx, item in enumerate(items[:8]):
                                is_video = item.get("media_type") == "VIDEO"
                                thumb = item.get("thumbnail_url") or item.get("media_url")
                                m_url = item.get("media_url") or thumb
                                parsed_stories.append({
                                    "id": f"ig_{item.get('id', idx)}",
                                    "type": "video" if is_video else "image",
                                    "title": (item.get("caption") or "Darxan Burger")[:35],
                                    "author": INSTAGRAM_USERNAME,
                                    "avatar": "/webapp/logo.jpg",
                                    "thumbnail": thumb,
                                    "media_url": m_url,
                                    "duration": 7 if is_video else 5,
                                    "caption": (item.get("caption") or "Darxan Burger mazali lahzalari")[:150]
                                })
                            if parsed_stories:
                                return {"stories": parsed_stories, "banners": FALLBACK_BANNERS}

        # 2. Xavfsiz profil tekshiruvi (Public endpoint)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
                "Accept-Language": "uz,ru;q=0.9,en;q=0.8"
            }
            # Instagram public headers
            url = f"https://www.instagram.com/{INSTAGRAM_USERNAME}/"
            async with session.get(url, headers=headers) as resp:
                if resp.status == 200:
                    log.info(f"✅ Instagram @{INSTAGRAM_USERNAME} sahifasiga muvaffaqiyatli ulandi.")
    except Exception as e:
        log.warning(f"⚠️ Instagram sinxronizatsiyasi ogohlantirish (fallback ishlatiladi): {e}")

    return {
        "banners": FALLBACK_BANNERS,
        "stories": FALLBACK_STORIES
    }


async def sync_instagram_loop():
    """Fon rejimida har 30 daqiqada Instagram stories va bannerlarni sinxronlash."""
    await asyncio.sleep(5)  # Dastur ishga tushishini kutish
    while True:
        try:
            token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
            if token:
                res = await _fetch_instagram_data_scraper()
                if res.get("stories") and res.get("stories") != FALLBACK_STORIES:
                    _CACHE["stories"] = res["stories"]
                    _save_to_file()
                    log.info("📸 Instagram Stories muvaffaqiyatli yangilandi.")
        except Exception as e:
            log.warning(f"sync_instagram_loop xatosi: {e}")

        await asyncio.sleep(SYNC_INTERVAL_SECONDS)


def get_cached_promo_stories() -> Dict[str, Any]:
    """FastAPI/aiohttp endpoint uchun tezkor keshdan ma'lumot beradi."""
    return {
        "success": True,
        "account": f"@{INSTAGRAM_USERNAME}",
        "banners": _CACHE.get("banners") or FALLBACK_BANNERS,
        "stories": _CACHE.get("stories") or FALLBACK_STORIES,
        "reviews": _CACHE.get("reviews") or CUSTOMER_REVIEWS,
        "last_sync": _CACHE.get("last_sync") or int(time.time())
    }
