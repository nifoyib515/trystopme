from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

# callback_data ≤ 64 байт; обработчики в app.handlers.admin
THREAD_CB_ADMIN = "t:A:"
THREAD_CB_USER = "t:B:"


def thread_reply_markup_admin(target_user_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(
            text="↩ Ответить",
            callback_data=f"{THREAD_CB_ADMIN}{target_user_id}",
        )
    )
    return b.as_markup()


def thread_reply_markup_user(bot_message_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(
            text="↩ Ответить",
            callback_data=f"{THREAD_CB_USER}{bot_message_id}",
        )
    )
    return b.as_markup()


def main_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🚀 Хочу тест", callback_data="menu:test"))
    b.row(InlineKeyboardButton(text="Тех. Поддержка", callback_data="menu:complaint"))
    return b.as_markup()


def start_intro_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="➡️ Далее", callback_data="start:next"))
    return b.as_markup()


def start_continue_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="Продолжить", callback_data="start:welcome"))
    return b.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="« В меню", callback_data="menu:home"))
    return b.as_markup()


def lead_category_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🛠 Разработка", callback_data="lead:cat:dev"))
    b.row(InlineKeyboardButton(text="📈 Накрутка ПФ", callback_data="lead:cat:pf"))
    b.row(InlineKeyboardButton(text="🤝 Другое", callback_data="lead:cat:other"))
    b.row(InlineKeyboardButton(text="« Отмена", callback_data="lead:cancel"))
    return b.as_markup()


def cancel_lead_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="« Отмена", callback_data="lead:cancel"))
    return b.as_markup()
