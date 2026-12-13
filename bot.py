import os
import re
import json
import threading
import requests
import telebot
from telebot import types
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9259867587:AAGs3G85M11IGQD99cuHro66IWrtvhMORNY")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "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")

bot = telebot.TeleBot(BOT_TOKEN)

berilgan_savollar = {}
faol_testlar = {}

FANLAR = [
    "Matematika", "Fizika",
    "Kimyo", "Biologiya",
    "Tarix", "Geografiya",
    "Ona tili", "Adabiyot",
    "Ingliz tili", "Informatika"
]


def fanlar_klaviaturasi():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    tugmalar = [types.KeyboardButton(fan) for fan in FANLAR]
    markup.add(*tugmalar)
    return markup


def json_ajratish(matn: str):
    if not matn:
        return None

    kod_blok = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", matn, re.DOTALL | re.IGNORECASE)
    nomzodlar = []
    if kod_blok:
        nomzodlar.append(kod_blok.group(1))

    boshi = matn.find("{")
    oxiri = matn.rfind("}")
    if boshi != -1 and oxiri != -1 and oxiri > boshi:
        nomzodlar.append(matn[boshi:oxiri + 1])

    for raw in nomzodlar:
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("savollar"), list):
                return data
        except json.JSONDecodeError:
            continue

    return None


def mevcut_model_top(headers: dict) -> str:
    try:
        r = requests.get("https://api.groq.com/openai/v1/models", headers=headers, timeout=15)
        if r.status_code == 200:
            models = r.json().get("data", [])
            for m in models:
                mid = m.get("id", "")
                if mid and "whisper" not in mid.lower() and "guard" not in mid.lower():
                    return mid
    except Exception:
        pass
    return "openai/gpt-oss-20b"


@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(
        message.chat.id,
        "Salom! 👋 Pastdagi tugmalardan fanni tanlang.\n"
        "Men sizga 10 ta bosiladigan viktorina (Quiz) savolini yuboraman va oxirida natijangizni hisoblab beraman:",
        reply_markup=fanlar_klaviaturasi()
    )


