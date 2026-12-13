import os
import threading
import requests
import telebot
from telebot import types
from flask import Flask

BOT_TOKEN = "9259867587:AAGs3G85M11IGQD99cuHro66IWrtvhMORNY"
GROQ_API_KEY = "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"

bot = telebot.TeleBot(BOT_TOKEN)
berilgan_savollar = {}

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
        "Salom! 👋 Quyidagi tugmalardan fanni tanlang (yoki istalgan boshqa fan nomini yozing).\n"
        "Men sizga har safar takrorlanmaydigan 10 ta yangi test tuzib beraman:",
        reply_markup=fanlar_klaviaturasi()
    )

@bot.message_handler(func=lambda message: True)
def generate_test(message):
    user_id = message.chat.id
    fan = message.text.strip()
    
    bot.send_message(user_id, f"⏳ {fan} fanidan 10 ta yangi test tuzilmoqda, biroz kuting...")

    if user_id not in berilgan_savollar:
        berilgan_savollar[user_id] = {}
    if fan not in berilgan_savollar[user_id]:
        berilgan_savollar[user_id][fan] = []

    oldingi = berilgan_savollar[user_id][fan][-30:]
    taqiq_matni = ""
    if oldingi:
        taqiq_matni = "Quyidagi oldin berilgan savollarni ASLO takrorlama, mutlaqo yangi savollar tuz:\n" + "\n".join(oldingi)

    baza = "https://api." + "groq.com"
    yul = "/openai/v1/" + "chat/completions"
    url = baza + yul

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    
    prompt = (
        f"{fan} fanidan maktab va abituriyentlar darajasida 10 ta turli xil test savoli tuz. "
        "Har bir savol 1 dan 10 gacha raqamlansin, 4 ta variant (A, B, C, D) bo'lsin. "
        "Barcha 10 ta savoldan keyin eng oxirida '✅ To'g'ri javoblar:' sarlavhasi ostida 1-A, 2-C ko'rinishida javoblarni yoz. "
        f"Faqat o'zbek tilida yoz.\n{taqiq_matni}"
    )

    data = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.8
    }

    try:
        response = requests.post(url, headers=headers, json=data, timeout=30)
        result = response.json()

        if "choices" in result:
            javob = result["choices"][0]["message"]["content"]
            
            for qator in javob.split("\n"):
                if qator.strip()[:2] in ["1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.", "10"]:
                    berilgan_savollar[user_id][fan].append(qator.strip())

            if len(javob) > 4000:
                for i in range(0, len(javob), 4000):
                    bot.send_message(user_id, javob[i:i+4000])
            else:
                bot.send_message(user_id, javob)
        else:
            bot.send_message(user_id, f"Groq xatosi: {result}")

    except Exception as e:
        bot.send_message(user_id, f"Ulanishda xato: {e}")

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
