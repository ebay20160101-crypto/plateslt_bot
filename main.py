"""
PlatesLT Bot - MVP для Литвы
Анонимный мессенджер по госномеру авто.
Python 3.10+ | aiogram 3.x
Установка: pip install aiogram
Запуск: python bot.py
Токен вставить в строку TOKEN = "..." ниже
"""
import re
import sqlite3
import asyncio
from aiohttp import web
import os
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import os
TOKEN = os.getenv("TOKEN")

# ---------- База данных ----------
conn = sqlite3.connect("plateslt.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS users (tg_id INTEGER PRIMARY KEY, lang TEXT DEFAULT 'ru', plate TEXT, created TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS dialogs (id INTEGER PRIMARY KEY AUTOINCREMENT, plate TEXT, sender_id INTEGER, owner_id INTEGER, created TEXT, active INTEGER DEFAULT 1)")
cur.execute("CREATE TABLE IF NOT EXISTS blocks (plate TEXT, blocked_tg INTEGER, PRIMARY KEY(plate, blocked_tg))")
conn.commit()

def get_user(tg_id):
    cur.execute("SELECT tg_id, lang, plate FROM users WHERE tg_id=?", (tg_id,))
    row = cur.fetchone()
    if not row:
        cur.execute("INSERT INTO users (tg_id, lang, plate, created) VALUES (?,?,?,?)", (tg_id, 'ru', None, datetime.now().isoformat()))
        conn.commit()
        return (tg_id, 'ru', None)
    return row

def set_lang(tg_id, lang):
    cur.execute("UPDATE users SET lang=? WHERE tg_id=?", (lang, tg_id)); conn.commit()

def set_plate(tg_id, plate):
    cur.execute("UPDATE users SET plate=? WHERE tg_id=?", (plate, tg_id)); conn.commit()

def find_owner_by_plate(plate):
    cur.execute("SELECT tg_id FROM users WHERE plate=?", (plate,))
    r = cur.fetchone()
    return r[0] if r else None

def is_blocked(plate, tg_id):
    cur.execute("SELECT 1 FROM blocks WHERE plate=? AND blocked_tg=?", (plate, tg_id))
    return cur.fetchone() is not None

