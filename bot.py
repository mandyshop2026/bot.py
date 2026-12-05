import telebot
from telebot import types
import psycopg2
import os
from flask import Flask
from threading import Thread

# ================== НАСТРОЙКИ ==================
TOKEN = "9088363461:AAE_Z82VTGeWAmMAGJEQQH0z3MbT0B97zfY"
ADMIN_IDS = [123456789]  #8855123578 (цифры без кавычек)
ADMIN_CONTACT = "@moderatorshopa"
DATABASE_URL = "postgresql://postgres:"postgresql://postgres:maxon2709_2012@db.iauvsqospmlwsbqmuqxr.supabase.co:5432/postgres" # Ссылка из Supabase
# ===============================================

bot = telebot.TeleBot(TOKEN)

# --- Веб-сервер для Render ---
app = Flask('')
@app.route('/')
def home(): return "Бот работает 24/7!"
def run(): app.run(host='0.0.0.0', port=8080)
def keep_alive():
    t = Thread(target=run)
    t.start()

# --- База данных (PostgreSQL) ---
conn = psycopg2.connect(DATABASE_URL, sslmode='require')
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS accounts (
    id SERIAL PRIMARY KEY,
    country TEXT NOT NULL,
    price INTEGER NOT NULL,
    info TEXT,
    status TEXT DEFAULT 'available'
)
""")
conn.commit()

admin_state = {}

def is_admin(uid): return uid in ADMIN_IDS

# --- ГЛАВНОЕ МЕНЮ (Снизу) ---
def get_main_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn_stock = types.KeyboardButton("📦 Наличие")
    btn_price = types.KeyboardButton("💰 Прайс")
    btn_buy = types.KeyboardButton("🛒 Купить аккаунт")
    markup.row(btn_stock, btn_price)
    markup.row(btn_buy)
    return markup

def admin_menu():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("➕ Добавить аккаунт", callback_data="admin_add"),
        types.InlineKeyboardButton("📋 Список (последние 50)", callback_data="admin_list"),
        types.InlineKeyboardButton("🗑 Удалить по ID", callback_data="admin_del"),
    )
    return kb

@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(message.chat.id, "Добро пожаловать в наш магазин! 👋\nВыбери действие на панели ниже 👇", reply_markup=get_main_keyboard())
    if is_admin(message.from_user.id):
        bot.send_message(message.chat.id, "Ты админ. Панель управления: /admin")

@bot.message_handler(commands=["admin"])
def admin_cmd(message):
    if not is_admin(message.from_user.id): return
    bot.send_message(message.chat.id, "🛠 Админ-панель:", reply_markup=admin_menu())

# ================== ОБРАБОТКА НИЖНИХ КНОПОК ==================
@bot.message_handler(func=lambda message: message.text in ["📦 Наличие", "💰 Прайс", "🛒 Купить аккаунт"] and message.from_user.id not in admin_state)
def handle_reply_menu(message):
    if message.text == "📦 Наличие":
        cur.execute("SELECT country, COUNT(*) FROM accounts WHERE status='available' GROUP BY country")
        rows = cur.fetchall()
        text = "Сейчас в наличии ничего нет 😔" if not rows else "📦 В наличии:\n\n" + "\n".join(f"• {c}: {n} шт." for c, n in rows)
        bot.send_message(message.chat.id, text)

    elif message.text == "💰 Прайс":
        text = """💰 Прайс:

