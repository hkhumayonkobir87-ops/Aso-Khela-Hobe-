from aiogram.fsm.state import State, StatesGroup

class AdminFlow(StatesGroup):
    service_name = State()
    service_price = State()
    stock_service = State()
    stock_items = State()
    payment_name = State()
    payment_instructions = State()
    broadcast_text = State()

class DepositFlow(StatesGroup):
    amount = State()
    reference = State()
