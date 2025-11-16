import telebot
import sqlite3
import os
from telebot import types

bot = telebot.TeleBot('8426259395:AAH6LhnuYJEB66G_Zew-UINj7AJfNWULpuk')
codes = ["DEV123"]
# ---- БАЗА ДАННЫХ ----

conn = sqlite3.connect("school_bot.db", check_same_thread=False)
cur = conn.cursor()

# Создание таблиц
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    role TEXT,
    fio TEXT,
    class TEXT,
    school_code TEXT,
    passive INTEGER DEFAULT 0
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS schools (
    school_code TEXT PRIMARY KEY,
    school_name TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS dev_codes (
    code TEXT PRIMARY KEY
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS active_requests (
    user_id INTEGER UNIQUE,
    req_id INTEGER,
    school_code TEXT,
    status TEXT,
    handled_by INTEGER,
    message TEXT,
    photo_path TEXT
)
""")

for c in codes:
    cur.execute("INSERT OR IGNORE INTO dev_codes (code) VALUES (?)", (c,))
conn.commit()

state = {}
temp = {}

# ---- ФУНКЦИИ ----

def get_user(uid):
    cur.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    return cur.fetchone()

def get_school_folder(code):
    if not os.path.exists("schools"):
        os.mkdir("schools")
    path = f"schools/{code}"
    if not os.path.exists(path):
        os.mkdir(path)
    return path

def generate_request_id(school_code):
    folder = get_school_folder(school_code)
    files = os.listdir(folder)
    nums = [int(f.split("_")[1].split(".")[0]) for f in files if f.startswith("req_")]
    return max(nums, default=0) + 1

# ---- РЕГИСТРАЦИЯ ----

@bot.message_handler(commands=['start'])
def start(message):
    uid = message.chat.id
    u = get_user(uid)

    if u:
        role = u[1]

        if role == "student":
            kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
            kb.add("Заявить о проблеме")
            kb.add("Мои данные")

            return bot.send_message(
                uid,
                "Вы уже зарегистрированы как ученик.",
                reply_markup=kb
            )

        elif role == "ol":
            kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
            kb.add("Заявки")
            kb.add("Создать объявление")
            kb.add("Пассивный режим вкл/выкл")

            return bot.send_message(
                uid,
                "Вы уже зарегистрированы как ответственное лицо.",
                reply_markup=kb
            )

        return bot.send_message(uid, "Вы уже зарегистрированы.")

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Ученик", "Ответственное лицо")

    bot.send_message(uid, "Выберите, кто вы:", reply_markup=kb)

@bot.message_handler(func=lambda m: m.text in ["Ученик", "Ответственное лицо"])
def choose_role(message):
    uid = message.chat.id
    if message.text == "Ученик":
        state[uid] = "fio_student"
        temp[uid] = {"role": "student"}
        bot.send_message(uid, "Введите ФИО:")
    else:
        state[uid] = "dev_code"
        temp[uid] = {"role": "ol"}
        bot.send_message(uid, "Введите код разработчика:")


# --- Проверка кода разработчика ---

@bot.message_handler(func=lambda m: state.get(m.chat.id) == "dev_code")
def check_dev_code(message):
    uid = message.chat.id
    code = message.text.strip()

    cur.execute("SELECT code FROM dev_codes WHERE code=?", (code,))
    if not cur.fetchone():
        return bot.send_message(uid, "❌ Неверный код. Введите снова:")

    temp[uid]["dev"] = code
    state[uid] = "fio_ol"
    bot.send_message(uid, "Введите ваше ФИО:")


# --- ФИО ученика ---

@bot.message_handler(func=lambda m: state.get(m.chat.id) == "fio_student")
def fio_student(message):
    uid = message.chat.id
    temp[uid]["fio"] = message.text
    state[uid] = "class"
    bot.send_message(uid, "Введите ваш класс (например 8Б):")


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "class")
def class_student(message):
    uid = message.chat.id
    temp[uid]["class"] = message.text
    state[uid] = "school_code_student"
    bot.send_message(uid, "Введите уникальный код вашей школы:")


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "school_code_student")
def school_student(message):
    uid = message.chat.id
    code = message.text.strip()

    cur.execute("SELECT * FROM schools WHERE school_code=?", (code,))
    if not cur.fetchone():
        return bot.send_message(uid, "❌ Такой школы нет. Введите код ещё раз:")

    temp[uid]["school_code"] = code

    cur.execute("""
        INSERT INTO users(user_id, role, fio, class, school_code)
        VALUES(?,?,?,?,?)
    """, (uid, "student", temp[uid]["fio"], temp[uid]["class"], code))
    conn.commit()

    bot.send_message(uid, "Регистрация завершена!", reply_markup=student_kb())
    state.pop(uid)
    temp.pop(uid)


def student_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Заявить о проблеме")
    return kb


def ol_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Заявки", "Создать объявление", "Пассивный режим")
    return kb


# --- ФИО ОЛ ---

@bot.message_handler(func=lambda m: state.get(m.chat.id) == "fio_ol")
def fio_ol(message):
    uid = message.chat.id
    temp[uid]["fio"] = message.text

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Ввести код школы", "Создать новую")
    state[uid] = "ol_school_choice"
    bot.send_message(uid, "Выберите действие:", reply_markup=kb)


# --- Выбор школы ОЛ ---

@bot.message_handler(func=lambda m: state.get(m.chat.id) == "ol_school_choice")
def ol_school_choice(message):
    uid = message.chat.id
    if message.text == "Ввести код школы":
        state[uid] = "enter_school_code_ol"
        bot.send_message(uid, "Введите код существующей школы:")
    else:
        state[uid] = "new_school_name"
        bot.send_message(uid, "Введите название новой школы:")


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "new_school_name")
def new_school_name(message):
    uid = message.chat.id
    name = message.text
    code = str(uid)[-5:]

    temp[uid]["school_code"] = code

    cur.execute("INSERT INTO schools VALUES (?,?)", (code, name))
    conn.commit()

    get_school_folder(code)

    cur.execute("""
        INSERT INTO users(user_id, role, fio, school_code)
        VALUES(?,?,?,?)
    """, (uid, "ol", temp[uid]["fio"], code))
    conn.commit()

    bot.send_message(uid, f"Школа создана!\nКод: {code}", reply_markup=ol_kb())
    state.pop(uid)
    temp.pop(uid)


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "enter_school_code_ol")
def enter_school_code_ol(message):
    uid = message.chat.id
    code = message.text.strip()

    cur.execute("SELECT * FROM schools WHERE school_code=?", (code,))
    if not cur.fetchone():
        return bot.send_message(uid, "❌ Такой школы нет. Введите код снова:")

    temp[uid]["school_code"] = code

    cur.execute("""
        INSERT INTO users(user_id, role, fio, school_code)
        VALUES(?,?,?,?)
    """, (uid, "ol", temp[uid]["fio"], code))
    conn.commit()

    bot.send_message(uid, "Регистрация завершена!", reply_markup=ol_kb())
    state.pop(uid)
    temp.pop(uid)


# ---- ПРИЁМ ЗАЯВОК ----

@bot.message_handler(func=lambda m: m.text == "Заявить о проблеме")
def ask_problem(message):
    uid = message.chat.id
    u = get_user(uid)

    if not u or u[1] != "student":
        return

    cur.execute("SELECT * FROM active_requests WHERE user_id=?", (uid,))
    if cur.fetchone():
        return bot.send_message(uid, "❗ У вас уже есть активная заявка. Дождитесь ответа.")

    state[uid] = "problem_text"
    bot.send_message(uid, "Опишите проблему (можно с фото):")


@bot.message_handler(content_types=['text', 'photo'], func=lambda m: state.get(m.chat.id) == "problem_text")
def receive_problem(message):
    uid = message.chat.id

    text = message.caption if message.photo else message.text
    photo_path = None

    u = get_user(uid)
    school_code = u[4]

    req_id = generate_request_id(school_code)
    folder = get_school_folder(school_code)

    if message.photo:
        file_id = message.photo[-1].file_id
        file = bot.get_file(file_id)
        photo_path = f"{folder}/req_{req_id}.jpg"
        downloaded = bot.download_file(file.file_path)
        with open(photo_path, "wb") as f:
            f.write(downloaded)

    cur.execute("""
        INSERT INTO active_requests(user_id, req_id, school_code, status, handled_by, message, photo_path)
        VALUES(?,?,?,?,?,?,?)
    """, (uid, req_id, school_code, "pending", None, text, photo_path))
    conn.commit()

    cur.execute("SELECT user_id FROM users WHERE role='ol' AND school_code=?", (school_code,))
    for (oid,) in cur.fetchall():
        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton("В спам", callback_data=f"spam:{uid}"),
            types.InlineKeyboardButton("Принять", callback_data=f"ok:{uid}")
        )
        bot.send_message(oid, f"❗ Новая заявка #{req_id}\n{text}",
                         reply_markup=kb)
        if photo_path:
            bot.send_photo(oid, open(photo_path, "rb"))

    bot.send_message(uid, f"Заявка #{req_id} отправлена!")
    state.pop(uid)


# ---- ОЛ список заявок ----

@bot.message_handler(func=lambda m: m.text == "Заявки")
def show_requests(message):
    uid = message.chat.id
    u = get_user(uid)

    if not u or u[1] != "ol":
        return

    code = u[4]

    cur.execute("SELECT user_id, req_id, message FROM active_requests WHERE school_code=?", (code,))
    reqs = cur.fetchall()

    if not reqs:
        return bot.send_message(uid, "Нет активных заявок.")

    kb = types.InlineKeyboardMarkup()
    for user_id, req_id, text in reqs:
        kb.add(types.InlineKeyboardButton(f"#{req_id}: {text[:20]}", callback_data=f"solve:{user_id}"))

    bot.send_message(uid, "Активные заявки:", reply_markup=kb)


# ---- КНОПКИ ----

@bot.callback_query_handler(func=lambda call: call.data.startswith("solve"))
def solve_request(call):
    user_id = int(call.data.split(":")[1])

    cur.execute("SELECT req_id FROM active_requests WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        return bot.answer_callback_query(call.id, "Уже удалено")

    req_id = row[0]

    cur.execute("DELETE FROM active_requests WHERE user_id=?", (user_id,))
    conn.commit()

    bot.send_message(user_id, f"Ваша проблема №{req_id} решена!")
    bot.answer_callback_query(call.id, "Заявка закрыта")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)


@bot.callback_query_handler(func=lambda call: call.data.startswith("spam") or call.data.startswith("ok"))
def handle_request(call):
    action, user_id = call.data.split(":")
    user_id = int(user_id)

    cur.execute("SELECT handled_by, req_id FROM active_requests WHERE user_id=?", (user_id,))
    row = cur.fetchone()

    if not row:
        bot.answer_callback_query(call.id, "Уже обработано")
        return

    handled_by, req_id = row
    if handled_by:
        bot.answer_callback_query(call.id, "Кто-то уже ответил")
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id)
        bot.send_message(call.message.chat.id, f"— уже отвечено пользователем {handled_by}")
        return

    cur.execute("UPDATE active_requests SET handled_by=? WHERE user_id=?", (call.from_user.id, user_id))
    conn.commit()

    bot.answer_callback_query(call.id, "Принято")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id)


# ---- ОБЪЯВЛЕНИЯ ----

@bot.message_handler(func=lambda m: m.text == "Создать объявление")
def create_announcement(message):
    uid = message.chat.id
    state[uid] = "choose_announce_group"

    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Всем", "Только ОЛ", "Отмена")
    bot.send_message(uid, "Кому отправить объявление?", reply_markup=kb)


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "choose_announce_group")
def choose_group(message):
    uid = message.chat.id

    if message.text == "Отмена":
        state.pop(uid)
        return bot.send_message(uid, "Отменено", reply_markup=ol_kb())

    temp[uid] = {"group": message.text}
    state[uid] = "announce_text"
    bot.send_message(uid, "Введите текст объявления:")


@bot.message_handler(func=lambda m: state.get(m.chat.id) == "announce_text")
def announce_text(message):
    uid = message.chat.id

    text = message.text
    u = get_user(uid)
    code = u[4]

    if temp[uid]["group"] == "Всем":
        cur.execute("SELECT user_id FROM users WHERE school_code=?", (code,))
    else:
        cur.execute("SELECT user_id FROM users WHERE school_code=? AND role='ol'", (code,))
    users = cur.fetchall()

    for (x,) in users:
        bot.send_message(x, f"📢 Объявление:\n{text}")

    bot.send_message(uid, "✓ Отправлено", reply_markup=ol_kb())
    state.pop(uid)
    temp.pop(uid)


# ---- ПАССИВНЫЙ РЕЖИМ ----

@bot.message_handler(func=lambda m: m.text == "Пассивный режим")
def passive(message):
    uid = message.chat.id

    cur.execute("SELECT passive FROM users WHERE user_id=?", (uid,))
    passive = cur.fetchone()[0]

    new = 0 if passive else 1

    cur.execute("UPDATE users SET passive=? WHERE user_id=?", (new, uid))
    conn.commit()

    bot.send_message(uid, "Пассивный режим: " + ("ВЫКЛ" if new == 0 else "ВКЛ"))


# ---- ЗАПУСК ----

print("Bot started")
bot.infinity_polling()
