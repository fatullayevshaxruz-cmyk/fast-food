"""
utils/instagram_sync.py
========================
Roma Pizza (@romapizza_bukhara) Stories, Reels va Aksiya Bannerlari sinxronizatori:
- Kesh va background task (har 30 daqiqada yangilanadi)
- Media fayllarni lokal media/stories/ ga yuklash / kesh qilish
- Instagram/Telegram bloklagan yoki yangi kontent bo'lmagan holatda avtomatik yuqori sifatli
  Roma Pizza Bukhara bannerlari, Story/Reels kartochkalari va mijoz izohlarini taqdim etish.
"""

import os
import json
import time
import asyncio
import logging
import aiohttp
from typing import List, Dict, Any

log = logging.getLogger(__name__)

INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "romapizza_bukhara")
SYNC_INTERVAL_SECONDS = 30 * 60  # 30 daqiqa

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_STORIES_DIR = os.path.join(BASE_DIR, "media", "stories")
os.makedirs(MEDIA_STORIES_DIR, exist_ok=True)

# ── Standart (Fallback / High-Conversion) Roma Pizza Aksiya Bannerlari ──
FALLBACK_BANNERS = [
    {
        "id": 1,
        "title": "Katta Aksiya! 2 ta Pizza oling 🍕",
        "title_ru": "Большая Акция! 2 Пиццы 🍕",
        "title_en": "Mega Deal! Get 2 Pizzas 🍕",
        "subtitle": "Ikkinchi Pepperoni pitssasi uchun 50% chegirma!",
        "subtitle_ru": "Скидка 50% на вторую пиццу Пепперони!",
        "subtitle_en": "50% discount on second Pepperoni Pizza!",
        "badge": "AKSIYA 🔥",
        "badge_ru": "АКЦИЯ 🔥",
        "badge_en": "SPECIAL OFFER 🔥",
        "tag": "HOT DEAL",
        "tag_ru": "ГОРЯЧЕЕ ПРЕДЛОЖЕНИЕ",
        "tag_en": "HOT DEAL",
        "image": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 103000,
        "old_price": 138000,
        "product": {
            "id": 901,
            "name": "Katta Aksiya: 2 ta Pepperoni Pizza (50% chegirma)",
            "name_ru": "Большая Акция: 2 Пиццы Пепперони (скидка 50%)",
            "name_en": "Mega Deal: 2 Pepperoni Pizzas (50% off)",
            "price": 103000,
            "old_price": 138000,
            "image_url": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=800&q=85",
            "description": "2 dona issiq pechda pishirilgan cho'ziluvchan motsarellali Roma Pepperoni pitssasi. Ikkinchisi uchun 50% chegirma!",
            "description_ru": "2 горячие пиццы Пепперони из печи с тянущейся моцареллой от Roma Pizza. На вторую скидка 50%!",
            "description_en": "2 hot oven-baked Pepperoni pizzas with stretchy mozzarella from Roma Pizza. 50% off the second!"
        }
    },
    {
        "id": 2,
        "title": "Roma Juftlik Kombo 🍕🥤",
        "title_ru": "Рома Комбо на двоих 🍕🥤",
        "title_en": "Roma Duo Combo 🍕🥤",
        "subtitle": "Pepperoni + Margarita + Coca-Cola 1.5L bor-yo'g'i 119,000 so'm",
        "subtitle_ru": "Пепперони + Маргарита + Кока-Кола 1.5л всего за 119,000 сум",
        "subtitle_en": "Pepperoni + Margherita + Coca-Cola 1.5L only 119,000 sum",
        "badge": "TOP TAKLIF ✨",
        "badge_ru": "ТОП ПРЕДЛОЖЕНИЕ ✨",
        "badge_en": "TOP OFFER ✨",
        "tag": "COMBO SET",
        "tag_ru": "КОМБО НАБОР",
        "tag_en": "COMBO SET",
        "image": "https://images.unsplash.com/photo-1534308983496-4fabb1a015ee?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 119000,
        "old_price": 146000,
        "product": {
            "id": 902,
            "name": "Roma Juftlik Kombo (2 ta Pizza + Cola 1.5L)",
            "name_ru": "Рома Комбо на двоих (2 Пиццы + Кола 1.5л)",
            "name_en": "Roma Duo Combo (2 Pizzas + Cola 1.5L)",
            "price": 119000,
            "old_price": 146000,
            "image_url": "https://images.unsplash.com/photo-1534308983496-4fabb1a015ee?auto=format&fit=crop&w=800&q=85",
            "description": "30 sm Pepperoni va 30 sm Margarita pitssalari hamda muzdek Coca-Cola 1.5L kombo to'plami.",
            "description_ru": "Пиццы Пепперони 30 см и Маргарита 30 см с ледяной Coca-Cola 1.5л в одном комбо.",
            "description_en": "30cm Pepperoni & 30cm Margherita pizzas with ice-cold Coca-Cola 1.5L combo set."
        }
    },
    {
        "id": 3,
        "title": "4 Pishloq (Quattro Formaggi) 🧀",
        "title_ru": "4 Сыра (Кватро Формаджи) 🧀",
        "title_en": "Four Cheese Pizza 🧀",
        "subtitle": "Haqiqiy italyan pishloqlari bilan pechdan 30 daqiqada!",
        "subtitle_ru": "Настоящие итальянские сыры из печи за 30 минут!",
        "subtitle_en": "Authentic Italian cheeses hot from the oven in 30 min!",
        "badge": "CHEEZY ✨",
        "badge_ru": "СЫРНАЯ ✨",
        "badge_en": "CHEEZY ✨",
        "tag": "30 MIN FAST",
        "tag_ru": "БЫСТРО 30 МИН",
        "tag_en": "30 MIN FAST",
        "image": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=1200&q=85",
        "button_text": "Buyurtma berish",
        "button_text_ru": "Заказать",
        "button_text_en": "Order now",
        "link_tab": "cart",
        "price": 75000,
        "old_price": 89000,
        "product": {
            "id": 105,
            "name": "4 Pishloq (Quattro Formaggi) 🧀",
            "name_ru": "4 Сыра (Кватро Формаджи) 🧀",
            "name_en": "Four Cheese Pizza 🧀",
            "price": 75000,
            "old_price": 89000,
            "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=85",
            "description": "Motsarella, cheddar, parmezan va dor-blyu pishloqlaridan tayyorlangan mayin pitssa.",
            "description_ru": "Нежная пицца из моцареллы, чеддера, пармезана и дор-блю.",
            "description_en": "Rich pizza crafted with mozzarella, cheddar, parmesan and blue cheese."
        }
    }
]

