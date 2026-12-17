import os, json, re, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = os.environ.get("TOKEN") or os.environ.get("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("TOKEN is not set in Render Environment")

DATA_FILE = "data.json"
PLATE_RE = re.compile(r"^[A-Z]{3}[0-9]{3}$")

def load():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"users": {}, "plates": {}}

def save():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False)

db = load()
bot = Bot(TOKEN)
dp = Dispatcher()

TEXTS = {
    "lt": {
        "choose_lang": "Pasirinkite kalbą / Выберите язык / Choose language",
        "enter_plate": "Įveskite savo automobilio numerį, pvz. ABC123",
        "bad_plate": "Neteisingas formatas. Reikia 3 raidės ir 3 skaičiai, pvz. ABC123",
        "plate_taken": "Šis numeris jau užregistruotas kito vartotojo.",
        "registered": "✅ Užregistruota! Jūsų numeris: {plate}",
        "menu": "Jūsų numeris: {plate}\nKą norite daryti?",
        "write": "✉️ Parašyti pagal numerį",
        "change": "🔄 Pakeisti numerį",
        "my": "🚗 Mano numeris",
        "enter_target": "Įveskite numerį, kuriam norite parašyti, pvz. ABC123",
        "not_found": "Šis numeris dar neužregistruotas PlatesLT.",
        "self": "Negalite rašyti sau.",
        "enter_text": "Dabar parašykite žinutės tekstą:",
        "sent": "✅ Žinutė išsiųsta anonimiškai.",
        "incoming": "📩 Anoniminė žinutė dėl numerio {plate}:\n\n{text}",
        "reply": "↩️ Atsakyti",
        "enter_reply": "Parašykite atsakymą:",
    },
    "ru": {
        "choose_lang": "Pasirinkite kalbą / Выберите язык / Choose language",
        "enter_plate": "Введите номер своей машины, например ABC123",
        "bad_plate": "Неправильный формат. Надо 3 буквы и 3 цифры, например ABC123",
        "plate_taken": "Этот номер уже зарегистрирован другим пользователем.",
        "registered": "✅ Зарегистрировано! Ваш номер: {plate}",
        "menu": "Ваш номер: {plate}\nЧто хотите сделать?",
        "write": "✉️ Написать по номеру",
        "change": "🔄 Сменить номер",
        "my": "🚗 Мой номер",
        "enter_target": "Введите номер, которому хотите написать, например ABC123",
        "not_found": "Этот номер ещё не зарегистрирован в PlatesLT.",
        "self": "Нельзя писать самому себе.",
        "enter_text": "Теперь напишите текст сообщения:",
        "sent": "✅ Сообщение отправлено анонимно.",
        "incoming": "📩 Анонимное сообщение по номеру {plate}:\n\n{text}",
        "reply": "↩️ Ответить",
        "enter_reply": "Напишите ответ:",
    },
    "en": {
        "choose_lang": "Pasirinkite kalbą / Выберите язык / Choose language",
        "enter_plate": "Enter your car plate, e.g. ABC123",
        "bad_plate": "Wrong format. Need 3 letters and 3 numbers, e.g. ABC123",
        "plate_taken": "This plate is already registered by another user.",
        "registered": "✅ Registered! Your plate: {plate}",
        "menu": "Your plate: {plate}\nWhat do you want to do?",
        "write": "✉️ Write by plate",
        "change": "🔄 Change plate",
        "my": "🚗 My plate",
        "enter_target": "Enter the plate you want to write to, e.g. ABC123",
        "not_found": "This plate is not registered in PlatesLT yet.",
        "self": "You cannot write to yourself.",
        "enter_text": "Now write your message text:",
        "sent": "✅ Message sent anonymously.",
        "incoming": "📩 Anonymous message for plate {plate}:\n\n{text}",
        "reply": "↩️ Reply",
        "enter_reply": "Write your reply:",
    },
}

def user(uid):
    return db["users"].setdefault(str(uid), {"lang": "ru", "plate": None, "state": None, "target": None, "reply_to": None})

def t(uid, key, **kw):
    lang = user(uid).get("lang") or "ru"
    return TEXTS[lang][key].format(**kw)

def lang_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🇱🇹 Lietuvių", callback_data="lang:lt"),
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
        InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en"),
    ]])

def menu_kb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(uid, "write"), callback_data="write")],
        [InlineKeyboardButton(text=t(uid, "change"), callback_data="change"),
         InlineKeyboardButton(text=t(uid, "my"), callback_data="my")],
    ])

