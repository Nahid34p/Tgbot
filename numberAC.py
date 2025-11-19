import os
import json
import re
import shutil # <--- নতুন ইম্পোর্ট
# The following imports were either unused or handled by telegram.ext, 
# but kept as they were in the original structure.
import time
import requests
import threading
from datetime import datetime

# IMPORTANT: Necessary import for handling NetworkError in the main() function
from telegram.error import NetworkError 
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Updater,
    CommandHandler,
    MessageHandler,
    Filters,
    CallbackQueryHandler
)

# ========================
# GLOBAL CONFIGURATION & VARIABLES
# ========================
BOT_TOKEN = "8414853696:AAHEySjxq9w5dmRBWsFbiYYshQ75lERm3XI"
ADMIN_ID = 6603714501
DB_FILE = "bot_db.json"
GROUP_ID = -1002745826680  # আপনার গ্রুপের আইডি

# Global variables loaded from DB
users = {}
numbers_folder = {}
admins = [ADMIN_ID]  # Main Admin সবসময় থাকবে

error_shown = False  # Global flag (currently unused in the provided logic)
UPLOAD_BASE = "uploads"  # folder base dir
os.makedirs(UPLOAD_BASE, exist_ok=True)


# ========================
# DATABASE FUNCTIONS
# ========================
def save_db():
    """Saves the current state of users, numbers_folder, and admins to the JSON file."""
    # Declare globals to ensure we are modifying the module-level variables
    global users, numbers_folder, admins
    
    data = {
        "users": users,
        "numbers_folder": numbers_folder,
        "admins": admins
    }
    
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except IOError as e:
        print(f"❌ Error saving database: {e}")


def load_db():
    """Loads data from the JSON file into global variables."""
    # Declare globals to ensure we are modifying the module-level variables
    global users, numbers_folder, admins
    
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                
                # Use .update() for dicts and list slicing [:] for lists
                users.update(data.get("users", {}))
                numbers_folder.update(data.get("numbers_folder", {}))
                admins[:] = data.get("admins", [ADMIN_ID])
        
        except (IOError, json.JSONDecodeError) as e:
            print(f"❌ Error loading/decoding database file: {e}. Starting with default values.")
            # Fallback to defaults (already set at global scope, but resetting ensures clean slate)
            users.clear()
            numbers_folder.clear()
            admins[:] = [ADMIN_ID]
    # No else needed; global defaults are used if DB_FILE doesn't exist.


# Execute DB load at startup
load_db()


# ========================
# NUMBER HELPERS (Queue Management)
# ========================
def pop_number_from_folder(folder):
    """Pops the first number from the specified folder's list."""
    lst = numbers_folder.get(folder)
    if lst and len(lst) > 0:
        num = lst.pop(0)
        save_db()
        return num
    return None


def pop_any_number(preferred_folder=None):
    """Pops a number, prioritizing the preferred folder, then any available folder."""
    # NOTE: This function is currently UNUSED in the bot's logic, but kept for completeness.
    if preferred_folder:
        n = pop_number_from_folder(preferred_folder)
        if n:
            return n
    
    # Try popping from any folder if preferred is not available or not set
    for f, lst in numbers_folder.items():
        if lst:
            num = lst.pop(0)
            save_db()
            return num
    return None


