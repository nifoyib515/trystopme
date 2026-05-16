import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.callback_safe import answer_callback_safe
from app.replies import CLIENT_MESSAGE_SENT_ACK
from app.config import Settings, load_settings
from app.keyboards.inline import thread_reply_markup_admin, thread_reply_markup_user
from app.states import LeadStates, QuickChatStates
from app.storage import (
    append_bot_panel_message,
    clear_pending_admin_reply,
    clear_pending_user_reply,
    get_admin_for_user_reply_to_bot,
    get_chat_user,
    get_pending_admin_reply,
    get_user_for_admin_reply,
    list_recent_chats,
    mark_chat_read,
    pop_pending_admin_reply,
    pop_pending_user_reply,
    save_admin_thread,
    save_user_bot_message,
    set_pending_admin_reply,
    set_pending_user_reply,
    upsert_chat_user,
)

router = Router(name="admin")
log = logging.getLogger(__name__)


def _display_name(u) -> str:
    if u is None:
        return "Пользователь"
    if getattr(u, "full_name", None):
        return u.full_name
    if getattr(u, "username", None):
        return f"@{u.username}"
    return str(u.id)


def _message_text_or_stub(message: Message) -> str:
    if message.text:
        return message.text.strip() or "—"
    if message.caption:
        return message.caption.strip() or "—"
    return "Неподдерживаемый тип сообщения. Отправьте текст."


def _format_for_admin(message: Message, uid: int) -> str:
    u = message.from_user
    name = html.escape(_display_name(u))
    uname = f"@{u.username}" if u and u.username else "—"
    uname_esc = html.escape(uname)
    body = html.escape(_message_text_or_stub(message))
    return (
        f"<b>🏷 Ответ от {name}</b>\n"
        f"Username: {uname_esc}\n"
        f"ID: <code>{uid}</code>\n\n"
        f"{body}"
    )


REPLY_HINT_USER = "<i>↩ Для ответа просто напишите сообщение в чат</i>"


def _format_for_user(message: Message, from_label: str) -> str:
    label = html.escape(from_label.strip() or "Антона")
    body = html.escape(_message_text_or_stub(message))
    return f"<b>🏷 Ответ от {label}</b>\n\n{body}\n\n{REPLY_HINT_USER}"


async def _attach_user_thread_kb(bot, uid: int, mid: int) -> None:
    try:
        await bot.edit_message_reply_markup(
            chat_id=uid,
            message_id=mid,
            reply_markup=thread_reply_markup_user(mid),
        )
    except TelegramBadRequest as e:
        log.warning("attach user thread kb failed uid=%s mid=%s: %s", uid, mid, e)


def _schedule_user_kb(bot, uid: int, mid: int) -> None:
    asyncio.create_task(_attach_user_thread_kb(bot, uid, mid))


async def _attach_admin_thread_kb(bot, admin_chat_id: int, mid: int, client_uid: int) -> None:
    try:
        await bot.edit_message_reply_markup(
            chat_id=admin_chat_id,
            message_id=mid,
            reply_markup=thread_reply_markup_admin(client_uid),
        )
    except TelegramBadRequest as e:
        log.warning("attach admin thread kb failed: %s", e)


def _schedule_admin_kb(bot, admin_chat_id: int, mid: int, client_uid: int) -> None:
    asyncio.create_task(_attach_admin_thread_kb(bot, admin_chat_id, mid, client_uid))


async def _fanout_client_text_to_admins(bot, message: Message, uid_u: int, settings: Settings) -> None:
    text = _format_for_admin(message, uid_u)

    async def _one(aid: int) -> None:
        sent = await bot.send_message(aid, text, parse_mode=ParseMode.HTML)
        save_admin_thread(aid, sent.message_id, uid_u)
        _schedule_admin_kb(bot, aid, sent.message_id, uid_u)

    await asyncio.gather(*(_one(aid) for aid in settings.admin_id_set))