# ── Standart (Fallback / @romapizza_bukhara) Stories & Reels ──────────
FALLBACK_STORIES = [
    {
        "id": "st_1",
        "type": "image",
        "badge": "🔥 Xit",
        "badge_ru": "🔥 Хит",
        "badge_en": "🔥 Hit",
        "title": "🍕 Pepperoni Pizza Xit",
        "title_ru": "🍕 Пепперони Пицца Хит",
        "title_en": "🍕 Pepperoni Pizza Hit",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Olovli pechda pishgan yupqa xamir, ko'p motsarella va klassik pepperoni! 🍕🔥",
        "caption_ru": "Тонкое тесто из горячей печи, много моцареллы и классическая пепперони! 🍕🔥",
        "caption_en": "Thin crust from the hot oven, extra mozzarella and classic pepperoni! 🍕🔥",
        "product": {
            "id": 1,
            "name": "Pepperoni Pizza 🍕",
            "name_ru": "Пепперони Пицца 🍕",
            "name_en": "Pepperoni Pizza 🍕",
            "price": 69000,
            "image_url": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=800&q=85",
            "description": "Klassik pepperoni kolbasasi, cho'ziluvchan motsarella pishlog'i, maxsus tomat sousi.",
            "description_ru": "Классическая пепперони, тянущаяся моцарелла и фирменный томатный соус.",
            "description_en": "Classic pepperoni, stretchy mozzarella cheese and signature tomato sauce."
        }
    },
    {
        "id": "st_2",
        "type": "video",
        "badge": "🧀 Pishloqli",
        "badge_ru": "🧀 Сырная",
        "badge_en": "🧀 Cheesy",
        "title": "🎬 4 Pishloq Reels — Issiq...",
        "title_ru": "🎬 4 Сыра Reels — Горячая...",
        "title_en": "🎬 4 Cheese Reels — Hot...",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Cho'zilib turgan 4 xil italyan pishlog'i — haqiqiy lazzat! 🧀🍕",
        "caption_ru": "Тянущиеся 4 вида итальянских сыров — настоящее наслаждение! 🧀🍕",
        "caption_en": "Stretchy 4 Italian cheeses straight from the oven — pure delight! 🧀🍕",
        "product": {
            "id": 3,
            "name": "4 Pishloq (Quattro Formaggi) 🧀",
            "name_ru": "4 Сыра (Кватро Формаджи) 🧀",
            "name_en": "Four Cheese Pizza 🧀",
            "price": 75000,
            "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=85",
            "description": "Motsarella, cheddar, parmezan va dor-blyu pishloqlarining mukammal uyg'unligi.",
            "description_ru": "Идеальное сочетание моцареллы, чеддера, пармезана и дор-блю.",
            "description_en": "Perfect blend of mozzarella, cheddar, parmesan and blue cheese."
        }
    },
    {
        "id": "st_3",
        "type": "image",
        "badge": "✨ Klassika",
        "badge_ru": "✨ Классика",
        "badge_en": "✨ Classic",
        "title": "🍅 Margarita Pizza",
        "title_ru": "🍅 Пицца Маргарита",
        "title_en": "🍅 Margherita Pizza",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Yangi pomidor, rayhon va mayin motsarella — haqiqiy Neapol uslubi! 🍅🌿",
        "caption_ru": "Свежие томаты, базилик и нежная моцарелла — классика Неаполя! 🍅🌿",
        "caption_en": "Fresh tomatoes, basil leaves and creamy mozzarella — true Neapolitan style! 🍅🌿",
        "product": {
            "id": 2,
            "name": "Margarita Pizza 🍅",
            "name_ru": "Пицца Маргарита 🍅",
            "name_en": "Margherita Pizza 🍅",
            "price": 59000,
            "image_url": "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=800&q=85",
            "description": "Yangi pomidor bo'laklari, motsarella pishlog'i, xushbo'y rayhon va italyan tomat sousi.",
            "description_ru": "Свежие томаты, сыр моцарелла, ароматный базилик и итальянский томатный соус.",
            "description_en": "Fresh tomatoes, mozzarella cheese, aromatic basil and Italian tomato sauce."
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
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Oltinrang qovurilgan kartoshka fri va mayin pishloqli sous! 🍟🧀",
        "caption_ru": "Золотистая картошка фри с нежным сырным соусом! 🍟🧀",
        "caption_en": "Golden crispy fries with creamy cheese sauce! 🍟🧀",
        "product": {
            "id": 10,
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
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Issiq pitssa bilan muzdek Coca-Cola 1.5L! 🥤❄️",
        "caption_ru": "К горячей пицце — ледяная Coca-Cola 1.5л! 🥤❄️",
        "caption_en": "Refreshing ice-cold Coca-Cola 1.5L with hot pizza! 🥤❄️",
        "product": {
            "id": 13,
            "name": "Coca-Cola 1.5L 🥤",
            "name_ru": "Кока-Кола 1.5л 🥤",
            "name_en": "Coca-Cola 1.5L 🥤",
            "price": 18000,
            "image_url": "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=800&q=85",
            "description": "Muzdek yangi ochilgan Coca-Cola 1.5L",
            "description_ru": "Охлаждённая Coca-Cola 1.5 литра",
            "description_en": "Refreshing ice-cold Coca-Cola 1.5L bottle"
        }
    },
    {
        "id": "st_6",
        "type": "video",
        "badge": "🥩 Go'shtli",
        "badge_ru": "🥩 Мясная",
        "badge_en": "🥩 Meat",
        "title": "🎬 Roma Maxsus Go'shtli",
        "title_ru": "🎬 Рома Мясная Фирменная",
        "title_en": "🎬 Roma Meat Special",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "3 xil go'sht, qo'ziqorin, zaytun va erigan motsarella — Roma Maxsus! 🍕🥩",
        "caption_ru": "3 вида мяса, грибы, маслины и расплавленная моцарелла — Рома Фирменная! 🍕🥩",
        "caption_en": "3 types of meat, mushrooms, olives and melted mozzarella — Roma Special! 🍕🥩",
        "product": {
            "id": 4,
            "name": "Roma Maxsus Go'shtli 🍕",
            "name_ru": "Рома Мясная Фирменная 🍕",
            "name_en": "Roma Meat Special 🍕",
            "price": 82000,
            "image_url": "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=800&q=85",
            "description": "Mol go'shti, dudlangan kolbasa, tovuq filesi, qo'ziqorin va motsarella",
            "description_ru": "Говядина, копчёная колбаса, куриное филе, грибы и моцарелла",
            "description_en": "Beef, smoked sausage, chicken fillet, mushrooms and mozzarella"
        }
    },
    {
        "id": "st_7",
        "type": "image",
        "badge": "🔥 BBQ",
        "badge_ru": "🔥 Барбекю",
        "badge_en": "🔥 BBQ",
        "title": "🍕 Tovuqli BBQ Pizza",
        "title_ru": "🍕 Куриная BBQ Пицца",
        "title_en": "🍕 BBQ Chicken Pizza",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1595854341625-f33ee10dbf94?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1595854341625-f33ee10dbf94?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Gril tovuq, tutunli BBQ sousi va qizil piyoz uyg'unligi! 🍕🔥",
        "caption_ru": "Курица гриль, дымный соус BBQ и красный лук — идеальный баланс! 🍕🔥",
        "caption_en": "Grilled chicken, smoky BBQ sauce and red onion perfection! 🍕🔥",
        "product": {
            "id": 5,
            "name": "Tovuqli BBQ Pizza 🍕",
            "name_ru": "Куриная BBQ Пицца 🍕",
            "name_en": "BBQ Chicken Pizza 🍕",
            "price": 72000,
            "image_url": "https://images.unsplash.com/photo-1595854341625-f33ee10dbf94?auto=format&fit=crop&w=800&q=85",
            "description": "Grilda pishgan tovuq bo'laklari, BBQ sousi, qizil piyoz va motsarella",
            "description_ru": "Курица гриль, соус BBQ, красный лук и моцарелла",
            "description_en": "Grilled chicken, BBQ sauce, red onion and mozzarella"
        }
    },
    {
        "id": "st_8",
        "type": "video",
        "badge": "🥗 Sezar",
        "badge_ru": "🥗 Цезарь",
        "badge_en": "🥗 Caesar",
        "title": "🎬 Sezar Pizza Reels",
        "title_ru": "🎬 Пицца Цезарь Reels",
        "title_en": "🎬 Caesar Pizza Reels",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1604382354936-07c5d9983bd3?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1604382354936-07c5d9983bd3?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Yangi aysberg salati, cherri pomidor va parmezan pishlog'i bilan Sezar Pizza! 🍕🥗",
        "caption_ru": "Свежий салат айсберг, томаты черри и пармезан — фирменная Пицца Цезарь! 🍕🥗",
        "caption_en": "Crisp iceberg lettuce, cherry tomatoes and parmesan — Caesar Pizza! 🍕🥗",
        "product": {
            "id": 6,
            "name": "Sezar Pizza 🍕",
            "name_ru": "Пицца Цезарь 🍕",
            "name_en": "Caesar Pizza 🍕",
            "price": 74000,
            "image_url": "https://images.unsplash.com/photo-1604382354936-07c5d9983bd3?auto=format&fit=crop&w=800&q=85",
            "description": "Tovuq filesi, aysberg salati, cherri pomidorlari, parmezan va Sezar sousi",
            "description_ru": "Куриное филе, салат айсберг, томаты черри, пармезан и соус Цезарь",
            "description_en": "Chicken fillet, iceberg lettuce, cherry tomatoes, parmesan and Caesar sauce"
        }
    },
    {
        "id": "st_9",
        "type": "image",
        "badge": "🍗 Naggets",
        "badge_ru": "🍗 Наггетсы",
        "badge_en": "🍗 Nuggets",
        "title": "🍗 Tovuq Naggetslari (9 dona)",
        "title_ru": "🍗 Куриные Наггетсы (9 шт)",
        "title_en": "🍗 Chicken Nuggets (9 pcs)",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=900&q=85",
        "duration": 5,
        "caption": "Tillarang qarsildoq qobiqda yumshoq tovuq filesi naggetslari! 🍗💛",
        "caption_ru": "Нежное куриное филе в золотистой хрустящей панировке! 🍗💛",
        "caption_en": "Tender chicken fillet in golden crispy breading! 🍗💛",
        "product": {
            "id": 11,
            "name": "Tovuq Naggetslari (9 dona) 🍗",
            "name_ru": "Куриные Наггетсы (9 шт) 🍗",
            "name_en": "Chicken Nuggets (9 pcs) 🍗",
            "price": 28000,
            "image_url": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=800&q=85",
            "description": "9 dona qarsildoq tovuq naggetslari va sous",
            "description_ru": "9 хрустящих куриных наггетсов с соусом",
            "description_en": "9 pcs of crispy chicken nuggets with dipping sauce"
        }
    },
    {
        "id": "st_10",
        "type": "video",
        "badge": "🎉 Bazm",
        "badge_ru": "🎉 Вечеринка",
        "badge_en": "🎉 Party",
        "title": "🎬 Roma Katta Bazm Kombo",
        "title_ru": "🎬 Рома Большое Комбо",
        "title_en": "🎬 Roma Party Combo",
        "author": "romapizza_bukhara",
        "avatar": "/webapp/logo.jpg",
        "thumbnail": "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?auto=format&fit=crop&w=600&q=80",
        "media_url": "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?auto=format&fit=crop&w=900&q=85",
        "duration": 6,
        "caption": "Do'stlar davrasi uchun 3 ta katta pitssa va 2 ta Cola 1.5L! 🍕🎉",
        "caption_ru": "Для большой компании: 3 большие пиццы и 2 Колы 1.5л! 🍕🎉",
        "caption_en": "For a big gathering: 3 large pizzas and 2 Cola 1.5L! 🍕🎉",
        "product": {
            "id": 8,
            "name": "Roma Katta Bazm Kombo (3 ta Pizza) 🎉",
            "name_ru": "Рома Большое Комбо (3 Пиццы) 🎉",
            "name_en": "Roma Party Combo (3 Pizzas) 🎉",
            "price": 195000,
            "image_url": "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?auto=format&fit=crop&w=800&q=85",
            "description": "3 ta katta 35 sm pitssa va 2 ta Coca-Cola 1.5L to'plami",
            "description_ru": "3 большие пиццы 35 см и 2 Coca-Cola 1.5л",
            "description_en": "3 large 35cm pizzas and 2 Coca-Cola 1.5L"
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
        "photo": "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=600&q=80",
        "ordered": "Pepperoni Pizza 🍕",
        "date": "Bugun, 14:20",
        "date_ru": "Сегодня, 14:20",
        "date_en": "Today, 14:20",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Buxoroda eng zo'r pitssa! Xamiri yupqa va qarsildoq, motsarella pishlog'i mo'l. Oila bilan maza qilib yedik, rahmat Roma Pizza!",
        "comment_ru": "Лучшая пицца в Бухаре! Тонкое хрустящее тесто и много моцареллы. Поели с семьей с большим удовольствием, спасибо Roma Pizza!",
        "comment_en": "Best pizza in Bukhara! Thin crispy crust and plenty of mozzarella. We really enjoyed it with family, thank you Roma Pizza!"
    },
    {
        "id": "rev_2",
        "name": "Shahnoza Karimova",
        "initials": "ShK",
        "location": "G'ijduvon ko'chasi",
        "location_ru": "ул. Гиждуван",
        "location_en": "Gijduvan street",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1534308983496-4fabb1a015ee?auto=format&fit=crop&w=600&q=80",
        "ordered": "Roma Juftlik Kombo 🍕🥤",
        "date": "Kecha, 19:45",
        "date_ru": "Вчера, 19:45",
        "date_en": "Yesterday, 19:45",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Bolalarim bilan doim @romapizza_bukhara dan buyurtma beramiz. Margarita va Pepperoni issiqqina keladi, hamma narsa pokiza!",
        "comment_ru": "Всегда заказываем с детьми в @romapizza_bukhara. Маргарита и Пепперони приезжают горячими, всё свежее и чистое!",
        "comment_en": "We always order from @romapizza_bukhara with the kids. Margherita and Pepperoni arrive piping hot, everything is fresh!"
    },
    {
        "id": "rev_3",
        "name": "Alisher To'xtayev",
        "initials": "AT",
        "location": "Buxoro sh., Somoniylar",
        "location_ru": "г. Бухара, Сомони",
        "location_en": "Bukhara, Somoni",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
        "ordered": "4 Pishloq (Quattro Formaggi) 🧀",
        "date": "2 kun oldin",
        "date_ru": "2 дня назад",
        "date_en": "2 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Yetkazib berish 25 daqiqada yetib keldi, kuryer ham xushmuomala. 4 Pishloq pitssasi haqiqiy italyan retseptida pishirilgan!",
        "comment_ru": "Доставка заняла всего 25 минут, курьер очень вежливый. Пицца 4 Сыра приготовлена по настоящему итальянскому рецепту!",
        "comment_en": "Delivery arrived in just 25 minutes, courier was very polite. Four Cheese pizza tastes genuinely Italian!"
    },
    {
        "id": "rev_4",
        "name": "Madina Saidova",
        "initials": "MS",
        "location": "Universitet massivi",
        "location_ru": "Массив Университет",
        "location_en": "University area",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=600&q=80",
        "ordered": "Roma Maxsus Go'shtli 🥩",
        "date": "3 kun oldin",
        "date_ru": "3 дня назад",
        "date_en": "3 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Go'shtli pitssaning masalliqlari juda ko'p va mazali! Narxi ham sifatiga 100% yarashadi, 5 yulduz!",
        "comment_ru": "В Мясной пицце очень много начинки и невероятный вкус! Цена полностью соответствует качеству, 5 звезд!",
        "comment_en": "The Meat Special pizza has generous toppings and amazing flavor! 100% worth the price, 5 stars!"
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
        "ordered": "Karsildoq Fri va Naggets 🍗",
        "date": "4 kun oldin",
        "date_ru": "4 дня назад",
        "date_en": "4 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Tovuq naggetslari va fri juda karsildoq pishgan. Sarimsoqli sousi bilan judayam mos tushdi. Doimiy mijozingizman!",
        "comment_ru": "Куриные наггетсы и фри невероятно хрустящие. Отлично сочетаются с чесночным соусом. Ваш постоянный клиент!",
        "comment_en": "Chicken nuggets and fries are super crispy. Perfect pairing with the garlic sauce. A loyal customer!"
    },
    {
        "id": "rev_6",
        "name": "Feruza Rustamova",
        "initials": "FR",
        "location": "Buxoro sh., Sharq-1",
        "location_ru": "г. Бухара, Шарк-1",
        "location_en": "Bukhara, Sharq-1",
        "rating": 5,
        "photo": "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?auto=format&fit=crop&w=600&q=80",
        "ordered": "Roma Katta Bazm Kombo 🎉",
        "date": "5 kun oldin",
        "date_ru": "5 дней назад",
        "date_en": "5 days ago",
        "badge": "Tasdiqlangan xarid ✔️",
        "badge_ru": "Проверенная покупка ✔️",
        "badge_en": "Verified purchase ✔️",
        "comment": "Dugonalarim bilan 3 ta katta pitssa kombosini oldik, issiq va tezkor yetkazib berishdi. Hammaga tavsiya qilaman!",
        "comment_ru": "Взяли с подругами большое комбо из 3 пицц, доставили горячим и очень быстро. Всем рекомендую!",
        "comment_en": "Ordered the 3-pizza party combo with friends, delivered hot and fast. Recommended to everyone!"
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
                "banners": _CACHE["banners"],
                "stories": _CACHE["stories"],
                "reviews": _CACHE["reviews"],
                "last_sync": int(time.time())
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.error(f"stories_data.json saqlashda xato: {e}")


def _init_stories_data():
    """Server ishga tushganda JSON fayldan yoki standart ro'yxatdan yuklash."""
    if os.path.exists(STORIES_DATA_PATH):
        try:
            with open(STORIES_DATA_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    # Agar eski Darxan ma'lumotlari qolib ketgan bo'lsa, Roma Pizza bilan yangilaymiz
                    raw_text = json.dumps(data, ensure_ascii=False).lower()
                    if "darxan" in raw_text or "дархан" in raw_text:
                        _CACHE["banners"] = list(FALLBACK_BANNERS)
                        _CACHE["stories"] = list(FALLBACK_STORIES)
                        _CACHE["reviews"] = list(CUSTOMER_REVIEWS)
                        _CACHE["last_sync"] = int(time.time())
                        _save_to_file()
                        return
                    if data.get("banners"):
                        _CACHE["banners"] = data["banners"]
                    if data.get("stories"):
                        _CACHE["stories"] = data["stories"]
                    if data.get("reviews"):
                        _CACHE["reviews"] = data["reviews"]
                    _CACHE["last_sync"] = data.get("last_sync", int(time.time()))
                    return
        except Exception as e:
            log.warning(f"stories_data.json o'qishda xato (fallback ishlatiladi): {e}")

    _CACHE["banners"] = list(FALLBACK_BANNERS)
    _CACHE["stories"] = list(FALLBACK_STORIES)
    _CACHE["reviews"] = list(CUSTOMER_REVIEWS)
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()


def get_all_stories() -> List[Dict[str, Any]]:
    return list(_CACHE.get("stories") or FALLBACK_STORIES)


def get_story_by_id(story_id: str) -> Dict[str, Any]:
    for s in get_all_stories():
        if str(s.get("id")) == str(story_id):
            return s
    return None


def add_story(story_data: Dict[str, Any]) -> Dict[str, Any]:
    stories = list(_CACHE.get("stories") or FALLBACK_STORIES)
    if not story_data.get("id"):
        story_data["id"] = f"st_{int(time.time())}"
    story_data.setdefault("author", INSTAGRAM_USERNAME)
    story_data.setdefault("avatar", "/webapp/logo.jpg")
    stories.insert(0, story_data)
    _CACHE["stories"] = stories
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()
    return story_data


def update_story(story_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    stories = list(_CACHE.get("stories") or FALLBACK_STORIES)
    updated = None
    for s in stories:
        if str(s.get("id")) == str(story_id):
            s.update(updates)
            updated = s
            break
    if updated:
        _CACHE["stories"] = stories
        _CACHE["last_sync"] = int(time.time())
        _save_to_file()
    return updated


def delete_story(story_id: str) -> bool:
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
    return list(_CACHE.get("banners") or FALLBACK_BANNERS)


def get_banner_by_id(banner_id: int) -> Dict[str, Any]:
    for b in get_all_banners():
        if str(b.get("id")) == str(banner_id):
            return b
    return None


def add_banner(banner_data: Dict[str, Any]) -> Dict[str, Any]:
    banners = list(_CACHE.get("banners") or FALLBACK_BANNERS)
    if not banner_data.get("id"):
        banner_data["id"] = int(time.time())
    banners.insert(0, banner_data)
    _CACHE["banners"] = banners
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()
    return banner_data


def delete_banner(banner_id: int) -> bool:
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
    _CACHE["banners"] = list(FALLBACK_BANNERS)
    _CACHE["stories"] = list(FALLBACK_STORIES)
    _CACHE["reviews"] = list(CUSTOMER_REVIEWS)
    _CACHE["last_sync"] = int(time.time())
    _save_to_file()


_init_stories_data()


async def _fetch_instagram_data_scraper() -> Dict[str, Any]:
    try:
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
                                    "title": (item.get("caption") or "Roma Pizza")[:35],
                                    "author": INSTAGRAM_USERNAME,
                                    "avatar": "/webapp/logo.jpg",
                                    "thumbnail": thumb,
                                    "media_url": m_url,
                                    "duration": 7 if is_video else 5,
                                    "caption": (item.get("caption") or "Roma Pizza mazali lahzalari")[:150]
                                })
                            if parsed_stories:
                                return {"stories": parsed_stories, "banners": FALLBACK_BANNERS}
    except Exception as e:
        log.warning(f"⚠️ Instagram sinxronizatsiyasi ogohlantirish (fallback ishlatiladi): {e}")

    return {
        "banners": FALLBACK_BANNERS,
        "stories": FALLBACK_STORIES
    }


async def sync_instagram_loop():
    await asyncio.sleep(5)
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
    return {
        "success": True,
        "account": f"@{INSTAGRAM_USERNAME}",
        "banners": _CACHE.get("banners") or FALLBACK_BANNERS,
        "stories": _CACHE.get("stories") or FALLBACK_STORIES,
        "reviews": _CACHE.get("reviews") or CUSTOMER_REVIEWS,
        "last_sync": _CACHE.get("last_sync") or int(time.time())
    }
