from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.config import Settings
from app.keyboards.inline import main_menu
from app.states import LeadStates, QuickChatStates
from app.storage import upsert_chat_user

router = Router(name="fallback")


@router.message()
async def anything_else(message: Message, state: FSMContext, settings: Settings) -> None:
    if message.from_user and message.from_user.id in settings.admin_id_set:
        return
    if message.from_user:
        upsert_chat_user(
            message.from_user.id,
            message.from_user.username,
            message.from_user.full_name,
            (message.text or message.caption or "")[:200] or None,
            unread_inc=1 if (message.text or message.caption) else 0,
        )
    st = await state.get_state()
    if st in (
        LeadStates.contact.state,
        LeadStates.details.state,
        QuickChatStates.message.state,
    ):
        await message.answer("Нужно текстовое сообщение — напиши текстом, пожалуйста.")
        return
    if st:
        return
    await message.answer(
        "Можно написать сразу текстом — увидят менеджеры. "
        "Удобнее через меню ниже: «🚀 Хочу тест» или «Тех. Поддержка». Повторно меню — /start или /menu.",
        reply_markup=main_menu(),
    )
