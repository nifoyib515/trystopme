import asyncio
import html
import re

from aiogram import F, Router
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.callback_safe import answer_callback_safe
from app.replies import CLIENT_MESSAGE_SENT_ACK
from app.config import Settings, load_settings
from app.keyboards.inline import cancel_lead_kb, lead_category_kb, main_menu, thread_reply_markup_admin
from app.states import LeadStates, QuickChatStates
from app.storage import (
    append_bot_panel_message,
    clear_all_text_outboxes_for_user,
    clear_pending_admin_reply,
    clear_pending_user_reply,
    save_admin_thread,
    upsert_chat_user,
)

router = Router(name="lead")


def _drop_admin_reply_draft(query: CallbackQuery) -> None:
    """Админ в ADMIN_IDS: сброс «Ответить клиенту», иначе текст уйдёт не в быстрый чат / заявку."""
    u = query.from_user
    if u is None or u.id not in load_settings().admin_id_set:
        return
    chat_id = query.message.chat.id if query.message else u.id
    clear_pending_admin_reply(chat_id)

CAT_LABELS = {"dev": "🛠 Разработка", "pf": "📈 Накрутка ПФ", "other": "🤝 Другое"}

QUICK_PROMPTS = {
    "test": (
        "<b>Отлично! Напишите ваш сайт и 50–100 ключевых запросов.</b>\n\n"
        "Нет запросов? Просто скиньте сайт — подберём вместе."
    ),
    "complaint": (
        "Напишите ваш вопрос, мы постараемся как можно быстрее его решить."
    ),
}


def _user_line(message: Message) -> str:
    u = message.from_user
    if not u:
        return "—"
    name = html.escape(u.full_name or "—")
    uname_raw = f"@{u.username}" if u.username else "—"
    uname = html.escape(uname_raw)
    return (
        f"<b>🏷 Ответ от {name}</b>\n"
        f"Username: {uname}\n"
        f"ID: <code>{u.id}</code>"
    )


async def _edit_text_or_resend(
    query: CallbackQuery,
    text: str,
    *,
    reply_markup,
    parse_mode: str | None = ParseMode.HTML,
) -> None:
    msg = query.message
    if msg is None:
        await query.bot.send_message(
            query.from_user.id,
            text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )
        return
    try:
        await msg.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except TelegramBadRequest:
        try:
            await msg.delete()
        except TelegramBadRequest:
            pass
        await query.bot.send_message(
            msg.chat.id,
            text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )


async def _notify_admins(
    bot,
    settings: Settings,
    header: str,
    body: str,
    message: Message,
    *,
    body_preformatted: bool = False,
) -> None:
    if not settings.admin_id_set:
        await message.answer(
            "Сообщение принято. Админы пока не настроены — напиши /start позже или свяжись другим способом."
        )
        return
    clear_all_text_outboxes_for_user(message.from_user.id)
    body_final = body if body_preformatted else html.escape(body)
    text = f"{header}\n\n{_user_line(message)}\n\n{body_final}"
    uid = message.from_user.id
    upsert_chat_user(
        uid,
        message.from_user.username,
        message.from_user.full_name,
        (message.text or message.caption or "")[:200] or None,
        unread_inc=1,
    )
    plain = (message.text or message.caption or "").strip()
    if plain:
        append_bot_panel_message(uid, False, plain[:8000])
    elif body_preformatted:
        stripped = re.sub(r"<[^>]+>", " ", body)
        stripped = re.sub(r"\s+", " ", stripped).strip()
        if stripped:
            append_bot_panel_message(uid, False, stripped[:8000])
    kb = thread_reply_markup_admin(uid)

    async def _to_admin(aid: int) -> None:
        sent = await bot.send_message(aid, text, reply_markup=kb, parse_mode=ParseMode.HTML)
        save_admin_thread(aid, sent.message_id, uid)

    await asyncio.gather(*(_to_admin(aid) for aid in settings.admin_id_set))


async def _enter_quick_chat(
    query: CallbackQuery,
    state: FSMContext,
    topic: str,
) -> None:
    await answer_callback_safe(query)
    _drop_admin_reply_draft(query)
    if query.from_user:
        clear_pending_user_reply(query.from_user.id)

    await state.set_state(QuickChatStates.message)
    await state.update_data(quick_topic=topic)
    caption = QUICK_PROMPTS.get(topic) or QUICK_PROMPTS.get("pf") or QUICK_PROMPTS["test"]
    msg = query.message
    if msg is None:
        await query.bot.send_message(
            query.from_user.id,
            caption,
            parse_mode=ParseMode.HTML,
            reply_markup=cancel_lead_kb(),
        )
        return
    chat_id = msg.chat.id

    try:
        await msg.delete()
    except Exception:
        pass

    await query.bot.send_message(
        chat_id,
        caption,
        parse_mode=ParseMode.HTML,
        reply_markup=cancel_lead_kb(),
    )