# ========================
# GROUP MESSAGE HANDLER
# ========================
def bot_only_group_message_handler(update, context):
    """Handles messages in the configured group to extract numbers and forward OTP."""
    msg_text = update.message.text
    if not msg_text:
        return

    # গ্রুপ মেসেজ থেকে 10-15 digit বা অক্ষর মিশ্রিত নাম্বার বের করা
    number_matches = re.findall(r"\b[\dA-Z]{10,15}\b", msg_text)
    if not number_matches:
        return

    found_user = False  # Flag to track if the number was matched to a user

    # Message format করা
    lines = msg_text.split("\n")
    formatted = "<b>📥 Full Message:</b>\n\n"
    for line in lines:
        if ":" in line:
            key, value = line.split(":", 1)
            formatted += f" <b>{key.strip()}:</b> <code>{value.strip()}</code>\n"
        else:
            formatted += f"{line}\n"

    # User list এ যেই uid এর সাথে শেষের 5টি নাম্বার match করবে তাকে পাঠানো
    for uid, info in users.items():
        user_number = info.get("number")
        if not user_number or len(user_number) < 5:
            continue

        # ইউজারের শেষ ৫টি নাম্বার
        user_session = user_number[-5:]

        for raw_number in number_matches:
            # মেসেজের নাম্বার থেকে শুধু ডিজিট আলাদা করা
            digits_only = "".join(re.findall(r"\d", raw_number))

            # শেষের ৫টি সংখ্যা মিলছে কি না চেক করা
            if user_session in digits_only:
                try:
                    context.bot.send_message(
                        chat_id=int(uid),
                        text=formatted,
                        parse_mode="HTML"
                    )
                    print(f"✅ OTP sent to user {uid} for number {raw_number}")
                    found_user = True
                except Exception as e:
                    print(f"❌ Failed to send OTP to {uid}: {e}")
                break  # একবার পাঠানো হলে break

    if not found_user:
        print("⚠️ No matching user found for numbers:", number_matches)


