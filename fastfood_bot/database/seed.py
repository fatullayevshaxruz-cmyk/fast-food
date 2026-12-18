from .connection import get_db_pool

async def seed_data():
    """Roma Pizza (Buxoro) restoran menyusini bazaga kiritish."""
    pool = await get_db_pool()

    # ── Avval eski menyu ma'lumotlarni tozalash ──────────────────────
    async with pool.acquire() as conn:
        for tbl in ("cart_items", "order_items", "favorites"):
            try:
                await conn.execute(f"DELETE FROM {tbl}")
            except Exception:
                pass
        await conn.execute("DELETE FROM products")
        await conn.execute("DELETE FROM categories")

    # ── Roma Pizza kategoriyalari ────────────────────────────────────
    categories = [
        (1, "Pitssalar",        "🍕", "Пиццы",        "Pizzas"),
        (2, "Kombo to'plamlar", "🎁", "Комбо наборы", "Combo Sets"),
        (3, "Gazaklar",         "🍟", "Закуски",      "Snacks"),
        (4, "Ichimliklar",      "🥤", "Напитки",      "Drinks"),
        (5, "Souslar",          "🥫", "Соусы",        "Sauces"),
    ]

    async with pool.acquire() as conn:
        for cat_id, name, emoji, name_ru, name_en in categories:
            try:
                await conn.execute(
                    "INSERT INTO categories (id, name, emoji, name_ru, name_en) VALUES ($1, $2, $3, $4, $5)",
                    cat_id, name, emoji, name_ru, name_en
                )
            except Exception:
                try:
                    await conn.execute(
                        "INSERT INTO categories (id, name, emoji) VALUES ($1, $2, $3)",
                        cat_id, name, emoji
                    )
                except Exception:
                    pass
            try:
                await conn.execute(
                    "UPDATE categories SET name_ru = $1, name_en = $2 WHERE id = $3",
                    name_ru, name_en, cat_id
                )
            except Exception:
                pass

    # ── Roma Pizza mahsulotlari ──────────────────────────────────────
    products = [
        # ── Pitssalar (cat 1) ────────────────────────────────────────
        (1, 1, "Pepperoni Pizza",
         "Klassik pepperoni kolbasasi, cho'ziluvchan motsarella pishlog'i, maxsus tomat sousi.",
         "Пепперони Пицца", "Классическая пепперони, тянущаяся моцарелла, фирменный томатный соус.",
         "Pepperoni Pizza", "Classic pepperoni, stretchy mozzarella cheese, signature tomato sauce.",
         69000, "https://images.unsplash.com/photo-1628840042765-356cda07504e?auto=format&fit=crop&w=800&q=85"),

        (2, 1, "Margarita Pizza",
         "Yangi pomidor bo'laklari, motsarella pishlog'i, xushbo'y rayhon va italyan tomat sousi.",
         "Пицца Маргарита", "Свежие томаты, сыр моцарелла, ароматный базилик и итальянский томатный соус.",
         "Margherita Pizza", "Fresh tomatoes, mozzarella cheese, aromatic basil and Italian tomato sauce.",
         59000, "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=800&q=85"),

        (3, 1, "4 Pishloq (Quattro Formaggi)",
         "Motsarella, cheddar, parmezan va dor-blyu pishloqlarining mukammal uyg'unligi.",
         "4 Сыра (Кватро Формаджи)", "Идеальное сочетание моцареллы, чеддера, пармезана и дор-блю.",
         "Four Cheese Pizza", "Perfect blend of mozzarella, cheddar, parmesan and blue cheese.",
         75000, "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=800&q=85"),

        (4, 1, "Roma Maxsus Go'shtli",
         "Mol go'shti, dudlangan kolbasa, tovuq filesi, qo'ziqorin, zaytun va motsarella.",
         "Рома Мясная Фирменная", "Говядина, копчёная колбаса, куриное филе, грибы, маслины и моцарелла.",
         "Roma Meat Special", "Beef, smoked sausage, chicken fillet, mushrooms, olives and mozzarella.",
         82000, "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=800&q=85"),

        (5, 1, "Tovuqli BBQ Pizza",
         "Grilda pishgan tovuq bo'laklari, BBQ sousi, qizil piyoz, bolgar qalampiri va motsarella.",
         "Куриная BBQ Пицца", "Курица гриль, соус BBQ, красный лук, болгарский перец и моцарелла.",
         "BBQ Chicken Pizza", "Grilled chicken, BBQ sauce, red onion, bell pepper and mozzarella.",
         72000, "https://images.unsplash.com/photo-1595854341625-f33ee10dbf94?auto=format&fit=crop&w=800&q=85"),

        (6, 1, "Sezar Pizza",
         "Tovuq filesi, aysberg salati, cherri pomidorlari, parmezan va Sezar sousi.",
         "Пицца Цезарь", "Куриное филе, салат айсберг, томаты черри, пармезан и соус Цезарь.",
         "Caesar Pizza", "Chicken fillet, iceberg lettuce, cherry tomatoes, parmesan and Caesar sauce.",
         74000, "https://images.unsplash.com/photo-1604382354936-07c5d9983bd3?auto=format&fit=crop&w=800&q=85"),

        # ── Kombo to'plamlar (cat 2) ─────────────────────────────────
        (7, 2, "Roma Juftlik Kombo (2 ta Pizza)",
         "Pepperoni 30 sm + Margarita 30 sm + Coca-Cola 1.5L — oila va do'stlar uchun!",
         "Рома Комбо на двоих (2 Пиццы)", "Пепперони 30 см + Маргарита 30 см + Кока-Кола 1.5л!",
         "Roma Duo Combo (2 Pizzas)", "Pepperoni 30cm + Margherita 30cm + Coca-Cola 1.5L!",
         119000, "https://images.unsplash.com/photo-1534308983496-4fabb1a015ee?auto=format&fit=crop&w=800&q=85"),

        (8, 2, "Roma Katta Bazm Kombo (3 ta Pizza)",
         "3 ta katta 35 sm pitssa (Pepperoni, Go'shtli, 4 Pishloq) + 2 ta Cola 1.5L.",
         "Рома Большое Комбо (3 Пиццы)", "3 большие пиццы 35 см + 2 Кока-Колы 1.5л для компании.",
         "Roma Party Combo (3 Pizzas)", "3 large 35cm pizzas + 2 Coca-Cola 1.5L for friends.",
         195000, "https://images.unsplash.com/photo-1571407970349-bc81e7e96d47?auto=format&fit=crop&w=800&q=85"),

        (9, 2, "Roma Mini Kombo",
         "25 sm pitssa (tanlovga ko'ra) + Kartoshka Fri + Coca-Cola 0.5L.",
         "Рома Мини Комбо", "Пицца 25 см (на выбор) + Картофель Фри + Кока-Кола 0.5л.",
         "Roma Mini Combo", "25cm pizza of choice + French Fries + Coca-Cola 0.5L.",
         75000, "https://images.unsplash.com/photo-1590947132387-155cc02f3212?auto=format&fit=crop&w=800&q=85"),

        # ── Gazaklar (cat 3) ─────────────────────────────────────────
        (10, 3, "Karsildoq Kartoshka Fri",
         "Oltinrang karsildoq kartoshka fri, dengiz tuzi va ketchup bilan.",
         "Хрустящий Картофель Фри", "Золотистый хрустящий картофель фри с кетчупом.",
         "Crispy French Fries", "Golden crispy french fries served with ketchup.",
         18000, "https://images.unsplash.com/photo-1630384060421-cb20d0e0649d?auto=format&fit=crop&w=800&q=85"),

        (11, 3, "Tovuq Naggetslari (9 dona)",
         "Yumshoq tovuq filesidan tayyorlangan qarsildoq naggetslar.",
         "Куриные Наггетсы (9 шт)", "Нежные хрустящие наггетсы из куриного филе.",
         "Chicken Nuggets (9 pcs)", "Tender crispy chicken fillet nuggets.",
         28000, "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=800&q=85"),

        (12, 3, "Sarimsoqli Pishloqli Nonchalar",
         "Pechda pishirilgan issiq pishloqli nonchalar, sarimsoq sousi bilan.",
         "Чесночные сырные булочки", "Тёплые сырные булочки из печи с чесночным соусом.",
         "Garlic Cheese Bread", "Oven-baked warm cheese bread with garlic dip.",
         22000, "https://images.unsplash.com/photo-1619535860434-ba1d8fa12536?auto=format&fit=crop&w=800&q=85"),

        # ── Ichimliklar (cat 4) ──────────────────────────────────────
        (13, 4, "Coca-Cola 1.5L",
         "Muzdek Coca-Cola 1.5 litr.",
         "Кока-Кола 1.5л", "Охлаждённая Coca-Cola 1.5 литра.",
         "Coca-Cola 1.5L", "Ice-cold Coca-Cola 1.5L.",
         18000, "https://images.unsplash.com/photo-1622483767028-3f66f32aef97?auto=format&fit=crop&w=800&q=85"),

        (14, 4, "Coca-Cola 0.5L",
         "Muzdek Coca-Cola 0.5 litr.",
         "Кока-Кола 0.5л", "Охлаждённая Coca-Cola 0.5 литра.",
         "Coca-Cola 0.5L", "Ice-cold Coca-Cola 0.5L.",
         10000, "https://images.unsplash.com/photo-1554866585-cd94860890b7?auto=format&fit=crop&w=800&q=85"),

        (15, 4, "Moxito Klassik 0.4L",
         "Yalpiz va laym bilan tetiklantiruvchi salqin ichimlik.",
         "Мохито Классический 0.4л", "Освежающий напиток с мятой и лаймом.",
         "Classic Mojito 0.4L", "Refreshing drink with fresh mint and lime.",
         16000, "https://images.unsplash.com/photo-1513558161293-cdaf765ed2fd?auto=format&fit=crop&w=800&q=85"),

        # ── Souslar (cat 5) ──────────────────────────────────────────
        (16, 5, "Sarimsoqli Maxsus Sous",
         "Pitssa chetlari va fri uchun qaymoqli sarimsoq sousi.",
         "Фирменный Чесночный Соус", "Сливочный чесночный соус для пиццы и фри.",
         "Signature Garlic Sauce", "Creamy garlic dipping sauce for pizza crusts and fries.",
         5000, "https://images.unsplash.com/photo-1472476443507-c7a5948772fc?auto=format&fit=crop&w=800&q=85"),

        (17, 5, "Pishloqli Sous (Cheddar)",
         "Issiq erigan cheddar pishloqli sous.",
         "Сырный Соус (Чеддер)", "Нежный сырный соус из чеддера.",
         "Cheddar Cheese Sauce", "Smooth cheddar cheese dipping sauce.",
         6000, "https://images.unsplash.com/photo-1574071318508-1cdbab80d002?auto=format&fit=crop&w=800&q=85"),
    ]

    async with pool.acquire() as conn:
        for prod in products:
            pid, cat_id, name, desc, name_ru, desc_ru, name_en, desc_en, price, img = prod
            try:
                await conn.execute(
                    """INSERT INTO products
                       (id, category_id, name, description, name_ru, description_ru,
                        name_en, description_en, price, image_url, is_active)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,TRUE)""",
                    pid, cat_id, name, desc, name_ru, desc_ru, name_en, desc_en, price, img
                )
            except Exception:
                try:
                    await conn.execute(
                        """INSERT INTO products (id, category_id, name, description, price, image_url, is_active)
                           VALUES ($1,$2,$3,$4,$5,$6,TRUE)""",
                        pid, cat_id, name, desc, price, img
                    )
                except Exception:
                    pass
            try:
                await conn.execute(
                    """UPDATE products
                       SET name_ru=$1, description_ru=$2, name_en=$3, description_en=$4
                       WHERE id=$5""",
                    name_ru, desc_ru, name_en, desc_en, pid
                )
            except Exception:
                pass

    # ── Roma Pizza Buxoro filiallari ─────────────────────────────────
    async with pool.acquire() as conn:
        try:
            await conn.execute("DELETE FROM branches")
        except Exception:
            pass
        branches = [
            (1, "Roma Pizza — Buxoro Markaz", "Buxoro sh., Abu Ali ibn Sino ko'chasi", 39.783420, 64.422526, "-1003885234768", "-1003943860489", 15.0),
            (2, "Roma Pizza — 5-Mikrorayon",   "Buxoro sh., 5-mikrorayon",               39.748796, 64.414346, "-1003631903801", "-1003943860489", 15.0),
        ]
        for b_id, b_name, b_addr, b_lat, b_lon, b_adm, b_del, b_km in branches:
            try:
                await conn.execute(
                    """INSERT INTO branches (id, name, address, latitude, longitude, admin_chat_id, delivery_channel_id, max_delivery_km, is_active)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,TRUE)""",
                    b_id, b_name, b_addr, b_lat, b_lon, b_adm, b_del, b_km
                )
            except Exception:
                pass
