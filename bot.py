import telebot
from telebot import types
import psycopg2
import os
import datetime
from flask import Flask
from threading import Thread

# ================== НАСТРОЙКИ ==================
TOKEN = "9194810470:AAHaGQnOZu5wRrNgZxH5HFaOfvLwdBM1YeU"
ADMIN_IDS = [8007044050, 8518719686] # Твой ID и ID менеджера
# 👇 ССЫЛКА НА SUPABASE (не забудь вставить свой пароль)
DATABASE_URL = "DATABASE_URL = "postgresql://postgres:maxon2709_2012@db.iauvsqospmlwsbqmuqxr.supabase.co:5432/postgres""
# ===============================================

bot = telebot.TeleBot(TOKEN)

# --- Веб-сервер для Render (чтобы не засыпал) ---
app = Flask('')
@app.route('/')
def home(): return "Бот работает 24/7!"
def run(): app.run(host='0.0.0.0', port=8080)
def keep_alive():
    t = Thread(target=run)
    t.start()

# --- База данных (Supabase) ---
conn = psycopg2.connect(DATABASE_URL, sslmode='require')
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS routes (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    image_id TEXT,
    target_flyers INTEGER DEFAULT 0,
    status TEXT DEFAULT 'available'
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS user_routes (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    user_name TEXT,
    user_username TEXT,
    route_id INTEGER REFERENCES routes(id),
    current_flyers INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active',
    taken_at TEXT
)
""")

# Защита базы (добавляем колонки, если их нет)
try: cur.execute("ALTER TABLE routes ADD COLUMN target_flyers INTEGER DEFAULT 0")
except psycopg2.OperationalError: conn.rollback()
try: cur.execute("ALTER TABLE user_routes ADD COLUMN user_name TEXT")
except psycopg2.OperationalError: conn.rollback()
try: cur.execute("ALTER TABLE user_routes ADD COLUMN user_username TEXT")
except psycopg2.OperationalError: conn.rollback()
try: cur.execute("ALTER TABLE user_routes ADD COLUMN current_flyers INTEGER DEFAULT 0")
except psycopg2.OperationalError: conn.rollback()
try: cur.execute("ALTER TABLE user_routes ADD COLUMN taken_at TEXT")
except psycopg2.OperationalError: conn.rollback()
conn.commit()

admin_state = {}
report_state = {}

def is_admin(uid): return uid in ADMIN_IDS

# --- МЕНЮ ---
def get_main_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(types.KeyboardButton("🗺 Доступные маршруты"))
    markup.row(types.KeyboardButton("🚚 Мой маршрут"), types.KeyboardButton("📜 История"))
    markup.row(types.KeyboardButton("📸 Отправить фотоотчет"))
    markup.row(types.KeyboardButton("📊 Статистика"), types.KeyboardButton("🏆 Топ промоутеров"))
    return markup

def admin_menu():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("👥 Кто на маршрутах (Активные)", callback_data="admin_active_routes"),
        types.InlineKeyboardButton("📜 История всех маршрутов", callback_data="admin_history"),
        types.InlineKeyboardButton("➕ Добавить маршрут", callback_data="admin_add_route"),
        types.InlineKeyboardButton("🗑 Удалить маршрут по ID", callback_data="admin_del_route")
    )
    return kb

# ================== КОМАНДЫ ==================

@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(message.chat.id, "Привет! Добро пожаловать в систему маршрутов. Выбери действие 👇", reply_markup=get_main_keyboard())
    if is_admin(message.from_user.id):
        bot.send_message(message.chat.id, "Ты админ. Панель: /admin")

@bot.message_handler(commands=["admin"])
def admin_cmd(message):
    if not is_admin(message.from_user.id): return
    bot.send_message(message.chat.id, "🛠 Админ-панель:", reply_markup=admin_menu())

# ================== НИЖНИЕ КНОПКИ ==================

@bot.message_handler(func=lambda message: message.text in ["🗺 Доступные маршруты", "🚚 Мой маршрут", "📜 История", "📸 Отправить фотоотчет", "📊 Статистика", "🏆 Топ промоутеров"] and message.from_user.id not in admin_state)
def handle_menu(message):
    uid = message.from_user.id

    if message.text == "🗺 Доступные маршруты":
        cur.execute("SELECT id, name FROM routes WHERE status='available'")
        rows = cur.fetchall()
        if not rows:
            bot.send_message(uid, "Сейчас нет доступных маршрутов 😔")
            return
        
        kb = types.InlineKeyboardMarkup(row_width=1)
        for r_id, r_name in rows:
            kb.add(types.InlineKeyboardButton(r_name, callback_data=f"view_route_{r_id}"))
        bot.send_message(uid, "Выбери маршрут из списка:", reply_markup=kb)

    elif message.text == "🚚 Мой маршрут":
        cur.execute("""
            SELECT r.id, r.name, r.description, r.image_id, ur.taken_at, r.target_flyers, ur.current_flyers
            FROM user_routes ur 
            JOIN routes r ON ur.route_id = r.id 
            WHERE ur.user_id = %s AND ur.status = 'active'
        """, (uid,))
        row = cur.fetchone()
        
        if not row:
            cur.execute("SELECT id FROM user_routes WHERE user_id=%s AND status='active'", (uid,))
            if cur.fetchone():
                cur.execute("UPDATE user_routes SET status='history' WHERE user_id=%s AND status='active'", (uid,))
                conn.commit()
                bot.send_message(uid, "⚠️ Обнаружен зависший маршрут. Я его сбросил. Возьми новый маршрут!")
                return
            else:
                bot.send_message(uid, "У тебя сейчас нет активного маршрута. Возьми его в разделе «Доступные маршруты».")
        else:
            r_id, name, desc, img, taken_at, target, current = row
            time_text = f"\n🕒 Взят в: {taken_at}" if taken_at else ""
            
            kb = types.InlineKeyboardMarkup(row_width=1)
            kb.add(types.InlineKeyboardButton("📸 Отправить фотоотчет", callback_data=f"report_route_{r_id}"))
            kb.add(types.InlineKeyboardButton("✅ Завершить маршрут", callback_data=f"complete_route_{r_id}"))
            kb.add(types.InlineKeyboardButton("❌ Отменить маршрут", callback_data=f"cancel_route_{r_id}"))
            
            text = (f"🚚 **Твой текущий маршрут:** {name}\n\n"
                    f"📝 {desc}{time_text}\n\n"
                    f"📊 **План по листовкам:** {current} / {target}")
            
            if img:
                bot.send_photo(uid, img, caption=text, parse_mode="Markdown", reply_markup=kb)
            else:
                bot.send_message(uid, text, parse_mode="Markdown", reply_markup=kb)

    elif message.text == "📸 Отправить фотоотчет":
        cur.execute("SELECT route_id FROM user_routes WHERE user_id=%s AND status='active'", (uid,))
        row = cur.fetchone()
        if row:
            r_id = row[0]
            report_state[uid] = r_id
            bot.send_message(uid, "📸 Отправь фото. **В подписи к фото напиши число**, сколько листовок ты раздал (только цифру).")
        else:
            bot.send_message(uid, "У тебя нет активного маршрута. Сначала возьми его в разделе «Доступные маршруты».")

    elif message.text == "📜 История":
        cur.execute("""
            SELECT r.name, ur.taken_at 
            FROM user_routes ur 
            JOIN routes r ON ur.route_id = r.id 
            WHERE ur.user_id = %s AND ur.status = 'history'
            ORDER BY ur.id DESC
        """, (uid,))
        rows = cur.fetchall()
        
        if not rows:
            bot.send_message(uid, "История пуста.")
        else:
            history_text = "📜 **Твоя история маршрутов:**\n\n"
            for r_name, t_at in rows:
                time_str = f" ({t_at})" if t_at else ""
                history_text += f"✅ {r_name}{time_str}\n"
            bot.send_message(uid, history_text, parse_mode="Markdown")

    elif message.text == "📊 Статистика":
        cur.execute("""
            SELECT COUNT(id), SUM(current_flyers) 
            FROM user_routes 
            WHERE user_id = %s AND status = 'history'
        """, (uid,))
        row = cur.fetchone()
        
        completed_routes = row[0] if row[0] else 0
        total_flyers = row[1] if row[1] else 0
        
        text = (f"📊 **Твоя статистика:**\n\n"
                f"✅ Выполнено маршрутов: **{completed_routes}**\n"
                f"📄 Всего роздано листовок: **{total_flyers}**\n\n"
                f"Так держать! 💪")
        bot.send_message(uid, text, parse_mode="Markdown")

    elif message.text == "🏆 Топ промоутеров":
        cur.execute("""
            SELECT user_name, SUM(current_flyers) as total_flyers
            FROM user_routes 
            WHERE status = 'history'
            GROUP BY user_id, user_name
            ORDER BY total_flyers DESC
            LIMIT 10
        """)
        rows = cur.fetchall()
        
        if not rows:
            bot.send_message(uid, "Пока нет завершенных маршрутов, таблица лидеров пуста. Стань первым! 🚀")
        else:
            leaderboard = "🏆 **Таблица лидеров (Топ-10):**\n\n"
            for i, (name, flyers) in enumerate(rows):
                if i == 0: medal = "🥇"
                elif i == 1: medal = "🥈"
                elif i == 2: medal = "🥉"
                else: medal = f"{i+1}."
                leaderboard += f"{medal} **{name}** — {flyers} листовок\n"
            
            leaderboard += "\n🔥 Продолжайте в том же духе!"
            bot.send_message(uid, leaderboard, parse_mode="Markdown")

# ================== ИНЛАЙН КНОПКИ ==================

@bot.callback_query_handler(func=lambda c: True)
def callback(call):
    data = call.data
    uid = call.from_user.id

    if data.startswith("view_route_"):
        r_id = int(data.split("_")[2])
        cur.execute("SELECT name, description, image_id, target_flyers FROM routes WHERE id=%s AND status='available'", (r_id,))
        row = cur.fetchone()
        
        if not row:
            bot.answer_callback_query(call.id, "Этот маршрут уже кто-то забрал.")
            return
            
        name, desc, img, target = row
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton("🤝 Взять маршрут", callback_data=f"take_route_{r_id}"))
        
        text = f"🗺 **Маршрут:** {name}\n\n📝 {desc}\n\n🎯 План: раздать {target} листовок."
        if img:
            bot.send_photo(uid, img, caption=text, parse_mode="Markdown", reply_markup=kb)
        else:
            bot.send_message(uid, text, parse_mode="Markdown", reply_markup=kb)
        bot.answer_callback_query(call.id)

    elif data.startswith("take_route_"):
        r_id = int(data.split("_")[2])
        cur.execute("SELECT id FROM user_routes WHERE user_id=%s AND status='active'", (uid,))
        if cur.fetchone():
            bot.answer_callback_query(call.id, "У тебя уже есть активный маршрут! Сначала заверши или отмени его.", show_alert=True)
            return

        user_name = call.from_user.first_name
        user_username = call.from_user.username
        now_time = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
        
        cur.execute("UPDATE routes SET status='in_progress' WHERE id=%s", (r_id,))
        cur.execute("INSERT INTO user_routes (user_id, user_name, user_username, route_id, taken_at) VALUES (%s, %s, %s, %s, %s)", (uid, user_name, user_username, r_id, now_time))
        conn.commit()
        
        bot.send_message(uid, "✅ Ты взял маршрут! Не забудь отправлять фотоотчеты.")
        
        admin_text = f"🔔 <a href='tg://user?id={uid}'>{user_name}</a>"
        if user_username: admin_text += f" (@{user_username})"
        admin_text += f" взял маршрут #{r_id}.\n🕒 Время: {now_time}"
        
        for admin_id in ADMIN_IDS:
            try: bot.send_message(admin_id, admin_text, parse_mode="HTML")
            except: pass

    elif data.startswith("report_route_"):
        r_id = int(data.split("_")[2])
        report_state[uid] = r_id
        bot.send_message(uid, "📸 Отправь фото. **В подписи к фото напиши число**, сколько листовок ты раздал (только цифру).")

    elif data.startswith("complete_route_"):
        r_id = int(data.split("_")[2])
        
        cur.execute("""
            SELECT r.target_flyers, ur.current_flyers 
            FROM user_routes ur 
            JOIN routes r ON ur.route_id = r.id 
            WHERE ur.user_id = %s AND ur.route_id = %s AND ur.status = 'active'
        """, (uid, r_id))
        row = cur.fetchone()
        
        if row:
            target, current = row
            if current < target:
                bot.answer_callback_query(call.id, f"❌ Вы раздали {current} из {target} листовок. Завершить маршрут нельзя!", show_alert=True)
                return

        cur.execute("UPDATE user_routes SET status='history' WHERE user_id=%s AND route_id=%s AND status='active'", (uid, r_id))
        cur.execute("UPDATE routes SET status='completed' WHERE id=%s", (r_id,))
        conn.commit()
        bot.send_message(uid, "🎉 План выполнен, маршрут завершен! Он добавлен в историю.")
        
        user_name = call.from_user.first_name
        user_username = call.from_user.username
        admin_text = f"✅ <a href='tg://user?id={uid}'>{user_name}</a>"
        if user_username: admin_text += f" (@{user_username})"
        admin_text += f" завершил маршрут #{r_id}, выполнив план ({current}/{target})."
        
        for admin_id in ADMIN_IDS:
            try: bot.send_message(admin_id, admin_text, parse_mode="HTML")
            except: pass

    elif data.startswith("cancel_route_"):
        r_id = int(data.split("_")[2])
        cur.execute("UPDATE user_routes SET status='history' WHERE user_id=%s AND route_id=%s AND status='active'", (uid, r_id))
        cur.execute("UPDATE routes SET status='available' WHERE id=%s", (r_id,))
        conn.commit()
        bot.send_message(uid, "❌ Ты отменил маршрут. Он снова доступен для других.")
        
        user_name = call.from_user.first_name
        user_username = call.from_user.username
        admin_text = f"⚠️ <a href='tg://user?id={uid}'>{user_name}</a>"
        if user_username: admin_text += f" (@{user_username})"
        admin_text += f" отменил маршрут #{r_id}. Маршрут снова свободен."
        
        for admin_id in ADMIN_IDS:
            try: bot.send_message(admin_id, admin_text, parse_mode="HTML")
            except: pass

    # --- Админка ---
    elif data == "admin_active_routes":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        
        cur.execute("""
            SELECT ur.user_id, ur.user_name, ur.user_username, r.id, r.name, ur.taken_at, r.target_flyers, ur.current_flyers
            FROM user_routes ur 
            JOIN routes r ON ur.route_id = r.id 
            WHERE ur.status = 'active'
        """)
        rows = cur.fetchall()
        
        if not rows:
            bot.send_message(uid, "Сейчас никто не взял ни одного маршрута.")
        else:
            text = "👥 <b>Кто сейчас на маршрутах:</b>\n\n"
            for u_id, u_name, u_uname, r_id, r_name, t_at, target, current in rows:
                link = f"<a href='tg://user?id={u_id}'>{u_name}</a>"
                if u_uname: link += f" (@{u_uname})"
                text += f"👤 {link} — 🗺 #{r_id} ({r_name})\n   📊 Листовки: {current}/{target} | Взял: {t_at}\n\n"
            bot.send_message(uid, text, parse_mode="HTML")
        bot.answer_callback_query(call.id)

    elif data == "admin_history":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        
        cur.execute("""
            SELECT ur.user_id, ur.user_name, ur.user_username, r.id, r.name, ur.taken_at, ur.current_flyers, r.target_flyers
            FROM user_routes ur 
            JOIN routes r ON ur.route_id = r.id 
            WHERE ur.status = 'history'
            ORDER BY ur.id DESC LIMIT 20
        """)
        rows = cur.fetchall()
        
        if not rows:
            bot.send_message(uid, "История пока пуста.")
        else:
            text = "📜 <b>Последние 20 маршрутов (История):</b>\n\n"
            for u_id, u_name, u_uname, r_id, r_name, t_at, current, target in rows:
                link = f"<a href='tg://user?id={u_id}'>{u_name}</a>"
                if u_uname: link += f" (@{u_uname})"
                status = "✅ Завершен" if current >= target else "❌ Отменен/Не выполнен"
                text += f"👤 {link} — 🗺 #{r_id} ({r_name})\n   📊 {current}/{target} | {status} | {t_at}\n\n"
            bot.send_message(uid, text, parse_mode="HTML")
        bot.answer_callback_query(call.id)

    elif data == "admin_add_route":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        admin_state[uid] = {"step": "route_name", "data": {}}
        bot.send_message(uid, "Шаг 1/4. Введи название/номер маршрута:")
        bot.answer_callback_query(call.id)

    elif data == "admin_del_route":
        if not is_admin(uid): return bot.answer_callback_query(call.id, "Нет доступа")
        admin_state[uid] = {"step": "delete_route", "data": {}}
        bot.send_message(uid, "Введи ID маршрута для удаления:")
        bot.answer_callback_query(call.id)

# ================== ОБРАБОТКА ФОТООТЧЕТОВ ==================
@bot.message_handler(func=lambda m: m.from_user.id in report_state, content_types=['photo'])
def handle_photo_report(message):
    uid = message.from_user.id
    r_id = report_state[uid]
    
    caption = message.caption
    if not caption or not caption.isdigit():
        bot.send_message(uid, "❌ Ошибка: ты не написал число в подписи к фото! Отправь фото заново и в подписи напиши только цифру (например: 50).")
        return
    
    count = int(caption)
    file_id = message.photo[-1].file_id
    
    cur.execute("UPDATE user_routes SET current_flyers = current_flyers + %s WHERE user_id=%s AND route_id=%s AND status='active'", (count, uid, r_id))
    conn.commit()
    
    cur.execute("""
        SELECT r.target_flyers, ur.current_flyers 
        FROM user_routes ur 
        JOIN routes r ON ur.route_id = r.id 
        WHERE ur.user_id = %s AND ur.route_id = %s
    """, (uid, r_id))
    target, current = cur.fetchone()
    
    bot.send_message(uid, f"✅ Принято! Добавлено {count} листовок.\n📊 Твой прогресс: {current} / {target}")
    del report_state[uid]
    
    user_name = message.from_user.first_name
    user_username = message.from_user.username
    admin_text = f"📸 <b>Фотоотчет</b> от <a href='tg://user?id={uid}'>{user_name}</a>"
    if user_username: admin_text += f" (@{user_username})"
    admin_text += f"\nДобавил: {count} листовок. Прогресс: {current}/{target}"
    
    for admin_id in ADMIN_IDS:
        try:
            bot.send_photo(admin_id, file_id, caption=admin_text, parse_mode="HTML")
        except: pass

# ================== АДМИН ВВОД ==================
@bot.message_handler(func=lambda m: m.from_user.id in admin_state, content_types=["text", "photo"])
def admin_menu():
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton("👥 Кто на маршрутах (Активные)", callback_data="admin_active_routes"),
        types.InlineKeyboardButton("📜 История всех маршрутов", callback_data="admin_history"),
        types.InlineKeyboardButton("➕ Добавить маршрут", callback_data="admin_add_route"),
        types.InlineKeyboardButton("🗑 Удалить маршрут по ID", callback_data="admin_del_route")
    )
    return kb

    # --- АДМИНКА (кусок внутри callback) ---
    elif data == "admin_active_routes":
        if not is_admin(uid): return
        cur.execute("SELECT ur.user_id, ur.user_name, r.id, r.name, ur.taken_at, r.target_flyers, ur.current_flyers FROM user_routes ur JOIN routes r ON ur.route_id = r.id WHERE ur.status = 'active'")
        rows = cur.fetchall()
        if not rows: bot.send_message(uid, "Сейчас никто не на маршруте.")
        else:
            text = "👥 <b>Кто на маршрутах:</b>\n\n"
            for u_id, u_name, r_id, r_name, t_at, target, current in rows:
                text += f"👤 <a href='tg://user?id={u_id}'>{u_name}</a> — 🗺 #{r_id} ({r_name})\n   📊 {current}/{target} | {t_at}\n\n"
            bot.send_message(uid, text, parse_mode="HTML")
        bot.answer_callback_query(call.id)

    elif data == "admin_history":
        if not is_admin(uid): return
        cur.execute("SELECT ur.user_id, ur.user_name, r.id, r.name, ur.taken_at, ur.current_flyers, r.target_flyers FROM user_routes ur JOIN routes r ON ur.route_id = r.id WHERE ur.status = 'history' ORDER BY ur.id DESC LIMIT 20")
        rows = cur.fetchall()
        if not rows: bot.send_message(uid, "История пуста.")
        else:
            text = "📜 <b>История:</b>\n\n"
            for u_id, u_name, r_id, r_name, t_at, current, target in rows:
                status = "✅" if current >= target else "❌"
                text += f"👤 <a href='tg://user?id={u_id}'>{u_name}</a> — #{r_id} | {current}/{target} {status} | {t_at}\n"
            bot.send_message(uid, text, parse_mode="HTML")
        bot.answer_callback_query(call.id)

    elif data == "admin_add_route":
        if not is_admin(uid): return
        admin_state[uid] = {"step": "route_name", "data": {}}
        bot.send_message(uid, "Шаг 1/4. Введи название/номер маршрута:")
        bot.answer_callback_query(call.id)

    elif data == "admin_del_route":
        if not is_admin(uid): return
        admin_state[uid] = {"step": "delete_route", "data": {}}
        bot.send_message(uid, "Введи ID маршрута для удаления:")
        bot.answer_callback_query(call.id)


# ================== АДМИН ВВОД (замени старый блок на этот) ==================
@bot.message_handler(func=lambda m: m.from_user.id in admin_state, content_types=["text", "photo"])
def admin_step(message):
    uid = message.from_user.id
    state = admin_state[uid]
    step = state["step"]
    
    if message.content_type == "text" and message.text.startswith("/"):
        del admin_state[uid]
        return bot.send_message(uid, "Отменено.")
        
    if step == "route_name":
        state["data"]["name"] = message.text.strip()
        state["step"] = "route_desc"
        bot.send_message(uid, "Шаг 2/4. Введи описание:")
        
    elif step == "route_desc":
        state["data"]["desc"] = message.text.strip()
        state["step"] = "route_target"
        bot.send_message(uid, "Шаг 3/4. Сколько листовок раздать? (число):")
        
    elif step == "route_target":
        try:
            state["data"]["target"] = int(message.text.strip())
            state["step"] = "route_image"
            bot.send_message(uid, "Шаг 4/4. Отправь картинку (фото):")
        except ValueError: 
            bot.send_message(uid, "❌ Нужно ввести именно число!")
            
    elif step == "route_image":
        if message.content_type != "photo": 
            return bot.send_message(uid, "❌ Отправь ФОТО.")
        d = state["data"]
        cur.execute("INSERT INTO routes (name, description, image_id, target_flyers) VALUES (%s, %s, %s, %s)", (d["name"], d["desc"], message.photo[-1].file_id, d["target"]))
        conn.commit()
        del admin_state[uid]
        bot.send_message(uid, f"✅ Маршрут '{d['name']}' добавлен!")
        
    elif step == "delete_route":
        try:
            r_id = int(message.text.strip())
            cur.execute("DELETE FROM routes WHERE id=%s", (r_id,))
            conn.commit()
            del admin_state[uid]
            bot.send_message(uid, f"Маршрут #{r_id} удален.")
        except ValueError: 
            bot.send_message(uid, "❌ ID должен быть числом.")
