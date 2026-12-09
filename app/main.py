import asyncio
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from .config import load_settings
from .db import Session, init_db
from .models import User, Service, Stock, PaymentMethod, Deposit, Order, Transaction
from .keyboards import main_menu, inline, admin_menu
from .states import AdminFlow, DepositFlow

cfg = load_settings()
bot = Bot(cfg.bot_token)
dp = Dispatcher()

def is_admin(uid: int) -> bool:
    return uid in cfg.admin_ids

def money(v):
    return f"{Decimal(v):,.2f} {cfg.currency}"

async def ensure_user(tg_user):
    async with Session() as s:
        user = await s.scalar(select(User).where(User.telegram_id == tg_user.id))
        if user is None:
            user = User(telegram_id=tg_user.id, username=tg_user.username or "",
                        full_name=tg_user.full_name or "")
            s.add(user)
        else:
            user.username = tg_user.username or ""
            user.full_name = tg_user.full_name or ""
        await s.commit()

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await ensure_user(message.from_user)
    await message.answer(
        f"স্বাগতম, {message.from_user.first_name}!\n\n"
        "🎮 Aso Khela Hobe — Premium Number Store\n"
        "নিচের মেনু থেকে প্রয়োজনীয় অপশন নির্বাচন করুন।",
        reply_markup=main_menu()
    )