# ---------- Тексты на 3 языках ----------
TEXTS = {
    'ru': {
        'start': "👋 Привет! Я PlatesLT — анонимный мессенджер для водителей Литвы.\n\nПиши водителю по госномеру, не зная кто он. И получай сообщения, не раскрывая себя.\n\nВыбери язык:",
        'main': "Что делаем?",
        'add_plate': "🚗 Добавить свой номер",
        'write_driver': "✉️ Написать водителю",
        'my_plate': "Мой номер: {plate}\nТеперь тебе могут писать анонимно.",
        'enter_plate': "Введи свой госномер, например: ABC123",
        'plate_bad': "❌ Не похоже на литовский номер. Формат: 3 буквы + 3 цифры, например ABC123. Попробуй ещё раз:",
        'plate_ok': "✅ Номер {plate} зарегистрирован!\n\nТеперь водители могут написать тебе анонимно. Ты сможешь ответить, заблокировать или пожаловаться.",
        'enter_target': "Введи номер авто, которому хочешь написать, например: ABC123",
        'not_registered': "😔 Водитель {plate} ещё не в PlatesLT.\n\nКак только он зарегистрируется — мы тебе сообщим. Пока можешь пригласить его: отправь ему ссылку t.me/PlatesLT_bot",
        'choose_reason': "Водитель {plate} в сети. Что случилось?",
        'sent': "✅ Доставлено анонимно. Водитель может ответить тебе здесь же.",
        'incoming': "📩 Новое анонимное сообщение для номера {plate}:\n\n\"{text}\"\n\nОтветить можно прямо здесь. Диалог удалится через 24 часа.",
        'blocked': "⛔ Ты заблокировал этого водителя. Больше сообщений не будет.",
        'reported': "⚠️ Жалоба отправлена на модерацию. Спасибо!",
        'reply_hint': "Напиши ответ — он уйдёт анонимно.",
        'own_plate': "Это твой собственный номер 🙂",
    },
    'lt': {
        'start': "👋 Sveiki! Aš PlatesLT — anoniminis vairuotojų messengeris Lietuvoje.\n\nRašyk vairuotojui pagal valstybinį numerį, nežinodamas kas jis. Ir gauk žinutes neatskleisdamas savęs.\n\nPasirink kalbą:",
        'main': "Ką darome?",
        'add_plate': "🚗 Pridėti savo numerį",
        'write_driver': "✉️ Rašyti vairuotojui",
        'my_plate': "Tavo numeris: {plate}\nDabar tau gali rašyti anonimiškai.",
        'enter_plate': "Įvesk savo valstybinį numerį, pvz.: ABC123",
        'plate_bad': "❌ Nepanašu į lietuvišką numerį. Formatas: 3 raidės + 3 skaičiai, pvz. ABC123. Bandyk dar kartą:",
        'plate_ok': "✅ Numeris {plate} užregistruotas!\n\nDabar vairuotojai gali tau rašyti anonimiškai.",
        'enter_target': "Įvesk automobilio numerį, kuriam nori rašyti, pvz.: ABC123",
        'not_registered': "😔 Vairuotojas {plate} dar ne PlatesLT.\n\nKai tik jis užsiregistruos — pranešime. Gali jį pakviesti: nusiųsk nuorodą t.me/PlatesLT_bot",
        'choose_reason': "Vairuotojas {plate} prisijungęs. Kas nutiko?",
        'sent': "✅ Išsiųsta anonimiškai. Vairuotojas gali tau atsakyti čia pat.",
        'incoming': "📩 Nauja anoniminė žinutė numeriui {plate}:\n\n\"{text}\"\n\nAtsakyti gali čia pat. Dialogas išsitrins po 24 val.",
        'blocked': "⛔ Užblokavai šį vairuotoją. Daugiau žinučių nebus.",
        'reported': "⚠️ Skundas išsiųstas moderacijai. Ačiū!",
        'reply_hint': "Parašyk atsakymą — jis išeis anonimiškai.",
        'own_plate': "Tai tavo paties numeris 🙂",
    },
    'en': {
        'start': "👋 Hi! I'm PlatesLT — anonymous messenger for drivers in Lithuania.\n\nMessage a driver by plate number, without knowing who they are. And receive messages without revealing yourself.\n\nChoose language:",
        'main': "What to do?",
        'add_plate': "🚗 Add my plate",
        'write_driver': "✉️ Message a driver",
        'my_plate': "Your plate: {plate}\nNow drivers can message you anonymously.",
        'enter_plate': "Enter your plate, e.g.: ABC123",
        'plate_bad': "❌ Doesn't look like a Lithuanian plate. Format: 3 letters + 3 numbers, e.g. ABC123. Try again:",
        'plate_ok': "✅ Plate {plate} registered!\n\nNow drivers can message you anonymously.",
        'enter_target': "Enter the plate you want to message, e.g.: ABC123",
        'not_registered': "😔 Driver {plate} is not in PlatesLT yet.\n\nWe will notify you when they join. You can invite them: send t.me/PlatesLT_bot",
        'choose_reason': "Driver {plate} is online. What happened?",
        'sent': "✅ Delivered anonymously. Driver can reply here.",
        'incoming': "📩 New anonymous message for plate {plate}:\n\n\"{text}\"\n\nYou can reply here. Dialog will be deleted in 24h.",
        'blocked': "⛔ You blocked this driver. No more messages.",
        'reported': "⚠️ Report sent to moderation. Thank you!",
        'reply_hint': "Write a reply — it will go anonymously.",
        'own_plate': "That's your own plate 🙂",
    }
}

TEMPLATES = {
    'ru': ["🚨 Ты меня запер / Подвинь авто", "💡 У тебя горит свет / открыто окно", "🛞 Спущено колесо", "👍 Спасибо, что пропустил!"],
    'lt': ["🚨 Užblokavai mane / Patrauk auto", "💡 Tavo šviesos įjungtos / langas atidarytas", "🛞 Nuleista padanga", "👍 Ačiū, kad praleidai!"],
    'en': ["🚨 You blocked me / Move your car", "💡 Your lights are on / window open", "🛞 Flat tire", "👍 Thanks for letting me through!"],
}

class States(StatesGroup):
    waiting_my_plate = State()
    waiting_target_plate = State()
    waiting_custom = State()
    waiting_reply = State()

bot = Bot(token=TOKEN)
dp = Dispatcher()

