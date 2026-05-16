from aiogram.fsm.state import State, StatesGroup


class LeadStates(StatesGroup):
    category = State()
    contact = State()
    details = State()


class QuickChatStates(StatesGroup):
    message = State()