@dp.message(Command("admin"))
async def admin_home(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return await message.answer("⛔ এই প্যানেল শুধু Admin-এর জন্য।")
    await state.clear()
    await message.answer("🛠 Admin Control Panel", reply_markup=admin_menu())

@dp.callback_query(F.data == "adm:close")
async def admin_close(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    await call.message.edit_text("Admin panel closed.")
    await call.answer()

@dp.message(F.text == "🛒 Buy Number")
async def buy_menu(message: Message):
    async with Session() as s:
        services = (await s.scalars(select(Service).where(Service.active == True).order_by(Service.name))).all()
        if not services:
            return await message.answer("এখনো কোনো সার্ভিস চালু নেই।")
        rows = []
        for svc in services:
            count = await s.scalar(select(func.count(Stock.id)).where(Stock.service_id == svc.id, Stock.status == "available"))
            rows.append([(f"{svc.name} — {money(svc.price)} (Stock: {count})", f"buy:{svc.id}")])
        await message.answer("কোন সার্ভিসের নম্বর নিতে চান?", reply_markup=inline(rows))

@dp.callback_query(F.data.startswith("buy:"))
async def buy_number(call: CallbackQuery):
    try:
        service_id = int(call.data.split(":")[1])
    except (ValueError, IndexError):
        return await call.answer("Invalid service", show_alert=True)
    async with Session() as s:
        async with s.begin():
            user = await s.scalar(select(User).where(User.telegram_id == call.from_user.id).with_for_update())
            service = await s.scalar(select(Service).where(Service.id == service_id, Service.active == True))
            if user is None or service is None:
                return await call.answer("সার্ভিস পাওয়া যায়নি।", show_alert=True)
            stock = await s.scalar(select(Stock).where(
                Stock.service_id == service_id, Stock.status == "available"
            ).order_by(Stock.id).with_for_update(skip_locked=True).limit(1))
            if stock is None:
                return await call.answer("দুঃখিত, এই সার্ভিসের Stock শেষ।", show_alert=True)
            price = Decimal(service.price)
            if Decimal(user.balance) < price:
                return await call.answer("পর্যাপ্ত Balance নেই। আগে Deposit করুন।", show_alert=True)
            user.balance = Decimal(user.balance) - price
            stock.status = "sold"
            stock.sold_at = datetime.now(timezone.utc)
            order = Order(user_id=user.id, service_id=service.id, stock_id=stock.id,
                          price=price, delivered_item=stock.item)
            s.add(order)
            s.add(Transaction(user_id=user.id, kind="purchase", amount=-price,
                              note=f"Order #{order.id or 'new'} — {service.name}"))
    await call.message.answer(
        f"✅ Purchase successful!\n\nService: {service.name}\n"
        f"Your number/item:\n`{stock.item}`\n\nPaid: {money(price)}",
        parse_mode="Markdown"
    )
    await call.answer("সফলভাবে কেনা হয়েছে।")

@dp.message(F.text == "💰 My Balance")
async def balance(message: Message):
    async with Session() as s:
        user = await s.scalar(select(User).where(User.telegram_id == message.from_user.id))
        if user is None:
            return await message.answer("প্রথমে /start দিন।")
        await message.answer(f"💰 আপনার Balance: {money(user.balance)}")

@dp.message(F.text == "💳 Deposit")
async def deposit_menu(message: Message):
    async with Session() as s:
        methods = (await s.scalars(select(PaymentMethod).where(PaymentMethod.active == True))).all()
        if not methods:
            return await message.answer("এখনো কোনো Deposit Method যোগ করা হয়নি।")
        rows = [[(m.name, f"dep:{m.id}")] for m in methods]
        await message.answer("Payment Method নির্বাচন করুন:", reply_markup=inline(rows))

@dp.callback_query(F.data.startswith("dep:"))
async def deposit_method(call: CallbackQuery, state: FSMContext):
    method_id = int(call.data.split(":")[1])
    async with Session() as s:
        method = await s.scalar(select(PaymentMethod).where(PaymentMethod.id == method_id, PaymentMethod.active == True))
        if not method:
            return await call.answer("Method পাওয়া যায়নি।", show_alert=True)
        await state.update_data(method_id=method_id)
        await state.set_state(DepositFlow.amount)
        await call.message.answer(f"পেমেন্ট নির্দেশনা:\n{method.instructions}\n\nকত টাকা Deposit করবেন? শুধু Amount লিখুন।")
    await call.answer()

@dp.message(DepositFlow.amount)
async def deposit_amount(message: Message, state: FSMContext):
    try:
        amount = Decimal(message.text.strip())
        if amount <= 0 or amount > Decimal("1000000"):
            raise InvalidOperation
    except (InvalidOperation, AttributeError):
        return await message.answer("সঠিক Amount লিখুন।")
    await state.update_data(amount=str(amount))
    await state.set_state(DepositFlow.reference)
    await message.answer("এখন Transaction ID / Reference লিখুন।")

@dp.message(DepositFlow.reference)
async def deposit_reference(message: Message, state: FSMContext):
    data = await state.get_data()
    ref = (message.text or "").strip()
    if len(ref) < 4 or len(ref) > 200:
        return await message.answer("সঠিক Transaction ID / Reference লিখুন।")
    async with Session() as s:
        user = await s.scalar(select(User).where(User.telegram_id == message.from_user.id))
        dep = Deposit(user_id=user.id, method_id=int(data["method_id"]),
                      amount=Decimal(data["amount"]), reference=ref)
        s.add(dep)
        await s.commit()
        dep_id = dep.id
    await state.clear()
    await message.answer(f"✅ Deposit request জমা হয়েছে।\nRequest ID: #{dep_id}\nAdmin যাচাই করে Balance যোগ করবেন।", reply_markup=main_menu())
    for admin_id in cfg.admin_ids:
        await bot.send_message(admin_id,
            f"💳 নতুন Deposit Request #{dep_id}\nUser: {message.from_user.id}\n"
            f"Amount: {money(data['amount'])}\nReference: {ref}",
            reply_markup=inline([[("✅ Approve", f"depok:{dep_id}"), ("❌ Reject", f"depno:{dep_id}")]]))

async def process_deposit(call: CallbackQuery, approved: bool):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    dep_id = int(call.data.split(":")[1])
    async with Session() as s:
        async with s.begin():
            dep = await s.scalar(select(Deposit).where(Deposit.id == dep_id).with_for_update())
            if dep is None or dep.status != "pending":
                return await call.answer("Request আর Pending নেই।", show_alert=True)
            dep.status = "approved" if approved else "rejected"
            if approved:
                user = await s.scalar(select(User).where(User.id == dep.user_id).with_for_update())
                user.balance = Decimal(user.balance) + Decimal(dep.amount)
                s.add(Transaction(user_id=user.id, kind="deposit", amount=dep.amount,
                                  note=f"Deposit #{dep.id} approved"))
            telegram_id = await s.scalar(select(User.telegram_id).where(User.id == dep.user_id))
            amount = dep.amount
    await call.message.edit_reply_markup(reply_markup=None)
    await bot.send_message(telegram_id,
        f"✅ আপনার Deposit #{dep_id} Approved হয়েছে।" if approved
        else f"❌ আপনার Deposit #{dep_id} Rejected হয়েছে।")
    await call.answer("Updated")

@dp.callback_query(F.data.startswith("depok:"))
async def approve_deposit(call: CallbackQuery):
    await process_deposit(call, True)

@dp.callback_query(F.data.startswith("depno:"))
async def reject_deposit(call: CallbackQuery):
    await process_deposit(call, False)

@dp.message(F.text == "📜 Number History")
async def number_history(message: Message):
    async with Session() as s:
        user = await s.scalar(select(User).where(User.telegram_id == message.from_user.id))
        if not user:
            return await message.answer("প্রথমে /start দিন।")
        orders = (await s.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(15))).all()
        if not orders:
            return await message.answer("এখনো কোনো Number Purchase করেননি।")
        out = ["📜 আপনার সর্বশেষ Number History:"]
        for o in orders:
            out.append(f"#{o.id} | {money(o.price)} | {o.created_at:%Y-%m-%d}")
        await message.answer("\n".join(out))

@dp.message(F.text == "🧾 Transaction History")
async def transaction_history(message: Message):
    async with Session() as s:
        user = await s.scalar(select(User).where(User.telegram_id == message.from_user.id))
        txs = (await s.scalars(select(Transaction).where(Transaction.user_id == user.id).order_by(Transaction.id.desc()).limit(15))).all()
        if not txs:
            return await message.answer("কোনো Transaction নেই।")
        await message.answer("🧾 Transaction History:\n" + "\n".join(
            f"#{t.id} | {t.kind} | {money(t.amount)} | {t.note}" for t in txs))

@dp.message(F.text == "📁 Get File")
async def get_file(message: Message):
    await message.answer("Get File সেবা চালু করতে Admin-এর সাথে যোগাযোগ করুন।")

@dp.message(F.text == "🎧 Support")
async def support(message: Message):
    await message.answer(cfg.support_text)

# Admin: create service
@dp.callback_query(F.data == "adm:add_service")
async def add_service_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    await state.set_state(AdminFlow.service_name)
    await call.message.answer("নতুন Service-এর নাম লিখুন:")
    await call.answer()

@dp.message(AdminFlow.service_name)
async def add_service_name(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    name = (message.text or "").strip()
    if not name or len(name) > 100:
        return await message.answer("নাম ১-১০০ অক্ষরের মধ্যে লিখুন।")
    await state.update_data(service_name=name)
    await state.set_state(AdminFlow.service_price)
    await message.answer("Service-এর Price লিখুন (শুধু সংখ্যা):")

@dp.message(AdminFlow.service_price)
async def add_service_price(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        price = Decimal(message.text.strip())
        if price <= 0:
            raise InvalidOperation
    except Exception:
        return await message.answer("সঠিক Price লিখুন।")
    data = await state.get_data()
    async with Session() as s:
        s.add(Service(name=data["service_name"], price=price, active=True))
        try:
            await s.commit()
        except IntegrityError:
            await s.rollback()
            return await message.answer("এই Service আগে থেকেই আছে।")
    await state.clear()
    await message.answer(f"✅ Service '{data['service_name']}' যোগ হয়েছে।", reply_markup=admin_menu())

# Admin: add manual stock
@dp.callback_query(F.data == "adm:add_stock")
async def add_stock_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    async with Session() as s:
        services = (await s.scalars(select(Service).where(Service.active == True))).all()
        if not services:
            return await call.answer("আগে Service তৈরি করুন।", show_alert=True)
        rows = [[(x.name, f"stocksvc:{x.id}")] for x in services]
        await call.message.answer("কোন Service-এ Stock যোগ করবেন?", reply_markup=inline(rows))
    await call.answer()

@dp.callback_query(F.data.startswith("stocksvc:"))
async def choose_stock_service(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    sid = int(call.data.split(":")[1])
    await state.update_data(stock_service_id=sid)
    await state.set_state(AdminFlow.stock_items)
    await call.message.answer("প্রতি লাইনে একটি নম্বর/আইটেম লিখুন। একাধিক লাইন দেওয়া যাবে।")
    await call.answer()

@dp.message(AdminFlow.stock_items)
async def save_stock(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    items = [x.strip() for x in (message.text or "").splitlines() if x.strip()]
    if not items or len(items) > 500:
        return await message.answer("১-৫০০টি আইটেম প্রতি লাইনে একটি করে দিন।")
    data = await state.get_data()
    async with Session() as s:
        s.add_all([Stock(service_id=int(data["stock_service_id"]), item=x) for x in items])
        await s.commit()
    await state.clear()
    await message.answer(f"✅ {len(items)}টি Stock যোগ হয়েছে।", reply_markup=admin_menu())

# Admin: payment methods
@dp.callback_query(F.data == "adm:add_payment")
async def add_payment_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    await state.set_state(AdminFlow.payment_name)
    await call.message.answer("Payment Method-এর নাম লিখুন (যেমন bKash/Nagad/Binance):")
    await call.answer()

@dp.message(AdminFlow.payment_name)
async def payment_name(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    name = (message.text or "").strip()
    if not name or len(name) > 100:
        return await message.answer("সঠিক নাম লিখুন।")
    await state.update_data(payment_name=name)
    await state.set_state(AdminFlow.payment_instructions)
    await message.answer("Payment নির্দেশনা লিখুন। এখানে নম্বর/UID ও প্রয়োজনীয় শর্ত দিতে পারেন:")

@dp.message(AdminFlow.payment_instructions)
async def payment_instructions(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    async with Session() as s:
        s.add(PaymentMethod(name=data["payment_name"], instructions=(message.text or "")[:4000], active=True))
        await s.commit()
    await state.clear()
    await message.answer(f"✅ {data['payment_name']} Payment Method যোগ হয়েছে।", reply_markup=admin_menu())

@dp.callback_query(F.data == "adm:payments")
async def list_payments(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    async with Session() as s:
        methods = (await s.scalars(select(PaymentMethod).order_by(PaymentMethod.id))).all()
        text = "💳 Payment Methods:\n" + ("\n".join(f"#{m.id} {m.name} — {'Active' if m.active else 'Off'}" for m in methods) or "কোনো Method নেই")
    await call.message.answer(text)
    await call.answer()

@dp.callback_query(F.data == "adm:deposits")
async def pending_deposits(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    async with Session() as s:
        deps = (await s.scalars(select(Deposit).where(Deposit.status == "pending").order_by(Deposit.id))).all()
        if not deps:
            await call.message.answer("Pending Deposit নেই।")
        for d in deps:
            await call.message.answer(
                f"Deposit #{d.id}\nUser DB ID: {d.user_id}\nAmount: {money(d.amount)}\nRef: {d.reference}",
                reply_markup=inline([[("✅ Approve", f"depok:{d.id}"), ("❌ Reject", f"depno:{d.id}")]]))
    await call.answer()

@dp.callback_query(F.data == "adm:orders")
async def admin_orders(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    async with Session() as s:
        orders = (await s.scalars(select(Order).order_by(Order.id.desc()).limit(20))).all()
        msg = "📦 Recent Orders:\n" + ("\n".join(f"#{o.id} UserDB:{o.user_id} Service:{o.service_id} Price:{money(o.price)}" for o in orders) or "কোনো Order নেই।")
    await call.message.answer(msg)
    await call.answer()

@dp.callback_query(F.data == "adm:users")
async def admin_users(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    async with Session() as s:
        count = await s.scalar(select(func.count(User.id)))
        await call.message.answer(f"👥 মোট Registered Users: {count}")
    await call.answer()

@dp.callback_query(F.data == "adm:broadcast")
async def broadcast_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return await call.answer("Not allowed", show_alert=True)
    await state.set_state(AdminFlow.broadcast_text)
    await call.message.answer("সব User-কে পাঠানোর Message লিখুন:")
    await call.answer()

@dp.message(AdminFlow.broadcast_text)
async def broadcast_send(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    text = (message.text or "").strip()
    if not text:
        return await message.answer("খালি Message পাঠানো যাবে না।")
    async with Session() as s:
        ids = list((await s.scalars(select(User.telegram_id))).all())
    ok = 0
    for uid in ids:
        try:
            await bot.send_message(uid, text)
            ok += 1
        except Exception:
            pass
    await state.clear()
    await message.answer(f"Broadcast complete: {ok}/{len(ids)} delivered.", reply_markup=admin_menu())

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