async def _deliver_admin_to_user(bot, message: Message, uid: int) -> None:
    admin_chat_id = message.chat.id
    clear_pending_admin_reply(admin_chat_id)

    from_label = load_settings().bot_reply_from_label
    piece = _format_for_user(message, from_label)
    m = await bot.send_message(uid, piece, parse_mode=ParseMode.HTML)
    txt = (message.text or "").strip()
    if txt:
        append_bot_panel_message(uid, True, txt[:8000])
    save_user_bot_message(uid, m.message_id, admin_chat_id)
    _schedule_user_kb(bot, uid, m.message_id)
    mark_chat_read(uid)


# ---------------- Кнопка «Ответить» у админа ----------------


@router.callback_query(F.data.startswith("t:A:"))
async def cb_thread_reply_admin(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id not in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    if not query.message:
        await answer_callback_safe(query)
        return
    try:
        target_uid = int(query.data.split(":", 2)[2])
    except (ValueError, IndexError):
        await answer_callback_safe(query)
        return
    set_pending_admin_reply(query.message.chat.id, target_uid)
    await answer_callback_safe(query, "Напиши ответ — отправится клиенту")
    info = get_chat_user(target_uid)
    display = _chat_display(info, target_uid)
    await query.bot.send_message(
        query.message.chat.id,
        f"✏️ Черновик ответа клиенту: <b>{html.escape(display)}</b>\n"
        f"Напиши сообщение одним текстом. /cancel — отмена.",
        parse_mode=ParseMode.HTML,
        reply_markup=_draft_cancel_kb(),
    )


# ---------------- Кнопка «Ответить» у клиента ----------------


@router.callback_query(F.data.startswith("t:B:"))
async def cb_thread_reply_user(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    try:
        bot_mid = int(query.data.split(":", 2)[2])
    except (ValueError, IndexError):
        await answer_callback_safe(query)
        return
    uid = query.from_user.id
    admin_chat = get_admin_for_user_reply_to_bot(uid, bot_mid)
    if admin_chat is None:
        await answer_callback_safe(
            query,
            "Уже неактуально — открой меню и напиши заново.",
            show_alert=True,
        )
        return
    set_pending_user_reply(uid, admin_chat)
    await answer_callback_safe(query, "Напиши ответ — отправится менеджеру")


# ---------------- Приём текста ----------------


@router.message(F.text, ~F.reply_to_message)
async def thread_pending_text(message: Message, state: FSMContext, settings: Settings) -> None:
    if not message.from_user or not message.text or message.text.startswith("/"):
        raise SkipHandler()
    uid_u = message.from_user.id

    # Админ
    if uid_u in settings.admin_id_set:
        st = await state.get_state()
        if st in (
            LeadStates.category.state,
            LeadStates.contact.state,
            LeadStates.details.state,
            QuickChatStates.message.state,
        ):
            raise SkipHandler()
        tgt = pop_pending_admin_reply(message.chat.id)
        if tgt is None:
            raise SkipHandler()
        try:
            await _deliver_admin_to_user(message.bot, message, tgt)
            await message.answer(CLIENT_MESSAGE_SENT_ACK)
        except Exception:
            log.exception("deliver to user %s failed", tgt)
            set_pending_admin_reply(message.chat.id, tgt)
            await message.answer(
                "Не удалось доставить клиенту (возможно, заблокировал бота). "
                "Попробуй ещё раз или отмени черновик: /cancel"
            )
        return

    st = await state.get_state()
    if st in (
        LeadStates.category.state,
        LeadStates.contact.state,
        LeadStates.details.state,
        QuickChatStates.message.state,
    ):
        raise SkipHandler()

    # Клиент
    upsert_chat_user(
        uid_u,
        message.from_user.username,
        message.from_user.full_name,
        (message.text or "")[:200],
        unread_inc=1,
    )

    tgt_admin = pop_pending_user_reply(uid_u)
    if tgt_admin is not None:
        plain_u = (message.text or "").strip()
        if plain_u:
            append_bot_panel_message(uid_u, False, plain_u[:8000])
        try:
            text = _format_for_admin(message, uid_u)
            sent = await message.bot.send_message(tgt_admin, text, parse_mode=ParseMode.HTML)
            save_admin_thread(tgt_admin, sent.message_id, uid_u)
            _schedule_admin_kb(message.bot, tgt_admin, sent.message_id, uid_u)
            await message.answer(CLIENT_MESSAGE_SENT_ACK)
            # Следующие сообщения текстом уходят туда же, без повторного нажатия «Ответить».
            set_pending_user_reply(uid_u, tgt_admin)
        except Exception:
            log.exception("copy_to admin %s failed", tgt_admin)
            set_pending_user_reply(uid_u, tgt_admin)
            await message.answer(
                "Не удалось отправить. Попробуй ещё раз или открой /menu."
            )
        return

    if not settings.admin_id_set:
        raise SkipHandler()

    plain_u = (message.text or "").strip()
    if plain_u:
        append_bot_panel_message(uid_u, False, plain_u[:8000])
    try:
        await _fanout_client_text_to_admins(message.bot, message, uid_u, settings)
        await message.answer(CLIENT_MESSAGE_SENT_ACK)
    except Exception:
        log.exception("fanout client message uid=%s failed", uid_u)
        await message.answer("Не удалось отправить. Попробуй через кнопки меню или позже.")


@router.message(F.reply_to_message, F.from_user)
async def thread_replies(message: Message, settings: Settings) -> None:
    uid_user = message.from_user.id
    rm = message.reply_to_message
    if rm is None:
        raise SkipHandler()

    if uid_user in settings.admin_id_set:
        uid = get_user_for_admin_reply(message.chat.id, rm.message_id)
        if uid is None:
            raise SkipHandler()
        try:
            await _deliver_admin_to_user(message.bot, message, uid)
            await message.answer(CLIENT_MESSAGE_SENT_ACK)
        except Exception:
            log.exception("deliver to user %s failed", uid)
            await message.answer("Не удалось доставить ответ пользователю (блок / не писал боту).")
        return

    bot = message.bot
    if rm.from_user is None or rm.from_user.id != bot.id:
        raise SkipHandler()

    admin_chat_id = get_admin_for_user_reply_to_bot(uid_user, rm.message_id)
    if admin_chat_id is None:
        raise SkipHandler()

    upsert_chat_user(
        uid_user,
        message.from_user.username,
        message.from_user.full_name,
        (message.text or message.caption or "")[:200],
        unread_inc=1,
    )

    clear_pending_user_reply(uid_user)
    plain_r = (message.text or message.caption or "").strip()
    if plain_r:
        append_bot_panel_message(uid_user, False, plain_r[:8000])
    try:
        text = _format_for_admin(message, uid_user)
        sent = await bot.send_message(admin_chat_id, text, parse_mode=ParseMode.HTML)
        save_admin_thread(admin_chat_id, sent.message_id, uid_user)
        _schedule_admin_kb(bot, admin_chat_id, sent.message_id, uid_user)
        await message.answer(CLIENT_MESSAGE_SENT_ACK)
    except Exception:
        log.exception("copy_to admin %s failed", admin_chat_id)
        await message.answer("Не удалось отправить ответ. Напиши ещё раз или открой /start.")


# ---------------- Админ-панель /chats ----------------


def _chat_display(info: dict | None, uid: int) -> str:
    if not info:
        return f"ID {uid}"
    name = info.get("full_name") or ""
    uname = info.get("username")
    if name and uname:
        return f"{name} (@{uname})"
    if name:
        return name
    if uname:
        return f"@{uname}"
    return f"ID {uid}"


def _chats_kb(items: list[dict]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for it in items:
        uid = int(it["user_id"])
        display = _chat_display(it, uid)
        unread = int(it.get("unread") or 0)
        prefix = f"🔴 {unread} " if unread else ""
        label = f"{prefix}{display}"
        if len(label) > 55:
            label = label[:54] + "…"
        b.row(InlineKeyboardButton(text=label, callback_data=f"chat:open:{uid}"))
    b.row(InlineKeyboardButton(text="🔄 Обновить", callback_data="chat:refresh"))
    return b.as_markup()


def _chat_open_kb(uid: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="✉️ Ответить", callback_data=f"chat:reply:{uid}"))
    b.row(InlineKeyboardButton(text="« К списку", callback_data="chat:refresh"))
    return b.as_markup()


def _draft_cancel_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="✖️ Отмена черновика", callback_data="chat:draft_cancel"))
    return b.as_markup()


