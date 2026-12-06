import os
import json
import asyncio
import logging
from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, Message
from pytgcalls import PyTgCalls
from pytgcalls.types import MediaStream

logging.basicConfig(level=logging.INFO)

# ---------- Environment Variables (Render में सेट करें) ----------
API_ID = int(os.environ.get("API_ID"))
API_HASH = os.environ.get("API_HASH")
BOT_TOKEN = os.environ.get("BOT_TOKEN")
SESSION_STRING = os.environ.get("SESSION_STRING")

# ---------- Clients ----------
bot = Client("my_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)
user = Client("my_user", api_id=API_ID, api_hash=API_HASH, session_string=SESSION_STRING, in_memory=True)
call_py = PyTgCalls(user)

# ---------- Simple Local Storage ----------
DATA_FILE = "data.json"
RECORDINGS_DIR = "recordings"
os.makedirs(RECORDINGS_DIR, exist_ok=True)

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {"recordings": [], "group_id": None, "current_index": 0, "is_playing": False}

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f)

# ---------- Helper: Next Song / Loop ----------
async def play_next(chat_id):
    data = load_data()
    if not data["recordings"]:
        return
    if data["current_index"] >= len(data["recordings"]):
        data["current_index"] = 0  # Loop back to first
    file_path = data["recordings"][data["current_index"]]
    data["current_index"] += 1
    data["is_playing"] = True
    save_data(data)
    try:
        await call_py.play(chat_id, MediaStream(file_path))
        logging.info(f"Playing: {file_path}")
    except Exception as e:
        logging.error(f"Error playing {file_path}: {e}")

# ---------- Bot Handlers ----------
@bot.on_message(filters.command("start") & filters.private)
async def start_handler(client, message: Message):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎙️ Upload Recording", callback_data="upload")],
        [InlineKeyboardButton("🆔 Send Group ID", callback_data="set_group")]
    ])
    await message.reply_text(
        "**नमस्ते!**\n\n"
        "1. पहले रिकॉर्डिंग्स अपलोड करें।\n"
        "2. फिर Group ID भेजें।\n"
        "3. बॉट उस ग्रुप के Voice Chat में रिकॉर्डिंग्स चलाएगा।",
        reply_markup=keyboard
    )

@bot.on_callback_query()
async def callback_handler(client, query: CallbackQuery):
    if query.data == "upload":
        await query.message.reply_text("कृपया एक Voice Message या Audio File भेजें।")
        await query.answer()
    elif query.data == "set_group":
        await query.message.reply_text("कृपया ग्रुप का ID या Username भेजें (जैसे `-1001234567890` या `@mygroup`)।")
        await query.answer()

@bot.on_message((filters.voice | filters.audio) & filters.private)
async def receive_recording(client, message: Message):
    data = load_data()
    file_path = await message.download(file_name=os.path.join(RECORDINGS_DIR, f"{message.id}.ogg"))
    data["recordings"].append(file_path)
    save_data(data)
    await message.reply_text(f"✅ रिकॉर्डिंग सेव हो गई। कुल रिकॉर्डिंग्स: {len(data['recordings'])}")

@bot.on_message(filters.text & filters.private & ~filters.command("start"))
async def receive_group_id(client, message: Message):
    text = message.text.strip()
    if text.startswith("-") or text.startswith("@"):
        data = load_data()
        data["group_id"] = text
        data["current_index"] = 0
        data["is_playing"] = False
        save_data(data)
        await message.reply_text(f"✅ Group ID सेट हो गया: `{text}`\nअब बॉट Voice Chat शुरू करेगा।")
        # Start streaming automatically
        asyncio.create_task(start_streaming())
    else:
        await message.reply_text("❌ अमान्य Group ID। कृपया `-100...` या `@username` भेजें।")

# ---------- Userbot: Join Voice Chat & Stream ----------
async def start_streaming():
    data = load_data()
    chat_id = data["group_id"]
    if not chat_id:
        return
    try:
        await call_py.start(chat_id)
        logging.info(f"Joined voice chat: {chat_id}")
    except Exception as e:
        logging.error(f"Join error: {e}")
        return
    await play_next(chat_id)

# ---------- Auto-play next when stream ends ----------
@call_py.on_stream_end()
async def stream_end_handler(client, update):
    chat_id = update.chat_id
    data = load_data()
    if data["is_playing"]:
        await play_next(chat_id)

# ---------- Run Both Clients ----------
async def main():
    await bot.start()
    await user.start()
    await call_py.start()
    print("✅ Bot और Userbot दोनों चालू हैं।")
    await asyncio.Event().wait()  # Run forever

if __name__ == "__main__":
    asyncio.run(main())
