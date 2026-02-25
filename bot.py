from google import genai
from PIL import Image
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes
import re
import os

# ====== КЛЮЧИ ======
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

client = genai.Client(api_key=GEMINI_API_KEY)


# ===== ВСТАВКА СЛОВА В ПРОПУСК (без HTML) =====
def insert_word_into_sentence(text):
    answer_match = re.search(r"Правильный ответ:\s*(.+)", text)
    if not answer_match:
        return text
    answer = answer_match.group(1).strip()

    if "___" in text:
        text = text.replace("___", f"👉 {answer} 👈", 1)
    elif "..." in text:
        text = text.replace("...", f"👉 {answer} 👈", 1)

    text = re.sub(
        r"(Правильный ответ:\s*)(.+)",
        lambda m: f"{m.group(1)}👉 {answer} 👈",
        text
    )
    return text


# ===== СТИЛЬ ПИСЬМА (с эмодзи) =====
def format_letter_style(text):
    text = re.sub(
        r"(Liebe[r]? .+?,)",
        r"👋 Anrede:\n\1",
        text
    )
    text = re.sub(
        r"(Herzliche Grüße|Viele Grüße|Mit freundlichen Grüßen)",
        r"\n🤝 Grußformel:\n\1",
        text
    )
    if "Anrede:" in text or "Grußformel:" in text:
        text = "✉️ Письмо\n\n" + text
    return text


# ===== КРАСИВОЕ ОФОРМЛЕНИЕ =====
def beautify_text(text, index):
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*", "", text)
    text = text.replace('"', '')

    text = insert_word_into_sentence(text)

    text = text.replace("Правильный ответ:", "✅ Правильный ответ:")
    text = text.replace("Объяснение:", "🧠 Объяснение:")
    text = text.replace("Предложение", "📌 Предложение:")

    text = format_letter_style(text)

    card = (
        "━━━━━━━━━━━━━━━━━━\n"
        f"📘 ЗАДАНИЕ {index}\n\n"
        f"{text}\n"
        "━━━━━━━━━━━━━━━━━━"
    )
    return card


# ===== БЕЗОПАСНАЯ ОТПРАВКА =====
async def send_safe_message(update, text):
    max_len = 4000
    start = 0
    while start < len(text):
        await update.message.reply_text(text[start:start + max_len])
        start += max_len


# ===== ОБРАБОТКА ФОТО =====
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        await update.message.reply_text(
            "🕒 Обрабатываю задания... Это может занять до 1 минуты."
        )

        photo = await update.message.photo[-1].get_file()
        file_path = "image.jpg"
        await photo.download_to_drive(file_path)

        image = Image.open(file_path)

        # ======== ПРОМПТ ДЛЯ МОДЕЛИ =========
        prompt_text = (
            "Ты преподаватель немецкого языка A1-B1.\n"
            "Раздели задания по номерам так, как они на фото.\n"
            "Для каждого задания выдай:\n"
            "Предложение с пропуском\n"
            "Правильный ответ: слово\n"
            "Объяснение: на русском языке, простыми словами, почему этот ответ верный\n"
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[image, prompt_text]
        )

        # Разделяем текст на задания
        tasks_raw = response.text.split("\n")
        tasks = []
        current_task = ""
        for line in tasks_raw:
            if re.match(r"^\s*Задание\s*\d+", line):
                if current_task.strip():
                    tasks.append(current_task.strip())
                    current_task = ""
            current_task += line + "\n"
        if current_task.strip():
            tasks.append(current_task.strip())

        # Отправляем каждое задание
        for index, task in enumerate(tasks, start=1):
            beautified = beautify_text(task, index)
            await send_safe_message(update, beautified)

    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {e}")


# ===== ЗАПУСК =====
app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

print("Бот запущен 🚀")
app.run_polling()