import os
import re
import json
import threading
import requests
import telebot
from telebot import types
from flask import Flask

BOT_TOKEN = "9259867587:AAGs3G85M11IGQD99cuHro66IWrtvhMORNY"
GROQ_API_KEY = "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"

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

    baza = "https://api." + "groq.com"
    yul = "/openai/v1/" + "chat/completions"
    url = baza + yul

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    
    prompt = (
        f"{fan} fanidan o'zbek tilida 10 ta qisqa va aniq test savoli tuz. "
        "Javobni FAQAT quyidagi JSON ko'rinishida yoz (boshqa izoh yozma):\n"
        '{"savollar": [{"savol": "Savol?", "variantlar": ["A", "B", "C", "D"], "togri_index": 0}]}\n'
        "Savol 200 belgidan, variantlar 80 belgidan oshmasin. togri_index 0 dan 3 gacha son bo'lsin.\n"
        f"{taqiq_matni}"
    )

    data = {
        "model": "openai/gpt-oss-20b",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7
    }

    try:
        response = requests.post(url, headers=headers, json=data, timeout=35)
        result = response.json()

        if "choices" in result:
            matn = result["choices"][0]["message"]["content"]
            
            # Matn ichidan JSON qismini xatosiz ajratib olish
            moslik = re.search(r'\{.*\}', matn, re.DOTALL)
            if not moslik:
                bot.send_message(user_id, "Savol tuzishda xatolik bo'ldi, tugmani qayta bosing.")
                return
                
            malumot = json.loads(moslik.group(0))
            savollar = malumot.get("savollar", [])[:10]

            if not savollar:
                bot.send_message(user_id, "Savol tuzishda xatolik bo'ldi, tugmani qayta bosing.")
                return

            faol_testlar[user_id] = {
                "fan": fan,
                "jami": len(savollar),
                "yechilgan": 0,
                "togri": 0,
                "poll_javoblar": {}
            }

            for idx, item in enumerate(savollar, start=1):
                savol_matni = f"{idx}/{len(savollar)}. {item['savol']}"[:295]
                variantlar = [str(v)[:95] for v in item["variantlar"][:4]]
                togri_id = int(item["togri_index"])

                berilgan_savollar[user_id][fan].append(item["savol"])

                msg = bot.send_poll(
                    chat_id=user_id,
                    question=savol_matni,
                    options=variantlar,
                    type="quiz",
                    correct_option_id=togri_id,
                    is_anonymous=False
                )
                faol_testlar[user_id]["poll_javoblar"][msg.poll.id] = togri_id
        else:
            bot.send_message(user_id, f"AI xatosi: {result}")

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
    threading.Thread(target=run_web).start()
    bot.polling(none_stop=True)
