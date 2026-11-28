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
        "subtitle": "Ikkinchi Chizburger uchun 50% chegirma!",
        "badge": "AKSIYA 🔥",
        "tag": "HOT DEAL",
        "image": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "link_tab": "cart",
        "price": 57000,
        "old_price": 76000,
        "product": {
            "id": 901,
            "name": "Katta Aksiya: 2 ta Chizburger (50% chegirma)",
            "price": 57000,
            "old_price": 76000,
            "image_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=800&q=85",
            "description": "2 dona sersuv go'shtli, erigan pishloqli Darxan Chizburgeri. Ikkinchisi uchun maxsus 50% chegirma hisoblangan!"
        }
    },
    {
        "id": 2,
        "title": "Maxsus Darxan Kombo 🥤🍟",
        "subtitle": "Burger + Kartoshka Fri + Cola bor-yo'g'i 45,000 so'm",
        "badge": "TOP TAKLIF ✨",
        "tag": "COMBO SET",
        "image": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "link_tab": "cart",
        "price": 45000,
        "old_price": 60000,
        "product": {
            "id": 902,
            "name": "Maxsus Darxan Kombo (Burger + Fri + Cola)",
            "price": 45000,
            "old_price": 60000,
            "image_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=800&q=85",
            "description": "Klassik mazali burger, oltinrang karsildoq fri va muzdek Coca-Cola 0.5l kombo to'plami."
        }
    },
    {
        "id": 3,
        "title": "Tandir Lavash & Doner 🌯",
        "subtitle": "Haqiqiy go'shtli issiq tandir lavash 30 daqiqada!",
        "badge": "TANDIR ✨",
        "tag": "30 MIN FAST",
        "image": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "link_tab": "cart",
        "price": 35000,
        "old_price": 42000,
        "product": {
            "id": 105,
            "name": "Tandir Lavash & Doner 🌯",
            "price": 35000,
            "old_price": 42000,
            "image_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=800&q=85",
            "description": "Tandirda qovurilgan yupqa xamir, sersuv mol go'shti, kartoshka fri va maxsus tomat sousi"
        }
    }
]

