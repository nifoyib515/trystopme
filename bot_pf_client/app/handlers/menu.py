import random

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from app.callback_safe import answer_callback_safe
from app.config import load_settings
from app.keyboards.inline import back_to_menu
from app.legal_constants import PRIVACY_URL, TERMS_URL

router = Router(name="menu")

TEXT_FAQ = (
    "<b>❓ Помощь</b>\n\n"
    "<b>Как связаться?</b>\n"
    "Нажми «Накрутка ПФ», «Разработка» или «Проблема» и просто напиши сообщение — ответим здесь.\n\n"
    "<b>Полная заявка</b>\n"
    "Если нужен многошаговый опрос — кнопка «Полная заявка».\n\n"
    "<b>Скорость ответа</b>\n"
    "Обычно в рабочее время в течение дня.\n\n"
    "<b>О боте</b>\n"
    "Команды: /start — меню, /menu — то же, /id — твой Telegram ID."
)

TIPS = [
    "Сначала определи одну метрику успеха — так проще выбрать инструмент.",
    "Короткий лендинг с одним оффером часто бьёт «простыню» из блоков.",
    "ПФ растёт стабильнее, когда трафик и контент согласованы по интенту.",
    "Перед накруткой зафиксируй базовую аналитику — иначе не отличишь эффект от шума.",
]


@router.callback_query(F.data == "menu:info")
async def cb_info(query: CallbackQuery) -> None:
    await answer_callback_safe(query)
    settings = load_settings()
    support_url = f"{settings.cabinet_base_url.rstrip('/')}/support"
    text = (
        "<b>ℹ️ Информация</b>\n\n"
        "<b>Документы</b>\n"
        f"• <a href=\"{PRIVACY_URL}\">Политика конфиденциальности</a>\n"
        f"• <a href=\"{TERMS_URL}\">Пользовательское соглашение</a>\n\n"
        "<b>Поддержка (тикеты)</b>\n"
        "Обращения по данным, оплате и договорам — в личном кабинете, раздел «Поддержка»:\n"
        f"<a href=\"{support_url}\">{support_url}</a>"
    )
    msg = query.message
    kb = back_to_menu()
    try:
        await msg.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except TelegramBadRequest:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        await query.bot.send_message(msg.chat.id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(
    F.data.in_(
        {
            "menu:help",
            "menu:about",
            "menu:faq",
            "menu:tip",
        }
    )
)
async def cb_help(query: CallbackQuery) -> None:
    await answer_callback_safe(query)
    tip = random.choice(TIPS)
    text = f"{TEXT_FAQ}\n\n<b>🎲 Совет</b>\n{tip}"
    msg = query.message
    kb = back_to_menu()
    try:
        await msg.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except TelegramBadRequest:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        await query.bot.send_message(msg.chat.id, text, reply_markup=kb, parse_mode=ParseMode.HTML)
