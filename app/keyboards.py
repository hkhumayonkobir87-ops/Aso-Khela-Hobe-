from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 Buy Number"), KeyboardButton(text="💳 Deposit")],
            [KeyboardButton(text="💰 My Balance"), KeyboardButton(text="📜 Number History")],
            [KeyboardButton(text="🧾 Transaction History"), KeyboardButton(text="📁 Get File")],
            [KeyboardButton(text="🎧 Support")],
        ], resize_keyboard=True
    )

def inline(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
        for row in rows
    ])

def admin_menu():
    return inline([
        [("➕ Add Service", "adm:add_service"), ("📦 Add Stock", "adm:add_stock")],
        [("💳 Payment Methods", "adm:payments"), ("➕ Add Payment", "adm:add_payment")],
        [("⏳ Pending Deposits", "adm:deposits"), ("📦 Orders", "adm:orders")],
        [("👥 Users", "adm:users"), ("📢 Broadcast", "adm:broadcast")],
        [("🔙 Close", "adm:close")],
    ])