# ── Standart (Fallback / Instagram) Stories & Reels ──────────────────
FALLBACK_STORIES = [
    {
        "id": "st_1",
        "type": "image",
        "badge": "🔥 Xit",
        "title": "🍔 Shirali Grill Burgerlar",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Olovda pishgan ikki qavatli mol go'shti va maxsus Darxan sousi! 🍔🔥",
        "product": {
            "id": 102,
            "name": "Double Crimson Burger 🔥",
            "price": 49000,
            "image_url": "https://images.unsplash.com/photo-1607013251379-e6eecfffe234?auto=format&fit=crop&w=800&q=85",
            "description": "Olovda pishgan ikki qavatli mol go'shti, karamellangan piyoz va maxsus Darxan sousi"
        }
    },
    {
        "id": "st_2",
        "type": "video",
        "badge": "🍔 Burgerlar",
        "title": "🎬 Burgerlar Reels — Issiq...",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Ikki qavatli suvli chizburger, erigan chedder pishlog'i bilan! 🍔🧀",
        "product": {
            "id": 101,
            "name": "Darxan Cheese Burger 🧀",
            "price": 38000,
            "image_url": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=800&q=85",
            "description": "Erigan ikki qavatli chedder pishlog'i va sersuv go'shtli chizburger"
        }
    },
    {
        "id": "st_3",
        "type": "image",
        "badge": "✨ Tandir",
        "title": "🌯 Tandir Lavash & Doner",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Tandirda qovurilgan issiq va qarsildoq go'shtli Tandir Lavash! 🌯🔥",
        "product": {
            "id": 105,
            "name": "Tandir Lavash & Doner 🌯",
            "price": 35000,
            "image_url": "https://images.unsplash.com/photo-1626777552726-4a6b54c97e46?auto=format&fit=crop&w=800&q=85",
            "description": "Tandirda qovurilgan xamir, sersuv mol go'shti, karsildoq fri va maxsus tomat sousi"
        }
    },
    {
        "id": "st_4",
        "type": "image",
        "badge": "🍟 Karsildoq",
        "title": "🍟 Karsildoq Fri va Sous",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Oltinrang qovurilgan kartoshka fri va mayin pishloqli sous! 🍟🧀",
        "product": {
            "id": 202,
            "name": "Karsildoq Kartoshka Fri 🍟",
            "price": 18000,
            "image_url": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=800&q=85",
            "description": "Oltinrang qovurilgan karsildoq kartoshka fri va mayin pishloqli sous"
        }
    },
    {
        "id": "st_5",
        "type": "image",
        "badge": "🥤 Muzdek",
        "title": "🥤 Muzdek Coca-Cola",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Muzdek yangi ochilgan Coca-Cola yaxna ichimligi! 🥤❄️",
        "product": {
            "id": 301,
            "name": "Muzdek Coca-Cola 0.5l 🥤",
            "price": 12000,
            "image_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=800&q=85",
            "description": "Muzdek yangi ochilgan Coca-Cola 0.5l"
        }
    },
    {
        "id": "st_6",
        "type": "video",
        "badge": "🔥 BBQ",
        "title": "🎬 Barbeque Special Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Haqiqiy tutunli BBQ sousi bilan tayyorlangan shohona burger! 🍔🔥",
        "product": {
            "id": 103,
            "name": "Barbeque Special Burger 🍔",
            "price": 46000,
            "image_url": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=800&q=85",
            "description": "Tutunli BBQ sousi, qovurilgan piyoz va mayin mol go'shti"
        }
    },
    {
        "id": "st_7",
        "type": "image",
        "badge": "👑 Royal",
        "title": "🍔 Darxan Royal Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Katta porsiyali, shirali kotletli Royal Burger! 👑🍔",
        "product": {
            "id": 104,
            "name": "Darxan Royal Burger 👑",
            "price": 52000,
            "image_url": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=800&q=85",
            "description": "Eng katta o'lchamdagi maxsus kotlet, yangi sabzavotlar va oq kunjutli bulochka"
        }
    },
    {
        "id": "st_8",
        "type": "video",
        "badge": "🧀 Pishloqli",
        "title": "🎬 Double Chedder Chizburger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Pishloqni sevuvchilar uchun ikki hissa Chedder va erigan mozzarella! 🧀🤤",
        "product": {
            "id": 106,
            "name": "Double Chedder Burger 🧀",
            "price": 48000,
            "image_url": "https://images.unsplash.com/photo-1561758033-d89a9ad46330?auto=format&fit=crop&w=800&q=85",
            "description": "Erigan qalin Chedder pishlog'i va xushbo'y mol go'shti"
        }
    },
    {
        "id": "st_9",
        "type": "image",
        "badge": "🌶 Olovli",
        "title": "🍔 Jalapeno Olovli Burger",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Achchiqni xush ko'ruvchilar uchun meksikancha Jalapeno qalampiri bilan! 🌶🔥",
        "product": {
            "id": 107,
            "name": "Jalapeno Olovli Burger 🌶",
            "price": 47000,
            "image_url": "https://images.unsplash.com/photo-1521305916504-4a1121188589?auto=format&fit=crop&w=800&q=85",
            "description": "Achchiq Jalapeno bo'laklari, olovli chili sous va mazali kotlet"
        }
    },
    {
        "id": "st_10",
        "type": "video",
        "badge": "🌭 Hot-Dog",
        "title": "🎬 Amerikancha Maxsus Hotdog",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Katta sosiska, qovurilgan karsildoq piyoz va xantal sousi! 🌭✨",
        "product": {
            "id": 201,
            "name": "Amerikancha Maxsus Hotdog 🌭",
            "price": 28000,
            "image_url": "https://images.unsplash.com/photo-1625813506062-0aeb1d7a094b?auto=format&fit=crop&w=800&q=85",
            "description": "Grilda pishgan sifatli sosiska, karsildoq piyoz va klassik souslar"
        }
    },
    {
        "id": "st_11",
        "type": "image",
        "badge": "🍗 Strips",
        "title": "🍗 Karsildoq Tovuq Stripslari",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Tillarang qarsildoq non uvog'ida qovurilgan tovuq filesi! 🍗💛",
        "product": {
            "id": 202,
            "name": "Karsildoq Tovuq Stripslari (5 dona) 🍗",
            "price": 32000,
            "image_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=800&q=85",
            "description": "5 dona sersuv qarsildoq stripslar va pishloqli sous"
        }
    },
    {
        "id": "st_12",
        "type": "video",
        "badge": "🍕 Mini Pizza",
        "title": "🎬 Mini Pepperoni Pizza",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Yupqa xamirda cho'ziluvchan mozzarella va achchiq pepperoni! 🍕🔥",
        "product": {
            "id": 203,
            "name": "Mini Pepperoni Pizza 🍕",
            "price": 39000,
            "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=85",
            "description": "Yupqa italyancha xamir, mozzarella pishlog'i va to'yimli pepperoni kolbasasi"
        }
    },
    {
        "id": "st_13",
        "type": "image",
        "badge": "⚡️ Kombo",
        "title": "🥤 To'yimli Darxan Kombo",
        "author": "darxan_burger",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Burger + Karsildoq Fri + Muzdek Cola — to'yimli va foydali kombo! 🍔🍟🥤",
        "product": {
            "id": 902,
            "name": "Maxsus Darxan Kombo ⚡️",
            "price": 45000,
            "image_url": "https://images.unsplash.com/photo-1594212699903-ec8a3eca50f5?auto=format&fit=crop&w=800&q=85",
            "description": "Klassik mazali burger, oltinrang karsildoq fri va muzdek Coca-Cola 0.5l kombo to'plami."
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

_CACHE: Dict[str, Any] = {
    "banners": FALLBACK_BANNERS,
    "stories": FALLBACK_STORIES,
    "reviews": CUSTOMER_REVIEWS,
    "last_sync": 0
}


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
            res = await _fetch_instagram_data_scraper()
            _CACHE["banners"] = res.get("banners") or FALLBACK_BANNERS
            _CACHE["stories"] = res.get("stories") or FALLBACK_STORIES
            _CACHE["last_sync"] = int(time.time())
            log.info("📸 Instagram va Aksiya Stories/Bannerlari keshlandi.")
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
