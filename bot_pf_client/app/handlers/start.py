from aiogram import F, Router
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.callback_safe import answer_callback_safe
from app.config import Settings
from app.keyboards.inline import main_menu, start_continue_kb, start_intro_kb
from app.media import case_study_photo, intro_hero_photo
from app.message_effects import START_FIREWORKS_EFFECT_ID
from app.storage import bind_cabinet_token, bump_user_start_count, clear_pending_user_reply, record_bot_analytics

router = Router(name="start")


INTRO_TEXT = (
    "<b>Привет! Топ Яндекса без агентств — сами, от 200₽/день.</b>\n\n"
    "Покажу бесплатно как это работает. Тестово продвинем ваши позиции за 10 минут."
)

CASE_STUDY_CAPTION = (
    "<b>Реальный кейс —</b>\n"
    "Хотите так же с вашим сайтом?"
)

WELCOME = "Выбери действие ниже."


async def _send_intro(bot, chat_id: int, settings: Settings) -> None:
    kb = start_intro_kb()
    hero = intro_hero_photo()
    if hero and hero.is_file():
        try:
            await bot.send_photo(
                chat_id,
                FSInputFile(hero),
                caption=INTRO_TEXT,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        except TelegramBadRequest:
            pass
    image = (settings.bot_intro_image or "").strip()
    if image:
        try:
            await bot.send_photo(
                chat_id,
                image,
                caption=INTRO_TEXT,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        except TelegramBadRequest:
            pass
    await bot.send_message(
        chat_id, INTRO_TEXT, parse_mode=ParseMode.HTML, reply_markup=kb
    )


async def _send_case_study(bot, chat_id: int) -> None:
    kb = start_continue_kb()
    img = case_study_photo()
    if img and img.is_file():
        try:
            await bot.send_photo(
                chat_id,
                FSInputFile(img),
                caption=CASE_STUDY_CAPTION,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        except TelegramBadRequest:
            pass
    await bot.send_message(
        chat_id,
        CASE_STUDY_CAPTION,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _send_welcome(
    bot,
    chat_id: int,
    settings: Settings,
    *,
    message_effect_id: str | None = None,
) -> None:
    kb = main_menu()
    try:
        await bot.send_message(
            chat_id,
            WELCOME,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            message_effect_id=message_effect_id,
        )
    except TelegramBadRequest as e:
        if message_effect_id and "PREMIUM_ACCOUNT_REQUIRED" in (e.message or str(e)):
            await bot.send_message(
                chat_id,
                WELCOME,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        raise


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    if message.from_user:
        clear_pending_user_reply(message.from_user.id)

    # Telegram deep-link: https://t.me/<bot>?start=<token>
    # Telegram присылает это как /start <token>
    payload = ""
    try:
        if message.text:
            parts = message.text.split(maxsplit=1)
            if len(parts) == 2:
                payload = (parts[1] or "").strip()
    except Exception:
        payload = ""
    payload = payload.lstrip("#")

    if payload:
        if not message.from_user:
            await message.answer("Не удалось распознать пользователя.")
            return

        ok = bind_cabinet_token(
            payload,
            message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
            # photo на aiogram/telegram приходит не всегда, оставляем NULL если нет
            avatar_url=None,
        )
        if not ok:
            await message.answer(
                "Ссылка для входа в кабинет недействительна или истекла. "
                "Заново зайди в кабинет и запроси вход.",
            )
            return

        link = f"{settings.cabinet_base_url}/auth?token={payload}"
        await message.answer(
            f"Готово. Открой кабинет и продолжи вход: <a href=\"{link}\">войти</a>",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu(),
        )
        return

    if not message.from_user:
        await message.answer("Не удалось распознать пользователя.")
        return

    record_bot_analytics(message.from_user.id, "start")
    bump_user_start_count(message.from_user.id)
    await _send_intro(message.bot, message.chat.id, settings)


@router.callback_query(F.data == "start:next")
async def cb_start_next(query: CallbackQuery) -> None:
    await answer_callback_safe(query)
    try:
        await query.message.delete()
    except TelegramBadRequest:
        pass
    await _send_case_study(query.bot, query.message.chat.id)


@router.callback_query(F.data == "start:welcome")
async def cb_start_welcome(query: CallbackQuery, settings: Settings) -> None:
    await answer_callback_safe(query)
    effect = START_FIREWORKS_EFFECT_ID if query.message.chat.type == ChatType.PRIVATE else None
    try:
        await query.message.delete()
    except TelegramBadRequest:
        pass
    await _send_welcome(query.bot, query.message.chat.id, settings, message_effect_id=effect)


@router.callback_query(F.data == "menu:home")
async def cb_home(query: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await answer_callback_safe(query)
    await state.clear()
    if query.from_user:
        clear_pending_user_reply(query.from_user.id)
    try:
        await query.message.edit_text(
            WELCOME, reply_markup=main_menu(), parse_mode=ParseMode.HTML
        )
    except TelegramBadRequest:
        try:
            await query.message.delete()
        except TelegramBadRequest:
            pass
        await _send_welcome(query.bot, query.message.chat.id, settings)


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    if message.from_user:
        clear_pending_user_reply(message.from_user.id)
    await _send_welcome(message.bot, message.chat.id, settings)


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    uid = message.from_user.id if message.from_user else "—"
    await message.answer(f"Твой Telegram ID: <code>{uid}</code>\n(добавь его в ADMIN_IDS в .env, если ты админ)")
