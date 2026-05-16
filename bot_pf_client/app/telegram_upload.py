"""Отправка роликов в Telegram."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import FSInputFile

log = logging.getLogger(__name__)

_SEND_AS_DOCUMENT_FIRST = {".mov", ".mkv"}
_UPLOAD_TIMEOUT_SEC = 180
_NETWORK_RETRIES = 2
_NETWORK_RETRY_DELAY_SEC = 1.0


async def _call_with_network_retries(
    op: str,
    path: Path,
    fn: Callable[[], Awaitable[None]],
) -> None:
    last: BaseException | None = None
    for attempt in range(1, _NETWORK_RETRIES + 1):
        try:
            await fn()
            return
        except TelegramNetworkError as e:
            last = e
            if attempt < _NETWORK_RETRIES:
                log.warning("Telegram сеть (%s %s), повтор %s/%s", op, path.name, attempt, _NETWORK_RETRIES)
                await asyncio.sleep(_NETWORK_RETRY_DELAY_SEC)
    assert last is not None
    raise last


async def send_bot_video(
    bot: Bot,
    chat_id: int,
    path: Path,
    *,
    caption: str,
    parse_mode: str | ParseMode | None = ParseMode.HTML,
    reply_markup: Any = None,
    supports_streaming: bool = True,
) -> bool:
    if not path.is_file():
        return False

    ext = path.suffix.lower()
    timeout = _UPLOAD_TIMEOUT_SEC

    async def _doc() -> None:
        await _call_with_network_retries(
            "document",
            path,
            lambda: bot.send_document(
                chat_id,
                FSInputFile(path, filename=path.name),
                caption=caption,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                request_timeout=timeout,
            ),
        )

    async def _vid() -> None:
        await _call_with_network_retries(
            "video",
            path,
            lambda: bot.send_video(
                chat_id,
                FSInputFile(path, filename=path.name),
                caption=caption,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                supports_streaming=supports_streaming,
                request_timeout=timeout,
            ),
        )

    if ext in _SEND_AS_DOCUMENT_FIRST:
        try:
            await _doc()
            return True
        except TelegramBadRequest as e:
            log.warning("send_document failed for %s, try video: %s", path, e)
        except TelegramNetworkError as e:
            log.warning("send_document network failed for %s, try video: %s", path, e)
        try:
            await _vid()
            return True
        except (TelegramBadRequest, TelegramNetworkError):
            return False

    try:
        await _vid()
        return True
    except TelegramBadRequest as e:
        log.warning("send_video failed (%s), trying document: %s", path, e)
    except TelegramNetworkError as e:
        log.warning("send_video network failed (%s), trying document: %s", path, e)
    try:
        await _doc()
        return True
    except (TelegramBadRequest, TelegramNetworkError):
        return False
