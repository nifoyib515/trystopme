import logging
from typing import Any

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

log = logging.getLogger(__name__)


async def answer_callback_safe(query: CallbackQuery, *args: Any, **kwargs: Any) -> None:
    """answerCallbackQuery без падения на просроченном / повторном query."""
    try:
        await query.answer(*args, **kwargs)
    except TelegramBadRequest as e:
        em = (e.message or str(e)).lower()
        if "query is too old" in em or "query id is invalid" in em:
            log.debug("callback query expired, skip answer: %s", e.message)
            return
        raise