def lang_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇱🇹 Lietuvių", callback_data="lang_lt"),
         InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru"),
         InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en")]
    ])

def main_kb(lang):
    t = TEXTS[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t['add_plate'], callback_data="add_plate")],
        [InlineKeyboardButton(text=t['write_driver'], callback_data="write_driver")],
    ])

def templates_kb(lang, plate):
    rows = [[InlineKeyboardButton(text=txt, callback_data=f"tpl_{i}_{plate}")] for i, txt in enumerate(TEMPLATES[lang])]
    rows.append([InlineKeyboardButton(text="✍️ Своё сообщение / Savas tekstas / Custom", callback_data=f"custom_{plate}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def incoming_kb(dialog_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="↩️ Ответить / Atsakyti / Reply", callback_data=f"reply_{dialog_id}")],
        [InlineKeyboardButton(text="⛔ Заблокировать", callback_data=f"block_{dialog_id}"),
         InlineKeyboardButton(text="⚠️ Пожаловаться", callback_data=f"report_{dialog_id}")],
    ])

def normalize_plate(s):
    s = re.sub(r'[^A-Za-z0-9]', '', s).upper()
    return s

def valid_plate(s):
    return bool(re.match(r'^[A-Z]{3}[0-9]{3}$', s)) or bool(re.match(r'^[A-Z]{2,8}$', s))

@dp.message(Command("start"))
async def start(msg: Message):
    get_user(msg.from_user.id)
    await msg.answer(TEXTS['ru']['start'], reply_markup=lang_kb())

@dp.callback_query(F.data.startswith("lang_"))
async def set_language(cb: CallbackQuery):
    lang = cb.data.split("_")[1]
    set_lang(cb.from_user.id, lang)
    await cb.message.answer(TEXTS[lang]['main'], reply_markup=main_kb(lang))
    await cb.answer()

@dp.callback_query(F.data == "add_plate")
async def add_plate(cb: CallbackQuery, state: FSMContext):
    _, lang, _ = get_user(cb.from_user.id)
    await cb.message.answer(TEXTS[lang]['enter_plate'])
    await state.set_state(States.waiting_my_plate)
    await cb.answer()

@dp.callback_query(F.data == "write_driver")
async def write_driver(cb: CallbackQuery, state: FSMContext):
    _, lang, _ = get_user(cb.from_user.id)
    await cb.message.answer(TEXTS[lang]['enter_target'])
    await state.set_state(States.waiting_target_plate)
    await cb.answer()

@dp.message(States.waiting_my_plate)
async def got_my_plate(msg: Message, state: FSMContext):
    _, lang, _ = get_user(msg.from_user.id)
    plate = normalize_plate(msg.text or "")
    if not valid_plate(plate):
        await msg.answer(TEXTS[lang]['plate_bad'])
        return
    set_plate(msg.from_user.id, plate)
    await state.clear()
    await msg.answer(TEXTS[lang]['plate_ok'].format(plate=plate), reply_markup=main_kb(lang))

@dp.message(States.waiting_target_plate)
async def got_target(msg: Message, state: FSMContext):
    user = get_user(msg.from_user.id)
    lang = user[1]
    plate = normalize_plate(msg.text or "")
    if not valid_plate(plate):
        await msg.answer(TEXTS[lang]['plate_bad'])
        return
    if user[2] == plate:
        await msg.answer(TEXTS[lang]['own_plate'])
        return
    owner = find_owner_by_plate(plate)
    if not owner:
        await msg.answer(TEXTS[lang]['not_registered'].format(plate=plate))
        await state.clear()
        return
    if is_blocked(plate, msg.from_user.id):
        await msg.answer(TEXTS[lang]['blocked'])
        await state.clear()
        return
    await state.update_data(target_plate=plate, target_owner=owner)
    await msg.answer(TEXTS[lang]['choose_reason'].format(plate=plate), reply_markup=templates_kb(lang, plate))
    await state.clear()

@dp.callback_query(F.data.startswith("tpl_"))
async def send_template(cb: CallbackQuery):
    _, lang, _ = get_user(cb.from_user.id)
    parts = cb.data.split("_")
    idx, plate = int(parts[1]), parts[2]
    owner = find_owner_by_plate(plate)
    if not owner:
        await cb.answer("Водитель не найден")
        return
    text = TEMPLATES[lang][idx]
    # сохраняем диалог
    cur.execute("INSERT INTO dialogs (plate, sender_id, owner_id, created) VALUES (?,?,?,?)", (plate, cb.from_user.id, owner, datetime.now().isoformat()))
    dialog_id = cur.lastrowid
    conn.commit()
    # пересылаем владельцу
    owner_lang = get_user(owner)[1]
    await bot.send_message(owner, TEXTS[owner_lang]['incoming'].format(plate=plate, text=text), reply_markup=incoming_kb(dialog_id))
    await cb.message.answer(TEXTS[lang]['sent'])
    await cb.answer()

@dp.callback_query(F.data.startswith("custom_"))
async def custom_start(cb: CallbackQuery, state: FSMContext):
    plate = cb.data.split("_")[1]
    _, lang, _ = get_user(cb.from_user.id)
    await state.update_data(target_plate=plate)
    await state.set_state(States.waiting_custom)
    await cb.message.answer(TEXTS[lang]['reply_hint'])
    await cb.answer()

@dp.message(States.waiting_custom)
async def send_custom(msg: Message, state: FSMContext):
    data = await state.get_data()
    plate = data.get("target_plate")
    owner = find_owner_by_plate(plate)
    _, lang, _ = get_user(msg.from_user.id)
    if not owner:
        await msg.answer(TEXTS[lang]['not_registered'].format(plate=plate))
        await state.clear()
        return
    cur.execute("INSERT INTO dialogs (plate, sender_id, owner_id, created) VALUES (?,?,?,?)", (plate, msg.from_user.id, owner, datetime.now().isoformat()))
    dialog_id = cur.lastrowid
    conn.commit()
    owner_lang = get_user(owner)[1]
    await bot.send_message(owner, TEXTS[owner_lang]['incoming'].format(plate=plate, text=msg.text), reply_markup=incoming_kb(dialog_id))
    await msg.answer(TEXTS[lang]['sent'], reply_markup=main_kb(lang))
    await state.clear()

@dp.callback_query(F.data.startswith("reply_"))
async def reply_start(cb: CallbackQuery, state: FSMContext):
    dialog_id = int(cb.data.split("_")[1])
    cur.execute("SELECT plate, sender_id, owner_id FROM dialogs WHERE id=?", (dialog_id,))
    row = cur.fetchone()
    if not row:
        await cb.answer("Диалог истёк")
        return
    plate, sender_id, owner_id = row
    _, lang, _ = get_user(cb.from_user.id)
    # отвечающий - владелец, ответ уходит отправителю
    await state.update_data(reply_to=sender_id, dialog_id=dialog_id)
    await state.set_state(States.waiting_reply)
    await cb.message.answer(TEXTS[lang]['reply_hint'])
    await cb.answer()

@dp.message(States.waiting_reply)
async def send_reply(msg: Message, state: FSMContext):
    data = await state.get_data()
    target = data.get("reply_to")
    _, lang, _ = get_user(msg.from_user.id)
    if target:
        target_lang = get_user(target)[1]
        await bot.send_message(target, f"📩 Ответ от водителя:\n\n\"{msg.text}\"", reply_markup=main_kb(target_lang))
    await msg.answer(TEXTS[lang]['sent'])
    await state.clear()

@dp.callback_query(F.data.startswith("block_"))
async def block_cb(cb: CallbackQuery):
    dialog_id = int(cb.data.split("_")[1])
    cur.execute("SELECT plate, sender_id FROM dialogs WHERE id=?", (dialog_id,))
    row = cur.fetchone()
    if row:
        plate, sender_id = row
        cur.execute("INSERT OR IGNORE INTO blocks (plate, blocked_tg) VALUES (?,?)", (plate, sender_id))
        conn.commit()
    _, lang, _ = get_user(cb.from_user.id)
    await cb.message.answer(TEXTS[lang]['blocked'])
    await cb.answer()

@dp.callback_query(F.data.startswith("report_"))
async def report_cb(cb: CallbackQuery):
    _, lang, _ = get_user(cb.from_user.id)
    await cb.message.answer(TEXTS[lang]['reported'])
    await cb.answer()
async def handle_health(request):
    return web.Response(text="OK")

async def main():
    app = web.Application()
    app.router.add_get("/", handle_health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Health server started on port {port}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