@bot.message_handler(func=lambda message: message.text in FANLAR)
def generate_test(message):
    user_id = message.chat.id
    fan = message.text.strip()

    bot.send_message(user_id, f"⏳ {fan} fanidan 10 ta viktorina savoli tayyorlanmoqda, biroz kuting...")

    if user_id not in berilgan_savollar:
        berilgan_savollar[user_id] = {}
    if fan not in berilgan_savollar[user_id]:
        berilgan_savollar[user_id][fan] = []

    oldingi = berilgan_savollar[user_id][fan][-20:]
    taqiq_matni = ""
    if oldingi:
        taqiq_matni = "Quyidagi savollarni takrorlama:\n" + "\n".join(oldingi)

    url = "https://api.groq.com/openai/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    prompt = (
        f"{fan} fanidan o'zbek tilida 10 ta qisqa va aniq test savoli tuz. "
        "Javobni FAQAT quyidagi JSON ko'rinishida yoz (boshqa izoh yozma):\n"
        '{"savollar": [{"savol": "Savol?", "variantlar": ["A", "B", "C", "D"], "togri_index": 0}]}\n'
        "Savol 200 belgidan, variantlar 80 belgidan oshmasin. Har bir savolda 4 ta variant bo'lsin. "
        "togri_index 0 dan 3 gacha butun son bo'lsin.\n"
        f"{taqiq_matni}"
    )

    model_nomi = "openai/gpt-oss-20b"

    data = {
        "model": model_nomi,
        "messages": [
            {"role": "system", "content": "Siz faqat to'g'ri JSON qaytaruvchi test tuzuvchi yordamchisiz."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7,
        "response_format": {"type": "json_object"}
    }

    try:
        response = requests.post(url, headers=headers, json=data, timeout=40)
        result = response.json()

        if response.status_code == 404:
            model_nomi = mevcut_model_top(headers)
            data["model"] = model_nomi
            response = requests.post(url, headers=headers, json=data, timeout=40)
            result = response.json()

        if response.status_code != 200 or "choices" not in result:
            bot.send_message(user_id, f"AI API xatosi ({response.status_code}): {result}")
            return

        matn = result["choices"][0]["message"].get("content", "")
        malumot = json_ajratish(matn)

        if not malumot:
            bot.send_message(user_id, "JSON formatini o'qishda xatolik bo'ldi, tugmani qayta bosing.")
            return

        yuboriladigan_savollar = []
        for item in malumot.get("savollar", []):
            if not isinstance(item, dict):
                continue
            savol_raw = str(item.get("savol", "")).strip()
            variantlar_raw = item.get("variantlar", [])
            if not savol_raw or not isinstance(variantlar_raw, list):
                continue

            variantlar = [str(v).strip()[:95] for v in variantlar_raw if str(v).strip()][:4]
            if len(variantlar) < 2:
                continue

            try:
                togri_id = int(item.get("togri_index", 0))
            except (ValueError, TypeError):
                togri_id = 0

            if not (0 <= togri_id < len(variantlar)):
                togri_id = 0

            yuboriladigan_savollar.append({
                "savol": savol_raw,
                "variantlar": variantlar,
                "togri_index": togri_id
            })

            if len(yuboriladigan_savollar) == 10:
                break

        if not yuboriladigan_savollar:
            bot.send_message(user_id, "Yaroqli savollar topilmadi, tugmani qayta bosing.")
            return

        faol_testlar[user_id] = {
            "fan": fan,
            "jami": len(yuboriladigan_savollar),
            "yechilgan": 0,
            "togri": 0,
            "poll_javoblar": {}
        }

        for idx, item in enumerate(yuboriladigan_savollar, start=1):
            savol_matni = f"{idx}/{len(yuboriladigan_savollar)}. {item['savol']}"[:295]
            togri_id = item["togri_index"]

            berilgan_savollar[user_id][fan].append(item["savol"])

            msg = bot.send_poll(
                chat_id=user_id,
                question=savol_matni,
                options=item["variantlar"],
                type="quiz",
                correct_option_id=togri_id,
                is_anonymous=False
            )
            faol_testlar[user_id]["poll_javoblar"][msg.poll.id] = togri_id

    except Exception as e:
        bot.send_message(user_id, f"Xatolik yuz berdi, qayta urinib ko'ring: {e}")


@bot.poll_answer_handler()
def handle_poll_answer(poll_answer):
    user_id = poll_answer.user.id
    poll_id = poll_answer.poll_id
    tanlangan = poll_answer.option_ids[0] if poll_answer.option_ids else -1

    if user_id in faol_testlar and poll_id in faol_testlar[user_id]["poll_javoblar"]:
        togri_id = faol_testlar[user_id]["poll_javoblar"][poll_id]
        faol_testlar[user_id]["yechilgan"] += 1
        if tanlangan == togri_id:
            faol_testlar[user_id]["togri"] += 1

        jami = faol_testlar[user_id]["jami"]
        yechilgan = faol_testlar[user_id]["yechilgan"]
        togri = faol_testlar[user_id]["togri"]
        fan = faol_testlar[user_id]["fan"]

        if yechilgan >= jami:
            foiz = round((togri / jami) * 100)
            bot.send_message(
                user_id,
                f"🏁 **{fan} fanidan test yakunlandi!**\n\n"
                f"✅ To'g'ri javoblar: **{togri} ta**\n"
                f"❌ Xato javoblar: **{jami - togri} ta**\n"
                f"📊 Natija: **{foiz}%**\n\n"
                f"Yana test ishlash uchun pastdagi tugmalardan fanni tanlang 👇",
                parse_mode="Markdown",
                reply_markup=fanlar_klaviaturasi()
            )
            del faol_testlar[user_id]


@bot.message_handler(func=lambda message: True)
def boshqa_xabarlar(message):
    bot.send_message(
        message.chat.id,
        "Iltimos, test boshlash uchun pastdagi fan tugmalaridan birini bosing 👇",
        reply_markup=fanlar_klaviaturasi()
    )


app = Flask(__name__)


@app.route("/")
def home():
    return "Bot 24/7 ishlayapti!"


def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    bot.polling(none_stop=True)