@router.callback_query(F.data == "menu:test")
async def cb_menu_test(query: CallbackQuery, state: FSMContext) -> None:
    await _enter_quick_chat(query, state, "test")


@router.callback_query(F.data == "menu:complaint")
async def cb_menu_complaint(query: CallbackQuery, state: FSMContext) -> None:
    await _enter_quick_chat(query, state, "complaint")


@router.callback_query(F.data == "menu:quick")
async def cb_menu_quick_legacy(query: CallbackQuery, state: FSMContext) -> None:
    """Старые сообщения с кнопкой «Написать нам»."""
    await _enter_quick_chat(query, state, "test")


@router.callback_query(F.data == "lead:start")
async def lead_start(query: CallbackQuery, state: FSMContext) -> None:
    await answer_callback_safe(query)
    _drop_admin_reply_draft(query)
    await state.set_state(LeadStates.category)
    await _edit_text_or_resend(
        query,
        "<b>Полная заявка</b>\n\nВыбери направление:",
        reply_markup=lead_category_kb(),
    )


@router.callback_query(F.data == "lead:cancel")
async def lead_cancel(query: CallbackQuery, state: FSMContext) -> None:
    await answer_callback_safe(query)
    _drop_admin_reply_draft(query)
    if query.from_user:
        clear_pending_user_reply(query.from_user.id)
    await state.clear()
    text = "Ок, отменили. Возвращаю в меню."
    await _edit_text_or_resend(query, text, reply_markup=main_menu(), parse_mode=None)


@router.callback_query(F.data.startswith("lead:cat:"))
async def lead_cat(query: CallbackQuery, state: FSMContext) -> None:
    raw = query.data.split(":")[-1]
    if raw not in CAT_LABELS:
        await answer_callback_safe(query)
        return
    await answer_callback_safe(query)
    _drop_admin_reply_draft(query)
    await state.update_data(category=raw)
    await state.set_state(LeadStates.contact)
    await _edit_text_or_resend(
        query,
        "<b>Контакт</b>\n\nНапиши телефон, @username или удобный мессенджер одним сообщением:",
        reply_markup=cancel_lead_kb(),
    )


@router.message(LeadStates.contact, F.text)
async def lead_contact(message: Message, state: FSMContext) -> None:
    await state.update_data(contact=message.text.strip())
    await state.set_state(LeadStates.details)
    await message.answer(
        "<b>Детали</b>\n\nОпиши задачу: сроки, бюджет, ссылки — что считаешь важным.",
        reply_markup=cancel_lead_kb(),
    )


@router.message(LeadStates.details, F.text)
async def lead_details(message: Message, state: FSMContext, settings: Settings) -> None:
    data = await state.get_data()
    await state.clear()
    cat = CAT_LABELS.get(data.get("category"), "—")
    contact = html.escape(str(data.get("contact", "—")))
    details = html.escape(message.text.strip())
    header = f"<b>📋 Новая заявка</b>\nКатегория: {cat}\nКонтакт: {contact}"
    await _notify_admins(
        message.bot,
        settings,
        header,
        f"<b>Описание:</b>\n{details}",
        message,
        body_preformatted=True,
    )
    await message.answer(CLIENT_MESSAGE_SENT_ACK)


TOPIC_HEADERS = {
    "test": "<b>🏷 ТЕСТ — новое сообщение</b>",
    "complaint": "<b>🏷 ТЕХ. ПОДДЕРЖКА — новое сообщение</b>",
}


@router.message(QuickChatStates.message, F.text)
async def quick_text(message: Message, state: FSMContext, settings: Settings) -> None:
    """Не сбрасываем FSM после первого текста — клиент может прислать несколько сообщений подряд (сайт/ключи и т.д.)."""
    data = await state.get_data()
    topic = data.get("quick_topic") or "test"
    header = TOPIC_HEADERS.get(topic, "<b>💬 Сообщение от клиента</b>")
    await _notify_admins(message.bot, settings, header, message.text.strip(), message)
    await message.answer(CLIENT_MESSAGE_SENT_ACK)
