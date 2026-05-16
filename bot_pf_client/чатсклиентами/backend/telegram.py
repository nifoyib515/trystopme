from io import BytesIO
from typing import Any, Awaitable, Callable
from datetime import datetime, timezone

from config import AppConfig

try:
    from telethon import TelegramClient, events
    from telethon.sessions import StringSession
except ImportError:  # pragma: no cover
    TelegramClient = None  # type: ignore[assignment]
    StringSession = None  # type: ignore[assignment]
    events = None  # type: ignore[assignment]

NewMessageCallback = Callable[[dict[str, Any]], Awaitable[None]]


class TelegramService:
    def _format_last_seen(self, value: Any) -> str | None:
        if not isinstance(value, datetime):
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - value
        minutes = max(1, int(delta.total_seconds() // 60))
        if minutes < 60:
            return f"был(а) {minutes} мин назад"
        hours = minutes // 60
        if hours < 24:
            return f"был(а) {hours} ч назад"
        days = hours // 24
        return f"был(а) {days} дн назад"

    async def get_dialog_runtime_meta(self, chat_id: int) -> dict[str, Any]:
        if not self.client:
            return {"is_online": None, "last_seen": None, "read_outbox_max_id": None}
        await self._ensure_connected()

        result: dict[str, Any] = {
            "is_online": None,
            "last_seen": None,
            "read_outbox_max_id": None,
        }

        async for dialog in self.client.iter_dialogs(limit=200):
            if int(dialog.id) != int(chat_id):
                continue

            status = getattr(dialog.entity, "status", None)
            status_name = type(status).__name__
            if status_name == "UserStatusOnline":
                result["is_online"] = True
                result["last_seen"] = "онлайн"
            elif status_name == "UserStatusOffline":
                result["is_online"] = False
                result["last_seen"] = self._format_last_seen(getattr(status, "was_online", None))
            elif status_name in {"UserStatusRecently", "UserStatusLastWeek", "UserStatusLastMonth"}:
                result["is_online"] = False
                mapping = {
                    "UserStatusRecently": "был(а) недавно",
                    "UserStatusLastWeek": "был(а) на этой неделе",
                    "UserStatusLastMonth": "был(а) в этом месяце",
                }
                result["last_seen"] = mapping.get(status_name)

            read_outbox_max_id = getattr(getattr(dialog, "dialog", None), "read_outbox_max_id", None)
            if isinstance(read_outbox_max_id, int):
                result["read_outbox_max_id"] = read_outbox_max_id
            break

        return result

    def __init__(self, config: AppConfig) -> None:
        self.api_id = config.tg_api_id
        self.api_hash = config.tg_api_hash
        self.phone_code_hash: str | None = None
        self.client: TelegramClient | None = None
        self.listener_attached = False

    def _check_available(self) -> None:
        if TelegramClient is None or StringSession is None or events is None:
            raise RuntimeError("Telethon не установлен. Добавьте пакет telethon.")
        if not self.api_id or not self.api_hash:
            raise RuntimeError("TG_API_ID и TG_API_HASH не заданы в config.json")

    async def _ensure_connected(self) -> None:
        if not self.client:
            raise RuntimeError("Telegram клиент не авторизован")
        if not self.client.is_connected():
            await self.client.connect()

    async def connect(self, phone: str) -> None:
        self._check_available()
        normalized_phone = (phone or "").strip()
        if not normalized_phone:
            raise ValueError("Номер телефона обязателен")
        # Всегда начинаем auth-flow с чистой временной сессии, чтобы не
        # переиспользовать потенциально протухший/дублированный auth key.
        if self.client and self.client.is_connected():
            await self.client.disconnect()
        self.client = TelegramClient(StringSession(""), self.api_id, self.api_hash)
        self.listener_attached = False
        await self._ensure_connected()

        try:
            result = await self.client.send_code_request(normalized_phone)
            self.phone_code_hash = result.phone_code_hash
        except Exception as exc:
            # Если все опции исчерпаны, пробуем resend_code_request если у нас уже есть hash
            if "all available options" in str(exc).lower() and self.phone_code_hash:
                result = await self.client.resend_code_request(normalized_phone, self.phone_code_hash)
                self.phone_code_hash = result.phone_code_hash
            else:
                raise

    async def verify(self, phone: str, code: str) -> str:
        await self._ensure_connected()
        await self.client.sign_in(phone=phone, code=code, phone_code_hash=self.phone_code_hash)
        session_string = self.client.session.save()
        return str(session_string)

    async def verify_password(self, password: str) -> str:
        await self._ensure_connected()
        normalized_password = (password or "").strip()
        if not normalized_password:
            raise ValueError("Пароль 2FA обязателен")
        await self.client.sign_in(password=normalized_password)
        session_string = self.client.session.save()
        return str(session_string)

    async def restore(self, session_string: str) -> None:
        self._check_available()
        self.client = TelegramClient(StringSession(session_string), self.api_id, self.api_hash)
        self.listener_attached = False
        await self.client.connect()

    async def get_dialogs(self) -> list[dict[str, Any]]:
        if not self.client:
            return []
        await self._ensure_connected()
        dialogs: list[dict[str, Any]] = []
        async for dialog in self.client.iter_dialogs():
            dialogs.append(
                {
                    "tg_id": int(dialog.id),
                    "name": dialog.name or "Без имени",
                    "avatar": None,
                    "last_message": dialog.message.message if dialog.message else "",
                }
            )
        return dialogs

    async def get_messages(self, chat_id: int, limit: int = 50) -> list[dict[str, Any]]:
        if not self.client:
            return []
        await self._ensure_connected()
        messages = await self.client.get_messages(chat_id, limit=limit)
        result: list[dict[str, Any]] = []
        for message in reversed(messages):
            result.append(
                {
                    "text": message.message or "",
                    "from_me": bool(message.out),
                    "created_at": message.date.isoformat() if message.date else None,
                }
            )
        return result

    async def send_message(self, chat_id: int, text: str) -> int | None:
        await self._ensure_connected()
        try:
            sent = await self.client.send_message(entity=chat_id, message=text)
            return int(sent.id) if getattr(sent, "id", None) else None
        except Exception as exc:
            message = str(exc).lower()
            if "input entity" not in message and "could not find the input entity" not in message:
                raise

        # Fallback: перерезолвить entity через список актуальных диалогов клиента.
        target_entity = None
        async for dialog in self.client.iter_dialogs():
            if int(dialog.id) == int(chat_id):
                target_entity = dialog.entity
                break

        if target_entity is None:
            raise RuntimeError(
                "Невозможно отправить: чат не найден в текущей сессии Telegram. "
                "Откройте его в Telegram и обновите список чатов."
            )

        sent = await self.client.send_message(entity=target_entity, message=text)
        return int(sent.id) if getattr(sent, "id", None) else None

    async def send_photo(self, chat_id: int, data: bytes, *, caption: str = "") -> int | None:
        await self._ensure_connected()
        cap = (caption or "").strip() or None

        def _buffer() -> BytesIO:
            buf = BytesIO(data)
            buf.name = "photo.jpg"
            return buf

        async def _send(entity: Any) -> int | None:
            sent = await self.client.send_file(entity, file=_buffer(), caption=cap)
            return int(sent.id) if getattr(sent, "id", None) else None

        try:
            return await _send(chat_id)
        except Exception as exc:
            message = str(exc).lower()
            if "input entity" not in message and "could not find the input entity" not in message:
                raise

        target_entity = None
        async for dialog in self.client.iter_dialogs():
            if int(dialog.id) == int(chat_id):
                target_entity = dialog.entity
                break

        if target_entity is None:
            raise RuntimeError(
                "Невозможно отправить: чат не найден в текущей сессии Telegram. "
                "Откройте его в Telegram и обновите список чатов."
            )

        return await _send(target_entity)

    async def on_new_message(self, callback: NewMessageCallback) -> None:
        if not self.client:
            return
        if self.listener_attached:
            return

        @self.client.on(events.NewMessage(incoming=True))
        async def handler(event: Any) -> None:
            is_photo = bool(getattr(event, "photo", None))
            raw = (event.raw_text or "").strip()
            text = raw or ("Фото" if is_photo else "")
            if not text and not is_photo:
                return
            payload = {
                "tg_id": int(event.chat_id),
                "message_id": int(event.id),
                "text": text,
                "from_me": False,
                "message_kind": "photo" if is_photo else "text",
            }
            await callback(payload)
        self.listener_attached = True