def _chats_text(items: list[dict]) -> str:
    if not items:
        return "<b>💬 Диалоги</b>\n\nПока никто не писал."
    lines = ["<b>💬 Диалоги</b>", "Выбери клиента для ответа:"]
    return "\n".join(lines)


@router.message(Command("chats"))
async def cmd_chats(message: Message, settings: Settings) -> None:
    if not message.from_user or message.from_user.id not in settings.admin_id_set:
        return
    items = list_recent_chats(limit=20)
    await message.answer(
        _chats_text(items),
        reply_markup=_chats_kb(items),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "chat:refresh")
async def cb_chats_refresh(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id not in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    await answer_callback_safe(query)
    items = list_recent_chats(limit=20)
    try:
        await query.message.edit_text(
            _chats_text(items),
            reply_markup=_chats_kb(items),
            parse_mode=ParseMode.HTML,
        )
    except TelegramBadRequest:
        await query.bot.send_message(
            query.message.chat.id,
            _chats_text(items),
            reply_markup=_chats_kb(items),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data.startswith("chat:open:"))
async def cb_chat_open(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id not in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    try:
        uid = int(query.data.split(":", 2)[2])
    except (ValueError, IndexError):
        await answer_callback_safe(query)
        return
    await answer_callback_safe(query)
    info = get_chat_user(uid)
    display = html.escape(_chat_display(info, uid))
    last_text = html.escape((info.get("last_text") or "—") if info else "—")
    text = (
        f"<b>💬 {display}</b>\n"
        f"ID: <code>{uid}</code>\n\n"
        f"Последнее сообщение:\n<i>{last_text}</i>"
    )
    try:
        await query.message.edit_text(text, reply_markup=_chat_open_kb(uid), parse_mode=ParseMode.HTML)
    except TelegramBadRequest:
        await query.bot.send_message(
            query.message.chat.id, text, reply_markup=_chat_open_kb(uid), parse_mode=ParseMode.HTML
        )


@router.callback_query(F.data.startswith("chat:reply:"))
async def cb_chat_reply(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id not in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    try:
        uid = int(query.data.split(":", 2)[2])
    except (ValueError, IndexError):
        await answer_callback_safe(query)
        return
    set_pending_admin_reply(query.message.chat.id, uid)
    await answer_callback_safe(query, "Напиши ответ — отправится клиенту")
    info = get_chat_user(uid)
    display = html.escape(_chat_display(info, uid))
    await query.bot.send_message(
        query.message.chat.id,
        f"✏️ Черновик ответа клиенту: <b>{display}</b>\n"
        f"Напиши сообщение одним текстом. /cancel — отмена.",
        parse_mode=ParseMode.HTML,
        reply_markup=_draft_cancel_kb(),
    )


@router.callback_query(F.data == "chat:draft_cancel")
async def cb_draft_cancel(query: CallbackQuery, settings: Settings) -> None:
    if not query.from_user or query.from_user.id not in settings.admin_id_set:
        await answer_callback_safe(query)
        return
    clear_pending_admin_reply(query.message.chat.id)
    await answer_callback_safe(query, "Черновик отменён")
    try:
        await query.message.edit_text(
            "✖️ Черновик отменён.",
            reply_markup=None,
        )
    except TelegramBadRequest:
        pass


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, settings: Settings) -> None:
    if not message.from_user:
        return
    uid = message.from_user.id
    if uid in settings.admin_id_set:
        pending = get_pending_admin_reply(message.chat.id)
        if pending is not None:
            clear_pending_admin_reply(message.chat.id)
            await message.answer("✖️ Черновик ответа отменён.")
            return
    await state.clear()
    clear_pending_user_reply(uid)
    clear_pending_admin_reply(message.chat.id)
    await message.answer("✖️ Отменено.")