@dp.message(CommandStart())
async def start(message: Message):
    u = user(message.from_user.id)
    u["state"] = None
    save()
    if u.get("plate"):
        await message.answer(t(message.from_user.id, "menu", plate=u["plate"]), reply_markup=menu_kb(message.from_user.id))
    else:
        await message.answer(TEXTS["ru"]["choose_lang"], reply_markup=lang_kb())

@dp.callback_query(F.data.startswith("lang:"))
async def choose_lang(cb: CallbackQuery):
    u = user(cb.from_user.id)
    u["lang"] = cb.data.split(":")[1]
    u["state"] = "enter_plate"
    save()
    await cb.message.answer(t(cb.from_user.id, "enter_plate"))
    await cb.answer()

@dp.callback_query(F.data == "write")
async def write(cb: CallbackQuery):
    u = user(cb.from_user.id); u["state"] = "enter_target"; save()
    await cb.message.answer(t(cb.from_user.id, "enter_target")); await cb.answer()

@dp.callback_query(F.data == "change")
async def change(cb: CallbackQuery):
    u = user(cb.from_user.id); u["state"] = "enter_plate"; save()
    await cb.message.answer(t(cb.from_user.id, "enter_plate")); await cb.answer()

@dp.callback_query(F.data == "my")
async def my(cb: CallbackQuery):
    u = user(cb.from_user.id)
    await cb.message.answer(t(cb.from_user.id, "menu", plate=u.get("plate") or "-"), reply_markup=menu_kb(cb.from_user.id))
    await cb.answer()

@dp.callback_query(F.data.startswith("reply:"))
async def reply(cb: CallbackQuery):
    u = user(cb.from_user.id)
    u["state"] = "enter_reply"; u["reply_to"] = cb.data.split(":")[1]; save()
    await cb.message.answer(t(cb.from_user.id, "enter_reply")); await cb.answer()

@dp.message()
async def handle(message: Message):
    uid = message.from_user.id
    u = user(uid)
    text = (message.text or "").strip()
    state = u.get("state")

    if state == "enter_plate":
        plate = text.upper().replace(" ", "").replace("-", "")
        if not PLATE_RE.match(plate):
            await message.answer(t(uid, "bad_plate")); return
        owner = db["plates"].get(plate)
        if owner and str(owner) != str(uid):
            await message.answer(t(uid, "plate_taken")); return
        old = u.get("plate")
        if old and db["plates"].get(old) == str(uid):
            del db["plates"][old]
        u["plate"] = plate; u["state"] = None
        db["plates"][plate] = str(uid); save()
        await message.answer(t(uid, "registered", plate=plate), reply_markup=menu_kb(uid))
        return

    if state == "enter_target":
        plate = text.upper().replace(" ", "").replace("-", "")
        if not PLATE_RE.match(plate):
            await message.answer(t(uid, "bad_plate")); return
        if plate == u.get("plate"):
            await message.answer(t(uid, "self")); return
        if plate not in db["plates"]:
            await message.answer(t(uid, "not_found")); return
        u["target"] = plate; u["state"] = "enter_text"; save()
        await message.answer(t(uid, "enter_text")); return

    if state in ("enter_text", "enter_reply"):
        if state == "enter_text":
            plate = u.get("target"); target_id = db["plates"].get(plate)
        else:
            target_id = u.get("reply_to")
            plate = user(int(target_id)).get("plate") if target_id else "-"
        if not target_id:
            await message.answer(t(uid, "not_found")); return
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=t(int(target_id), "reply"), callback_data=f"reply:{uid}")
        ]])
        await bot.send_message(int(target_id), t(int(target_id), "incoming", plate=plate, text=text), reply_markup=kb)
        u["state"] = None; u["target"] = None; u["reply_to"] = None; save()
        await message.answer(t(uid, "sent"), reply_markup=menu_kb(uid))
        return

    # No state: if registered show menu, otherwise start registration
    if u.get("plate"):
        # If user just sent a plate, treat it as target
        plate = text.upper().replace(" ", "").replace("-", "")
        if PLATE_RE.match(plate):
            u["state"] = "enter_target"; save()
            message.text = plate
            await handle(message); return
        await message.answer(t(uid, "menu", plate=u["plate"]), reply_markup=menu_kb(uid))
    else:
        await message.answer(TEXTS["ru"]["choose_lang"], reply_markup=lang_kb())

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"PlatesLT bot is running")
    def log_message(self, *args):
        pass

def health():
    port = int(os.environ.get("PORT", "10000"))
    print(f"Health server started on port {port}", flush=True)
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

if __name__ == "__main__":
    threading.Thread(target=health, daemon=True).start()
    import asyncio
    asyncio.run(dp.start_polling(bot))
