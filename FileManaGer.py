#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import logging
import sqlite3
import random
import string
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler, ContextTypes

# -------------------- CONFIG --------------------
BOT_TOKEN = "8991630682:AAEX-abaOB3E4QWxcNdqATNG0N_Lpp7X744"
ADMIN_IDS = [8193657082]  # Replace with your user ID(s)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# -------------------- DATABASE --------------------
DB_NAME = "file_sharing.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS channels
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT UNIQUE, username TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS files
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, file_id TEXT, file_name TEXT, uploaded_at TEXT)''')
    conn.commit()
    conn.close()

def add_channel(chat_id, username=None):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO channels (chat_id, username) VALUES (?, ?)", (str(chat_id), username))
    conn.commit()
    conn.close()

def remove_channel(chat_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM channels WHERE chat_id = ?", (str(chat_id),))
    conn.commit()
    conn.close()

def get_all_channels():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT chat_id, username FROM channels")
    rows = c.fetchall()
    conn.close()
    return rows

def add_file(code, file_id, file_name):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT INTO files (code, file_id, file_name, uploaded_at) VALUES (?, ?, ?, ?)",
              (code, file_id, file_name, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_file(code):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT file_id, file_name FROM files WHERE code = ?", (code,))
    row = c.fetchone()
    conn.close()
    return row

def delete_file(code):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM files WHERE code = ?", (code,))
    conn.commit()
    conn.close()

def list_files():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT code, file_name, uploaded_at FROM files ORDER BY uploaded_at DESC")
    rows = c.fetchall()
    conn.close()
    return rows

def generate_code(length=6):
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))

# -------------------- UTILITIES --------------------
def is_admin(user_id):
    return user_id in ADMIN_IDS

async def check_subscription(user_id, context: ContextTypes.DEFAULT_TYPE):
    channels = get_all_channels()
    if not channels:
        return True, []
    not_joined = []
    for chat_id, username in channels:
        try:
            member = await context.bot.get_chat_member(chat_id, user_id)
            if member.status not in ("member", "administrator", "creator"):
                not_joined.append((chat_id, username))
        except Exception as e:
            logger.warning(f"Could not check {chat_id}: {e}")
            not_joined.append((chat_id, username))
    return len(not_joined) == 0, not_joined

# -------------------- KEYBOARD --------------------
def get_admin_keyboard():
    buttons = [
        ["📤 Upload File", "➕ Add Channel"],
        ["➖ Remove Channel", "📋 List Channels"],
        ["🗑 Delete File", "📂 List Files"],
        ["🔙 Close Keyboard"]
    ]
    return ReplyKeyboardMarkup(buttons, resize_keyboard=True)

# -------------------- HANDLERS --------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    args = context.args
    if args:
        code = args[0].strip()
        file_data = get_file(code)
        if not file_data:
            await update.message.reply_text("❌ Invalid or expired link.")
            return
        file_id, file_name = file_data
        ok, not_joined = await check_subscription(user_id, context)
        if ok:
            await update.message.reply_document(document=file_id, filename=file_name, caption="✅ Here is your file!")
        else:
            buttons = []
            for chat_id, username in not_joined:
                if username:
                    link = f"https://t.me/{username.lstrip('@')}"
                else:
                    link = f"https://t.me/{chat_id}"
                buttons.append([InlineKeyboardButton(f"Join {username or chat_id}", url=link)])
            buttons.append([InlineKeyboardButton("🔄 Check Subscription", callback_data=f"check_{code}")])
            await update.message.reply_text(
                "⚠️ You need to join the following channel(s):\n" +
                "\n".join([f"• {username or chat_id}" for _, username in not_joined]),
                reply_markup=InlineKeyboardMarkup(buttons)
            )
    else:
        msg = "👋 Welcome to the File Sharing Bot!\nAdmin uploads files and shares links.\nUse the link provided by the admin to get files."
        if is_admin(user_id):
            msg += "\n\n🔑 Use /admin to open the admin control panel."
        await update.message.reply_text(msg)

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("⛔ You are not an admin.")
        return
    await update.message.reply_text("🔐 **Admin Panel**\nChoose an action from the keyboard below.", reply_markup=get_admin_keyboard())

async def callback_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("check_"):
        code = data.split("_")[1]
        user_id = query.from_user.id
        file_data = get_file(code)
        if not file_data:
            await query.edit_message_text("❌ File no longer available.")
            return
        file_id, file_name = file_data
        ok, not_joined = await check_subscription(user_id, context)
        if ok:
            await query.edit_message_text("✅ You are now subscribed! Sending file...")
            await context.bot.send_document(chat_id=user_id, document=file_id, filename=file_name)
        else:
            buttons = []
            for chat_id, username in not_joined:
                if username:
                    link = f"https://t.me/{username.lstrip('@')}"
                else:
                    link = f"https://t.me/{chat_id}"
                buttons.append([InlineKeyboardButton(f"Join {username or chat_id}", url=link)])
            buttons.append([InlineKeyboardButton("🔄 Check Subscription", callback_data=f"check_{code}")])
            await query.edit_message_text(
                "⚠️ Still not joined all required channels:\n" +
                "\n".join([f"• {username or chat_id}" for _, username in not_joined]),
                reply_markup=InlineKeyboardMarkup(buttons)
            )

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("⛔ Only admins can upload files.")
        return
    document = update.message.document
    if not document:
        await update.message.reply_text("Please send a document.")
        return
    file_id = document.file_id
    file_name = document.file_name or "file"
    code = generate_code()
    add_file(code, file_id, file_name)
    link = f"https://t.me/{context.bot.username}?start={code}"
    await update.message.reply_text(
        f"✅ File uploaded!\n📁 Name: {file_name}\n🔗 Link: {link}\n📌 Code: `{code}`\nShare this link with users."
    )

# ----- Command Functions (with usage if no args) -----
async def addchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /addchannel @channelusername or chat_id")
        return
    identifier = context.args[0].strip()
    try:
        chat = await context.bot.get_chat(identifier)
        chat_id = chat.id
        username = chat.username
        add_channel(chat_id, username)
        await update.message.reply_text(f"✅ Channel added: {username or chat_id} (ID: {chat_id})")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to add channel: {e}")

async def removechannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /removechannel @channelusername or chat_id")
        return
    identifier = context.args[0].strip()
    try:
        chat = await context.bot.get_chat(identifier)
        chat_id = chat.id
    except:
        chat_id = identifier
    remove_channel(chat_id)
    await update.message.reply_text(f"✅ Channel removed: {identifier}")

async def listchannels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    channels = get_all_channels()
    if not channels:
        await update.message.reply_text("No channels added.")
        return
    msg = "📋 **Current channels:**\n"
    for chat_id, username in channels:
        msg += f"• {username or chat_id} (ID: {chat_id})\n"
    await update.message.reply_text(msg)

async def deletefile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /deletefile <code>")
        return
    code = context.args[0].strip()
    if not get_file(code):
        await update.message.reply_text("❌ File not found.")
        return
    delete_file(code)
    await update.message.reply_text(f"✅ File with code `{code}` deleted.")

async def files(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    file_list = list_files()
    if not file_list:
        await update.message.reply_text("No files uploaded yet.")
        return
    msg = "📂 **Uploaded files:**\n"
    for code, name, uploaded in file_list:
        msg += f"• `{code}` - {name} (uploaded: {uploaded})\n"
    await update.message.reply_text(msg)

# -------------------- ADMIN BUTTON HANDLER --------------------
async def admin_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("⛔ You are not an admin.")
        return

    if text == "📤 Upload File":
        await update.message.reply_text("📤 Please send the document you want to upload.")
    elif text == "➕ Add Channel":
        await addchannel(update, context)
    elif text == "➖ Remove Channel":
        await removechannel(update, context)
    elif text == "📋 List Channels":
        await listchannels(update, context)
    elif text == "🗑 Delete File":
        await deletefile(update, context)
    elif text == "📂 List Files":
        await files(update, context)
    elif text == "🔙 Close Keyboard":
        await update.message.reply_text("Keyboard closed.", reply_markup=ReplyKeyboardMarkup([]))
    else:
        await update.message.reply_text("Unknown action.")

# -------------------- MAIN --------------------
def main():
    init_db()
    application = Application.builder().token(BOT_TOKEN).build()

    # Commands
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_panel))
    application.add_handler(CommandHandler("addchannel", addchannel))
    application.add_handler(CommandHandler("removechannel", removechannel))
    application.add_handler(CommandHandler("listchannels", listchannels))
    application.add_handler(CommandHandler("deletefile", deletefile))
    application.add_handler(CommandHandler("files", files))

    # Document upload
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Callback for subscription check
    application.add_handler(CallbackQueryHandler(callback_check, pattern="^check_"))

    # Admin button texts handler (for the reply keyboard)
    application.add_handler(MessageHandler(
        filters.Text(["📤 Upload File", "➕ Add Channel", "➖ Remove Channel", "📋 List Channels", "🗑 Delete File", "📂 List Files", "🔙 Close Keyboard"]) & filters.User(ADMIN_IDS),
        admin_button_handler
    ))

    print("Bot started...")
    application.run_polling()

if __name__ == "__main__":
    main()