# ========================
# USER COMMANDS
# ========================
def start(update, context):
    """Handles the /start command."""
    user_id = str(update.effective_user.id)
    user_name = update.effective_user.full_name
    
    # Initialize user if new, update name if existing
    users.setdefault(user_id, {"number": None, "name": user_name, "folder": None})
    users[user_id]["name"] = user_name
        
    save_db()

    bot_username = context.bot.username
    share_text = "Check out this bot! 🚀"
    # Referral URL for sharing
    share_url = f"https://t.me/share/url?url=https://t.me/{bot_username}?start={user_id}&text=Join%20using%20my%20referral%20link"

    keyboard = [[InlineKeyboardButton("🔗 Share Referral Link", url=share_url)]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    update.message.reply_text(
        f"👋 Welcome! {user_name}\nUser ID: <code>{user_id}</code>\n\n"
        "👉 Use /new to get a new number",
        parse_mode="HTML",
        reply_markup=reply_markup
    )


def new_number(update, context):
    """Handles the /new command to show available folders."""
    available_folders = [f for f, lst in numbers_folder.items() if lst and len(lst) > 0]
    
    if not available_folders:
        update.message.reply_text("⚠️ No numbers available. Try again later.")
        return
        
    keyboard = [[InlineKeyboardButton(f"{f} ({len(numbers_folder[f])})", callback_data=f"folder:{f}")] for f in available_folders]
    reply_markup = InlineKeyboardMarkup(keyboard)
    update.message.reply_text("🌍 Choose The country:", reply_markup=reply_markup)


def available(update, context):
    """Handles the /available command to list numbers in folders."""
    text = "📂 <b>Available Numbers in Folders:</b>\n\n"
    
    if not numbers_folder:
        text += "No folders found."
    else:
        for folder, nums in numbers_folder.items():
            count = len(nums)
            text += f"<code>{folder}</code>: {count} number(s)\n"
            
    # Corrected: parse_mode must be passed to reply_text, not left dangling
    update.message.reply_text(text, parse_mode="HTML")


# ========================
# ADMIN COMMANDS (Management)
# ========================
def list_admins(update, context):
    """Handles the /admins command to list current administrators."""
    if update.message.from_user.id not in admins:
        update.message.reply_text("⚠️ শুধু অ্যাডমিনরা এই কমান্ড ব্যবহার করতে পারবে।")
        return
    
    text = "👑 <b>Admins List:</b>\n\n"
    for uid in admins:
        info = users.get(str(uid), {})
        name = info.get("name", "Unknown")
        
        if uid == ADMIN_ID:
            text += f"⭐ <b>Main Admin</b> → <code>{uid}</code> | {name}\n"
        else:
            text += f"🔹 <code>{uid}</code> | {name}\n"
    
    update.message.reply_text(text, parse_mode="HTML")


def remove_admin(update, context):
    """Handles the /radmin command to remove an administrator."""
    # Use global for admins list
    global admins
    
    if update.message.from_user.id != ADMIN_ID:
        update.message.reply_text("⚠️ শুধু Main Admin এই কমান্ড ব্যবহার করতে পারবে।")
        return
    if not context.args:
        update.message.reply_text("⚠️ ব্যবহার: <code>/radmin user_id</code>", parse_mode="HTML")
        return
    
    try:
        uid = int(context.args[0])
    except ValueError:
        update.message.reply_text("❌ সঠিক UID দিন।")
        return
    
    if uid == ADMIN_ID:
        update.message.reply_text("❌ Main Admin কে রিমুভ করা যাবে না।")
        return
    
    if uid not in admins:
        update.message.reply_text("ℹ️ এই ইউজার অ্যাডমিন না।")
        return
    
    admins.remove(uid)
    save_db()
    update.message.reply_text(f"✅ <code>{uid}</code> কে অ্যাডমিন থেকে রিমুভ করা হলো।", parse_mode="HTML")


def add_admin(update, context):
    """Handles the /admin command to add a new administrator."""
    # Use global for admins list
    global admins
    
    if update.message.from_user.id != ADMIN_ID:
        update.message.reply_text("⚠️ শুধু Main Admin এই কমান্ড ব্যবহার করতে পারবে।")
        return
    if not context.args:
        update.message.reply_text("⚠️ ব্যবহার: <code>/admin user_id</code>", parse_mode="HTML")
        return
    
    try:
        uid = int(context.args[0])
    except ValueError:
        update.message.reply_text("❌ সঠিক UID দিন।")
        return
    
    if uid in admins:
        update.message.reply_text("ℹ️ এই ইউজার আগেই অ্যাডমিন।")
        return
    
    admins.append(uid)
    save_db()
    update.message.reply_text(f"✅ <code>{uid}</code> এখন অ্যাডমিন।", parse_mode="HTML")


def sms(update, context):
    """Handles the /sms command for mass messaging all users, preserving format."""
    if update.message.from_user.id not in admins:
        return

    # যদি অ্যাডমিন কোনো মেসেজে রিপ্লাই না দেয়
    if not update.message.reply_to_message:
        update.message.reply_text("⚠️ ব্যবহার:\n/sms কমান্ড দিন এবং যেই মেসেজ পাঠাতে চান, সেটায় রিপ্লাই করুন।")
        return

    # রিপ্লাই করা মেসেজটা নেয়া
    msg = update.message.reply_to_message.text or ""
    if not msg:
        update.message.reply_text("⚠️ এই মেসেজে কোনো টেক্সট পাওয়া যায়নি।")
        return

    sent = 0
    for uid in list(users.keys()):
        try:
            context.bot.send_message(
                chat_id=int(uid),
                text=msg,
                parse_mode="HTML"  # HTML ফরম্যাটিং থাকলে ঠিকভাবে যাবে
            )
            sent += 1
        except Exception as e:
            print(f"Failed to send to {uid}: {e}")
    
    update.message.reply_text(f"✅ মেসেজ পাঠানো হয়েছে {sent} জন ইউজারকে।")


def allusers(update, context):
    """Handles the /allusers command to list all users."""
    if update.message.from_user.id not in admins:
        return
        
    user_count = len(users)
    text = f"📊  💁‍♀️ <b>Total Users: {user_count}</b>\n\n"
    
    for uid, info in users.items():
        name = info.get('name', 'Unknown')
        # Display UID and name
        text += f"<code>{uid}</code> | Name: {name}\n"
        
    update.message.reply_text(text, parse_mode='HTML')


def remove_numbers(update, context):
    """Handles the /remove_numbers command to clear all numbers from all folders."""
    # Use global for numbers_folder
    global numbers_folder
    
    if update.message.from_user.id not in admins:
        return
        
    try:
        total = 0
        # Iterate over a copy of keys, as the dictionary content is being modified
        for f in list(numbers_folder.keys()):
            total += len(numbers_folder[f])
            numbers_folder[f] = [] # Clear the list for each folder
        
        save_db()
        update.message.reply_text(f"✅ All numbers removed. (<b>{total}</b> removed)", parse_mode="HTML")
    except Exception as e:
        print(f"Error removing numbers: {e}")
        update.message.reply_text("❌ Please Try Again. (Error occurred)")


def clear_folder(update, context):
    """
    Handles the /clear_folder command to remove a folder, its numbers from the DB,
    and all associated files from the disk. This replaces the requested /remove (file name)
    as the bot's current structure tracks numbers by folder, not file.
    """
    # Only Main Admin is allowed to perform this file-system action
    if update.message.from_user.id != ADMIN_ID:
        update.message.reply_text("⚠️ শুধু Main Admin এই কমান্ড ব্যবহার করতে পারবে।")
        return
        
    if not context.args:
        update.message.reply_text("⚠️ ব্যবহার: <code>/clear_folder folder_name</code>", parse_mode="HTML")
        return
        
    folder_name = context.args[0].strip()
    
    if folder_name not in numbers_folder:
        update.message.reply_text(f"❌ Folder '<b>{folder_name}</b>' not found in DB.", parse_mode="HTML")
        return
        
    # --- 1. Clear Numbers from DB ---
    total_removed = len(numbers_folder[folder_name])
    del numbers_folder[folder_name] # Remove the folder key entirely from the dictionary
    save_db()
    
    # --- 2. Remove files from Disk ---
    folder_path = os.path.join(UPLOAD_BASE, folder_name)
    files_removed = 0
    
    if os.path.exists(folder_path):
        try:
            # shutil.rmtree removes the directory and all its contents
            shutil.rmtree(folder_path) 
            files_removed = "All files (and the folder)"
        except Exception as e:
            print(f"❌ Failed to delete folder {folder_path}: {e}")
            files_removed = f"Error deleting files: {e}"
    else:
        files_removed = "No folder found on disk."
        
    update.message.reply_text(
        f"✅ Folder '<b>{folder_name}</b>' successfully removed.\n\n"
        f"🗑️ Numbers Removed from Queue: <b>{total_removed}</b>\n"
        f"📁 Files Removed from Disk: <b>{files_removed}</b>",
        parse_mode="HTML"
    )


# ========================
# ADMIN UPLOAD COMMANDS (Nahid Hasan)
# ========================
def uploads_command(update, context):
    """Starts the number upload process by asking for the folder name."""
    if update.message.from_user.id != ADMIN_ID:
        return
        
    # Clear previous state and set new state
    context.user_data.pop('awaiting_upload_file', None)
    context.user_data['awaiting_upload_folder'] = True
    
    update.message.reply_text("📂 Send folder name (plain text). Example: myfolder")


def folder_name_handler(update, context):
    """Handles the received folder name for number upload."""
    # Use global for numbers_folder
    global numbers_folder
    
    user_id = update.message.from_user.id
    if user_id != ADMIN_ID:
        return
        
    # Check for the correct state
    if not context.user_data.get('awaiting_upload_folder'):
        return
        
    folder_name = update.message.text.strip()
    if not folder_name:
        update.message.reply_text("⚠️ Folder name cannot be empty. Send again.")
        return
        
    # Sanitize folder name
    folder_name = folder_name.replace("/", "_").replace("\\", "_")
    folder_path = os.path.join(UPLOAD_BASE, folder_name)
    os.makedirs(folder_path, exist_ok=True)
    
    if folder_name not in numbers_folder:
        numbers_folder[folder_name] = []
        save_db()
        
    context.user_data['current_upload_folder'] = folder_name
    context.user_data['awaiting_upload_folder'] = False
    context.user_data['awaiting_upload_file'] = True
    
    update.message.reply_text(
        f"✅ Folder '<b>{folder_name}</b>' ready. Now send your <b>.txt file</b> to upload numbers into this folder.",
        parse_mode="HTML"
    )


def upload_file_handler(update, context):
    """Handles the .txt file containing the numbers for upload."""
    # Use global for numbers_folder
    global numbers_folder
    
    user_id = update.message.from_user.id
    if user_id != ADMIN_ID:
        return
        
    if not context.user_data.get('awaiting_upload_file'):
        return
        
    doc = update.message.document
    if not doc or not doc.file_name.lower().endswith(".txt"):
        update.message.reply_text("⚠️ Please send a <b>.txt file</b> only.", parse_mode="HTML")
        return
        
    folder_name = context.user_data.get('current_upload_folder')
    if not folder_name:
        update.message.reply_text("⚠️ No folder found. Send <code>/uploads</code> first.", parse_mode="HTML")
        context.user_data.pop('awaiting_upload_file', None)
        return

    folder_path = os.path.join(UPLOAD_BASE, folder_name)
    local_path = os.path.join(folder_path, doc.file_name)
    
    try:
        # Download the file
        file = context.bot.get_file(doc.file_id)
        file.download(local_path)
    except Exception as e:
        update.message.reply_text(f"❌ File download failed: {e}")
        return

    added = 0
    # Read and process the file
    with open(local_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            num = line.strip()
            # Basic validation for 10-15 digit number check
            if re.fullmatch(r"\d{10,15}", num):
                # Ensure the number is not already in the folder
                if num not in numbers_folder.get(folder_name, []):
                    # Use setdefault to ensure the folder list exists before appending
                    numbers_folder.setdefault(folder_name, []).append(num)
                    added += 1
            
    save_db()
    
    # Reset state
    context.user_data.pop('awaiting_upload_file', None)
    context.user_data.pop('current_upload_folder', None)
    
    update.message.reply_text(
        f"✅ <b>{added}</b> numbers uploaded to folder '<b>{folder_name}</b>'.\nFile saved as: <code>{doc.file_name}</code>",
        parse_mode="HTML"
    )


# ========================
# BUTTON HANDLER (CallbackQueryHandler)
# ========================
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

def button_handler(update, context):
    """Handles all inline button presses (Callback Queries)."""
    global users
    
    query = update.callback_query
    query.answer()  # Always answer the query to dismiss the loading indicator
    
    data = query.data
    from_id = str(query.from_user.id)
    
    # Ensure user data exists for the current user, or create it
    user = users.setdefault(from_id, {"number": None, "name": query.from_user.full_name, "folder": None})

    if data.startswith("folder:"):
        # Folder selection and number assignment
        folder_name = data.split(":", 1)[1]
        
        if folder_name not in numbers_folder or len(numbers_folder[folder_name]) == 0:
            query.edit_message_text("⚠️ No numbers available in this folder.")
            return
            
        number = pop_number_from_folder(folder_name)
        
        if not number:
            query.edit_message_text("⚠️ No numbers available in this folder.")
            return
            
        user["number"] = number
        user["folder"] = folder_name
        save_db()
        
        keyboard = [
            [
                InlineKeyboardButton("🔄 Change Number", callback_data="change_number"),
                InlineKeyboardButton("📢 OTP Group ", url="https://t.me/otp_group_ns") 
            ],
            [InlineKeyboardButton("⬅ Back to Folders", callback_data="back_to_folders")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        query.edit_message_text(
            f"📱𝐍𝐞𝐰 𝐍𝐮𝐦𝐛𝐞𝐫 ➠ <code>+{number}</code>\n"
            f"<blockquote>🔄If you don't get the code for this number here, check it by clicking on the OTP Group Button given below</blockquote>",
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
        return

    if data == "back_to_folders":
        # Shows the folder list again
        available_folders = [f for f, lst in numbers_folder.items() if lst and len(lst) > 0]
        
        if not available_folders:
            query.edit_message_text("⚠️ No Country🌍 with numbers available.")
            return
            
        keyboard = [[InlineKeyboardButton(f"{f} ({len(numbers_folder[f])})", callback_data=f"folder:{f}")] for f in available_folders]
        reply_markup = InlineKeyboardMarkup(keyboard)
        query.edit_message_text("Choose The Country 🌏", reply_markup=reply_markup)
        return

    if data == "change_number":
        # Assigns a new number, prioritizing the last-used folder
        if not user or not user.get("number"):
            query.edit_message_text("⚠️ You don't have a number yet. Use /new.")
            return

        pref_folder = user.get("folder")
        new_number = None
        
        # 1. Try from preferred folder
        if pref_folder:
            new_number = pop_number_from_folder(pref_folder)
            
        # 2. Try from any other folder if none in preferred
        if not new_number:
            for f in list(numbers_folder.keys()): 
                new_number = pop_number_from_folder(f)
                if new_number:
                    user["folder"] = f
                    break
        
        if not new_number:
            query.edit_message_text("⚠️ No number available to change.")
            return
            
        user["number"] = new_number
        save_db()
        
        keyboard = [
            [
                InlineKeyboardButton("🔄 Change Number", callback_data="change_number"),
                InlineKeyboardButton("📢 OTP Group ", url="https://t.me/otp_group_ns")
            ],
            [InlineKeyboardButton("⬅ Back to Folders", callback_data="back_to_folders")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        query.edit_message_text(
            f"📱𝐍𝐞𝐰 𝐍𝐮𝐦𝐛𝐞𝐫 ➠ <code>+{new_number}</code>\n"
            f"<blockquote>🔄If you don't get the code for this number here, check it by clicking on the OTP Group Button given below</blockquote>",
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
        return


# ========================
# MAIN BOT INITIALIZATION
# ========================
def main():
    """Initializes and starts the bot."""
    # NetworkError is now correctly imported at the top.
    
    updater = Updater(BOT_TOKEN, use_context=True)
    dp = updater.dispatcher

    # --- USER COMMANDS ---
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("new", new_number))
    dp.add_handler(CommandHandler("available", available))

    # --- ADMIN COMMANDS (Management) ---
    # These are added here for proper command handling
    dp.add_handler(CommandHandler("admins", list_admins))
    dp.add_handler(CommandHandler("admin", add_admin))
    dp.add_handler(CommandHandler("radmin", remove_admin))
    
    # --- ADMIN COMMANDS (Utility) ---
    dp.add_handler(CommandHandler("uploads", uploads_command))
    dp.add_handler(CommandHandler("allusers", allusers))
    dp.add_handler(CommandHandler("remove_numbers", remove_numbers))
    dp.add_handler(CommandHandler("sms", sms))
    
    # --- NEW ADMIN COMMAND: /clear_folder ---
    dp.add_handler(CommandHandler("clear_folder", clear_folder))

    # --- GENERAL HANDLERS ---
    # Document/File Handler for the upload
    dp.add_handler(MessageHandler(Filters.document, upload_file_handler))
    # Text Handler for the folder name (only for ADMIN_ID)
    # Exclude Filters.command to only catch plain text
    dp.add_handler(MessageHandler(
        Filters.text & Filters.user(user_id=ADMIN_ID) & ~Filters.command, 
        folder_name_handler
    ))
    # Callback Query Handler for inline buttons
    dp.add_handler(CallbackQueryHandler(button_handler))

    # --- BOT-ONLY GROUP MESSAGE HANDLER ---
    # Only processes text messages sent to the specific GROUP_ID
    dp.add_handler(MessageHandler(
        Filters.text & Filters.chat(chat_id=GROUP_ID), 
        bot_only_group_message_handler
    ))

    # --- START BOT ---
    print("🤖 Bot started polling...")
    try:
        updater.start_polling()
    except NetworkError as e:
        # Catch specific Telegram network errors during polling start
        print(f"⚠️ Network error occurred during polling start: {e}")
        pass
    except Exception as e:
        print(f"❌ An unexpected error occurred: {e}")
        
    updater.idle()
    print("🤖 Bot shutting down.")


if __name__ == "__main__":
    main()