🇺🇸 США (+1) — 80 ₽ (стабмлок)
🇨🇴 Колумбия — 100 ₽
🇺🇸 США (+1) — 120 ₽
🇨🇱 Чили (+56) — 120 ₽
🇨🇦 Канада (+1) — 130 ₽
🇮🇩 Индонезия (+62) — 140 ₽
🇧🇩 Бангладеш (+880) — 200 ₽
🇺🇿 Узбекистан (+998) — 200 ₽
🇮🇳 Индия (+91) — 200 ₽
🇪🇨 Эквадор (+593) — 250 ₽
🇧🇷 Бразилия (+55) — 250 ₽
🇦🇷 Аргентина (+54) — 250 ₽
🇵🇹 Португалия (+351) — 250 ₽
🇬🇧 Великобритания (+44) — 300 ₽
🇪🇪 Эстония (+372) — 300 ₽
🇹🇭 Таиланд (+66) — 300 ₽
🇲🇽 Мексика (+52) — 300 ₽
🇮🇷 Иран (+98) — 300 ₽
🇫🇷 Франция (+33) — 400 ₽
🇯🇵 Япония (+81) — 400 ₽
🇹🇷 Турция (+90) — 400 ₽
🇦🇹 Австрия (+43) — 400 ₽
🇩🇪 Германия (+49) — 400 ₽
🇳🇱 Нидерланды (+31) — 400 ₽
🇰🇿 Казахстан (+77) — 385 ₽
🇪🇸 Испания (+34) — 385 ₽
🇩🇿 Алжир (+213) — 385 ₽
🇵🇱 Польша (+48) — 425 ₽
🇲🇷 Мавритания (+222) — 400 ₽
🇨🇿 Чехия (+420) — 500 ₽"""
        bot.send_message(message.chat.id, text)

    elif message.text == "🛒 Купить аккаунт":
        cur.execute("SELECT id, country, price FROM accounts WHERE status='available'")
        rows = cur.fetchall()
        if not rows:
            bot.send_message(message.chat.id, "Нет доступных аккаунтов.")
        else:
            kb = types.InlineKeyboardMarkup(row_width=1)
            for acc_id, country, price in rows[:30]:
                kb.add(types.InlineKeyboardButton(f"{country} — {price} ₽ (#{acc_id})", callback_data=f"buy_{acc_id}"))
            bot.send_message(message.chat.id, "Выбери аккаунт из списка:", reply_markup=kb)

# ================== ИНЛАЙН КНОПКИ ==================
@bot.callback_query_handler(func=lambda c: True)
def callback(call):
    data = call.data
    uid = call.from_user.id

    if data.startswith("buy_"):
        acc_id = int(data.split("_")[1])
        cur.execute("SELECT country, price FROM accounts WHERE id=%s AND status='available'", (acc_id,))
        row = cur.fetchone()
        if not row:
            bot.send_message(call.message.chat.id, "Этот аккаунт уже недоступен.")
        else:
            country, price = row
            bot.send_message(call.message.chat.id, f"Аккаунт #{acc_id}\nСтрана: {country}\nЦена: {price} ₽\n\nДля оплаты напиши: {ADMIN_CONTACT}")
        bot.answer_callback_query(call.id)

    elif data == "admin_add":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        admin_state[uid] = {"step": "country", "data": {}}
        bot.send_message(call.message.chat.id, "Шаг 1/3. Введи страну аккаунта:")
        bot.answer_callback_query(call.id)

    elif data == "admin_list":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        cur.execute("SELECT id, country, price, status FROM accounts ORDER BY id DESC LIMIT 50")
        rows = cur.fetchall()
        text = "Список пуст." if not rows else "📋 Аккаунты:\n\n" + "\n".join(f"#{i} | {c} | {p}₽ | {s}" for i, c, p, s in rows)
        bot.send_message(call.message.chat.id, text)
        bot.answer_callback_query(call.id)

    elif data == "admin_del":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        admin_state[uid] = {"step": "delete", "data": {}}
        bot.send_message(call.message.chat.id, "Введи ID аккаунта для удаления:")
        bot.answer_callback_query(call.id)

# ================== АДМИН ВВОД ==================
@bot.message_handler(func=lambda m: m.from_user.id in admin_state, content_types=["text"])
def admin_step(message):
    uid = message.from_user.id
    state = admin_state[uid]
    step = state["step"]

    if message.text.startswith("/"):
        del admin_state[uid]
        return bot.send_message(uid, "Отменено.")

    if step == "country":
        state["data"]["country"] = message.text.strip()
        state["step"] = "price"
        bot.send_message(uid, "Шаг 2/3. Введи цену (цифры):")
    elif step == "price":
        try:
            state["data"]["price"] = int(message.text.strip())
            state["step"] = "info"
            bot.send_message(uid, "Шаг 3/3. Введи данные аккаунта:")
        except ValueError:
            bot.send_message(uid, "❌ Цена должна быть числом!")
    elif step == "info":
        state["data"]["info"] = message.text.strip()
        d = state["data"]
        cur.execute("INSERT INTO accounts (country, price, info) VALUES (%s, %s, %s)", (d["country"], d["price"], d["info"]))
        conn.commit()
        del admin_state[uid]
        bot.send_message(uid, f"✅ Добавлено: {d['country']} — {d['price']} ₽")
    elif step == "delete":
        try:
            acc_id = int(message.text.strip())
            cur.execute("DELETE FROM accounts WHERE id=%s", (acc_id,))
            conn.commit()
            del admin_state[uid]
            bot.send_message(uid, f"Удалено #{acc_id}")
        except ValueError:
            bot.send_message(uid, "❌ ID должен быть числом.")

@bot.message_handler(commands=["sold"])
def sold_cmd(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) < 2: return
    try: acc_id = int(parts[1])
    except ValueError: return
    cur.execute("UPDATE accounts SET status='sold' WHERE id=%s", (acc_id,))
    conn.commit()
    bot.send_message(message.chat.id, f"Аккаунт #{acc_id} продан.")

@bot.message_handler(commands=["unsold"])
def unsold_cmd(message):
    if not is_admin(message.from_user.id): return
    parts = message.text.split()
    if len(parts) < 2: return
    try: acc_id = int(parts[1])
    except ValueError: return
    cur.execute("UPDATE accounts SET status='available' WHERE id=%s", (acc_id,))
    conn.commit()
    bot.send_message(message.chat.id, f"Аккаунт #{acc_id} возвращен в продажу!")

if __name__ == "__main__":
    keep_alive()
    print("Бот запущен...")
    bot.infinity_polling()
