import asyncio
import html
import logging
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ai import AIService
from config import CONFIG_LOADER_REVISION, load_config
from database import BOT_PF_TG_ID_OFFSET, Database
from intent_hints import pricing_query_hint
from telegram import TelegramService

_BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(_BACKEND_DIR / ".env", override=False)

log = logging.getLogger(__name__)


def _telegram_bot_api(token: str, method: str, payload: dict) -> dict:
    import json
    import urllib.error
    import urllib.request

    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            raw = json.loads(exc.read().decode("utf-8"))
        except Exception:
            raise RuntimeError(exc.reason or str(exc)) from exc
        raise RuntimeError(raw.get("description") or str(exc)) from exc


def _bot_pf_outbound_html(text: str, label: str) -> str:
    """Как у бота в admin._format_for_user: заголовок + тело (HTML)."""
    body = (text or "").strip() or "—"
    label_esc = html.escape((label or "менеджера").strip() or "менеджера", quote=False)
    body_esc = html.escape(body, quote=False)
    hint = "<i>↩ Для ответа просто напишите сообщение в чат</i>"
    return f"<b>🏷 Ответ от {label_esc}</b>\n\n{body_esc}\n\n{hint}"


def _send_bot_pf_message_sync(
    token: str,
    chat_id: int,
    text: str,
    *,
    reply_label: str,
    routing_admin_id: int,
    bot_db_path: str,
) -> int:
    import sqlite3

    out_html = _bot_pf_outbound_html(text, reply_label)
    send_raw = _telegram_bot_api(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": out_html,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
    )
    if not send_raw.get("ok"):
        raise RuntimeError(send_raw.get("description") or "sendMessage failed")
    mid = int(send_raw["result"]["message_id"])

    try:
        conn = sqlite3.connect(bot_db_path, timeout=30.0)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO user_bot_messages (user_id, user_message_id, admin_chat_id) VALUES (?, ?, ?)",
                (chat_id, mid, routing_admin_id),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        log.exception("Запись в bot.db (user_bot_messages) не удалась")
        raise

    return mid


async def _send_bot_pf_message(
    token: str,
    chat_id: int,
    text: str,
    *,
    reply_label: str,
    routing_admin_id: int,
    bot_db_path: str,
) -> int:
    return await asyncio.to_thread(
        _send_bot_pf_message_sync,
        token,
        chat_id,
        text,
        reply_label=reply_label,
        routing_admin_id=routing_admin_id,
        bot_db_path=bot_db_path,
    )


def _ensure_bot_pf_analytics_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bot_analytics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bot_analytics_created ON bot_analytics(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bot_analytics_user_evt ON bot_analytics(user_id, event)")


def _bot_pf_window_start_stats(conn: sqlite3.Connection, start_ts: int, end_ts_exclusive: int) -> dict[str, int]:
    row_e = conn.execute(
        """
        SELECT COUNT(*) FROM bot_analytics
        WHERE event = ? AND created_at >= ? AND created_at < ?
        """,
        ("start", start_ts, end_ts_exclusive),
    ).fetchone()
    starts_events = int(row_e[0] if row_e else 0)
    row_u = conn.execute(
        """
        SELECT COUNT(DISTINCT user_id) FROM bot_analytics
        WHERE event = ? AND created_at >= ? AND created_at < ?
        """,
        ("start", start_ts, end_ts_exclusive),
    ).fetchone()
    distinct_users = int(row_u[0] if row_u else 0)
    return {"starts_events": starts_events, "distinct_users": distinct_users}


def _bot_pf_sqlite_stats(db_path: str) -> dict[str, Any]:
    import sqlite3
    from datetime import datetime, timedelta, timezone

    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        _ensure_bot_pf_analytics_table(conn)
        now = datetime.now(timezone.utc)
        day_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
        next_midnight = day_start + timedelta(days=1)
        today_start = int(day_start.timestamp())
        today_end_excl = int(next_midnight.timestamp())
        week_start = int((day_start - timedelta(days=6)).timestamp())
        month_start = int((day_start - timedelta(days=29)).timestamp())

        recip_row = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT user_id FROM chat_users
                UNION
                SELECT user_id FROM user_start_counts
            )
            """
        ).fetchone()
        broadcast_total = int(recip_row[0] if recip_row else 0)

        return {
            "timezone": "UTC",
            "broadcast_recipients_total": broadcast_total,
            "today": _bot_pf_window_start_stats(conn, today_start, today_end_excl),
            "last_7_days": _bot_pf_window_start_stats(conn, week_start, today_end_excl),
            "last_30_days": _bot_pf_window_start_stats(conn, month_start, today_end_excl),
        }
    finally:
        conn.close()


def _bot_pf_list_broadcast_recipient_ids(db_path: str) -> list[int]:
    import sqlite3

    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        rows = conn.execute(
            """
            SELECT user_id FROM (
                SELECT user_id FROM chat_users
                UNION
                SELECT user_id FROM user_start_counts
            )
            ORDER BY user_id
            """
        ).fetchall()
        return [int(r[0]) for r in rows]
    finally:
        conn.close()


def _telegram_send_broadcast_plain_ok(token: str, chat_id: int, text: str) -> bool:
    payload = {"chat_id": chat_id, "text": (text or "")[:4096]}
    try:
        raw = _telegram_bot_api(token, "sendMessage", payload)
        return bool(raw.get("ok"))
    except Exception:
        log.exception("broadcast sendMessage failed chat_id=%s", chat_id)
        return False


_llm_config_bundle: tuple[float, float, int] | None = None
_ai_service: AIService | None = None


def get_ai_service() -> AIService:
    """Пересоздаёт LLM-клиент, если изменились config.json или .env (без ручного рестарта uvicorn)."""

    def _mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    global _llm_config_bundle, _ai_service
    bundle = (_mtime(_BACKEND_DIR / "config.json"), _mtime(_BACKEND_DIR / ".env"), CONFIG_LOADER_REVISION)
    if _ai_service is None or bundle != _llm_config_bundle:
        _llm_config_bundle = bundle
        _ai_service = AIService(load_config(_BACKEND_DIR / "config.json"))
    return _ai_service


class PhoneRequest(BaseModel):
    phone: str


class CodeRequest(BaseModel):
    phone: str
    code: str


class PasswordRequest(BaseModel):
    phone: str
    password: str


class SendMessageRequest(BaseModel):
    text: str


class SuggestRequest(BaseModel):
    dialog_id: int
    settings: dict[str, Any] | None = None
    context: list[dict[str, Any]] | None = None
    latest_incoming_text: str | None = None
    dialog_state: str | None = None
    excluded: list[str] | None = None
    focused_client_messages: list[str] | None = None


class AISettingsRequest(BaseModel):
    tone: str = "тепло и по делу, как живой менеджер в переписке"
    instruction: str = ""
    suggestions_count: int = 3


class WebSocketSendMessage(BaseModel):
    type: str
    dialog_id: int
    text: str


class AIFeedbackRequest(BaseModel):
    dialog_id: int
    suggestion_text: str
    intent: str | None = None
    action: str


class KnowledgeDocCreate(BaseModel):
    title: str = ""
    content: str


class BotBroadcastBody(BaseModel):
    text: str


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.connections:
            self.connections.remove(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale_connections: list[WebSocket] = []
        for connection in self.connections:
            try:
                await connection.send_json(payload)
            except Exception:
                stale_connections.append(connection)
        for stale in stale_connections:
            self.disconnect(stale)


config = load_config(_BACKEND_DIR / "config.json")
db = Database()
telegram_service = TelegramService(config)
ws_manager = ConnectionManager()
listener_registered = False
active_phone: str | None = None
sync_task: asyncio.Task[None] | None = None
ai_settings: dict[str, Any] = {
    "tone": "тепло и по делу, как живой менеджер в переписке",
    "instruction": "",
    "suggestions_count": 3,
}
ai_feedback_cache: dict[int, dict[str, list[str]]] = {}


def _session_owns_dialog(dialog: dict[str, Any] | None, account_phone: str | None) -> bool:
    if not dialog:
        return False
    if str(dialog.get("dialog_type") or "") == "bot_pf":
        return True
    phone = (account_phone or "").strip()
    if not phone:
        return False
    return str(dialog.get("account_phone") or "").strip() == phone


async def _require_dialog_access(dialog_id: int) -> dict[str, Any]:
    dialog = await db.get_dialog(dialog_id)
    if not _session_owns_dialog(dialog, active_phone):
        raise HTTPException(status_code=404, detail="Dialog not found")
    return dialog


def _map_auth_exception(exc: Exception) -> HTTPException:
    message = str(exc)
    normalized = message.lower()
    if "auth_key_duplicated" in normalized or "used under two different ip addresses" in normalized:
        return HTTPException(
            status_code=401,
            detail=(
                "Telegram-сессия стала недействительной: один и тот же session key использовался "
                "с разных IP одновременно. Остановите другие инстансы и войдите заново."
            ),
        )
    if "password is required" in message.lower() or "SessionPasswordNeededError" in message:
        return HTTPException(status_code=401, detail="Требуется пароль двухэтапной верификации Telegram")
    if "ApiIdInvalidError" in message or "api_id/api_hash combination is invalid" in message:
        return HTTPException(
            status_code=400,
            detail="Неверные TG_API_ID/TG_API_HASH в config.json",
        )
    if "phone" in message.lower():
        return HTTPException(status_code=400, detail="Некорректный номер телефона")
    if "all available options" in message.lower() or "resendcoderequest" in message.lower():
        return HTTPException(
            status_code=400,
            detail="Все доступные способы отправки кода (SMS, звонок) исчерпаны. Пожалуйста, попробуйте позже.",
        )
    return HTTPException(status_code=400, detail=message or "Ошибка авторизации Telegram")


async def _restore_active_session_if_possible() -> bool:
    if not active_phone:
        return False
    session_string = await db.get_session(active_phone)
    if not session_string:
        return False
    try:
        await telegram_service.restore(session_string)
        await telegram_service.on_new_message(handle_incoming_message)
        return True
    except Exception as exc:
        text = str(exc).lower()
        if "auth_key_duplicated" in text or "used under two different ip addresses" in text:
            await db.delete_session(active_phone)
        return False


def _sanitize_ai_settings(payload: dict[str, Any] | None) -> dict[str, Any]:
    source = payload or {}
    tone = str(source.get("tone") or ai_settings.get("tone") or "тепло и по делу, как живой менеджер в переписке").strip()
    instruction = str(source.get("instruction") or "").strip()
    try:
        suggestions_count = int(source.get("suggestions_count", ai_settings.get("suggestions_count", 3)))
    except (TypeError, ValueError):
        suggestions_count = int(ai_settings.get("suggestions_count", 3))
    return {
        "tone": tone[:120],
        "instruction": instruction[:800],
        "suggestions_count": max(1, min(5, suggestions_count)),
    }


def _build_dialogue_context(messages: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    for message in messages[-limit:]:
        text = str(message.get("text") or "").strip()
        if not text:
            continue
        from_me = bool(message.get("from_me"))
        turns.append(
            {
                "role": "assistant" if from_me else "client",
                "text": text,
                "from_me": from_me,
                "ts": message.get("created_at"),
            }
        )
    return turns


def _extract_latest_incoming_text(context: list[dict[str, Any]]) -> str:
    for turn in reversed(context):
        if not bool(turn.get("from_me")) and str(turn.get("text") or "").strip():
            return str(turn.get("text") or "").strip()
    return ""


def _knowledge_tokens(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]+", text) if len(t) > 2}


def _chunk_document_body(body: str, chunk_size: int = 900) -> list[str]:
    body = body.strip()
    if not body:
        return []
    parts: list[str] = []
    for block in re.split(r"\n{2,}", body):
        block = block.strip()
        if not block:
            continue
        start = 0
        while start < len(block):
            parts.append(block[start : start + chunk_size].strip())
            start += chunk_size
    return [p for p in parts if p]


def _chunk_pricing_relevance(chunk: str) -> int:
    """Насколько фрагмент похож на блок про деньги / тариф (для поднятия в RAG)."""
    if not str(chunk).strip():
        return 0
    c = chunk.lower()
    score = 0
    if "₽" in chunk:
        score += 6
    if re.search(r"\d+[.,]\d+\s*₽", chunk):
        score += 5
    for m in (
        "стоимость",
        "цена:",
        "цена ",
        "тариф",
        "бюджет",
        "за клик",
        "оплата",
        "руб.",
        " руб",
        "/день",
        "в день",
        "деньг",
    ):
        if m in c:
            score += 3
    if "q:" in c or "готовые ответы" in c or "ответ менеджера" in c:
        score += 2
    return min(score, 40)


async def _retrieve_business_knowledge(
    latest_client_message: str,
    context_turns: list[dict[str, Any]],
    *,
    max_chunks: int = 4,
    max_chars: int = 2600,
) -> tuple[str, dict[str, Any]]:
    docs = await db.list_business_knowledge()
    if not docs:
        return "", {"knowledge_docs": 0, "knowledge_chunks": 0}

    dialog_snippet = " ".join(str(t.get("text") or "") for t in context_turns[-4:])
    query_blob = f"{latest_client_message}\n{dialog_snippet}"[-2200:]
    pricing_intent = pricing_query_hint(query_blob)

    max_chunks_eff = min(6, max_chunks + 2) if pricing_intent else max_chunks
    max_chars_eff = min(4200, int(max_chars * 1.35)) if pricing_intent else max_chars

    query_tokens = _knowledge_tokens(query_blob)
    query_tokens |= _knowledge_tokens("бизнес компания услуги деятельность продукт предложение команда клиенты")
    if pricing_intent:
        query_tokens |= _knowledge_tokens(
            "стоимость цена цены тариф прайс бюджет оплата клик клики рубль рублей рублях "
            "стоит сколько день месяц"
        )

    scored: list[tuple[int, int, str, str]] = []
    for doc in docs:
        doc_id = int(doc["id"])
        title = str(doc.get("title") or "Бизнес").strip() or "Бизнес"
        for idx, chunk in enumerate(_chunk_document_body(str(doc.get("content") or ""))):
            token_overlap = len(query_tokens & _knowledge_tokens(chunk))
            rel = _chunk_pricing_relevance(chunk)
            boost = (min(rel, 16) * 4) if pricing_intent else 0
            rank = token_overlap + boost
            scored.append((rank, doc_id * 1000 + idx, title, chunk))

    scored.sort(key=lambda row: (-row[0], row[1]))

    selected: list[str] = []
    seen_fingerprints: set[str] = set()
    used_chars = 0

    def fingerprint(chunk: str) -> str:
        return re.sub(r"\s+", " ", chunk.strip())[:200]

    def try_add_block(block: str, chunk_plain: str) -> None:
        nonlocal used_chars
        fp = fingerprint(chunk_plain)
        if fp in seen_fingerprints:
            return
        if used_chars + len(block) > max_chars_eff:
            return
        seen_fingerprints.add(fp)
        selected.append(block)
        used_chars += len(block)

    if not pricing_intent:
        newest = docs[0]
        newest_title = str(newest.get("title") or "Бизнес").strip() or "Бизнес"
        for chunk in _chunk_document_body(str(newest.get("content") or ""))[:1]:
            try_add_block(f"### {newest_title}\n{chunk}", chunk)

    for rank, _, title, chunk in scored:
        block = f"### {title}\n{chunk}"
        try_add_block(block, chunk)
        if len(selected) >= max_chunks_eff:
            break

    if not selected and scored:
        for _, _, title, chunk in scored[:3]:
            block = f"### {title}\n{chunk}"
            try_add_block(block, chunk)

    merged = "\n\n---\n\n".join(selected)
    if pricing_intent and merged and "₽" not in merged and "руб" not in merged.lower():
        best_chunk: tuple[str, str] | None = None
        best_rel = 0
        for doc in docs:
            title = str(doc.get("title") or "Бизнес").strip() or "Бизнес"
            for chunk in _chunk_document_body(str(doc.get("content") or "")):
                rel = _chunk_pricing_relevance(chunk)
                if rel > best_rel:
                    best_rel = rel
                    best_chunk = (title, chunk)
        if best_chunk and best_rel > 0:
            t, ch = best_chunk
            try_add_block(f"### {t}\n{ch}", ch)

    merged = "\n\n---\n\n".join(selected)
    return merged, {
        "knowledge_docs": len(docs),
        "knowledge_chunks": len(selected),
        "knowledge_chars": len(merged),
        "knowledge_pricing_boost": pricing_intent,
    }


async def _maybe_seed_default_knowledge() -> None:
    """Если база знаний пуста — один раз подгружаем 12311.txt из корня проекта или из backend/."""
    docs = await db.list_business_knowledge()
    if docs:
        return
    for path in (_BACKEND_DIR.parent / "12311.txt", _BACKEND_DIR / "12311.txt"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if len(text) < 40:
            continue
        await db.add_business_knowledge("Скрипт и факты (12311)", text[:400000])
        return


async def _get_feedback_for_dialog(dialog_id: int) -> dict[str, list[str]]:
    state = ai_feedback_cache.get(dialog_id)
    if state:
        return state
    recent = await db.get_recent_ai_feedback(dialog_id, limit=10)
    accepted = [row["suggestion_text"] for row in recent if row.get("action") in {"send", "edit"}]
    rejected = [row["suggestion_text"] for row in recent if row.get("action") == "dismiss"]
    state = {"accepted": accepted[:5], "rejected": rejected[:5]}
    ai_feedback_cache[dialog_id] = state
    return state


async def handle_incoming_message(payload: dict[str, Any]) -> None:
    phone = (active_phone or "").strip()
    if not phone:
        return
    # Получаем информацию о пользователе из Telegram, чтобы сохранить имя
    name = "Chat"
    dialog_type = "unknown"
    is_bot = False
    if telegram_service.client:
        try:
            entity = await telegram_service.client.get_entity(payload["tg_id"])
            dialog_type = "user" if type(entity).__name__ == "User" else "other"
            is_bot = bool(getattr(entity, "bot", False))
            if dialog_type != "user" or is_bot:
                return
            if hasattr(entity, 'first_name') and entity.first_name:
                name = entity.first_name
                if hasattr(entity, 'last_name') and entity.last_name:
                    name += f" {entity.last_name}"
            elif hasattr(entity, 'title') and entity.title:
                name = entity.title
        except Exception:
            return

    await db.upsert_dialog(
        payload["tg_id"], name, dialog_type=dialog_type, is_bot=is_bot, account_phone=phone
    )
    dialog = await db.get_dialog_by_tg_id(payload["tg_id"], phone)
    if not dialog:
        return
    tg_message_id = payload.get("message_id")
    if isinstance(tg_message_id, int):
        if await db.message_exists(dialog["id"], tg_message_id):
            return

    message_kind = str(payload.get("message_kind") or "text").strip() or "text"
    if message_kind not in {"text", "photo"}:
        message_kind = "text"

    await db.save_message(
        dialog_id=dialog["id"],
        text=payload["text"],
        from_me=False,
        tg_message_id=tg_message_id if isinstance(tg_message_id, int) else None,
        message_kind=message_kind,
    )

    await ws_manager.broadcast(
        {
            "type": "new_message",
            "dialog_id": dialog["id"],
            "dialog": {
                "id": dialog["id"],
                "tg_id": dialog["tg_id"],
                "name": dialog["name"],
                "avatar": dialog.get("avatar"),
                "last_message": payload["text"],
            },
            "text": payload["text"],
            "from_me": False,
            "message_kind": message_kind,
        }
    )

    try:
        recent_messages = await db.get_messages(dialog["id"])
        context = _build_dialogue_context(recent_messages, limit=20)
        latest_incoming_text = _extract_latest_incoming_text(context)
        feedback, (knowledge_block, knowledge_meta) = await asyncio.gather(
            _get_feedback_for_dialog(dialog["id"]),
            _retrieve_business_knowledge(latest_incoming_text, context),
        )
        suggestions, meta = await get_ai_service().get_suggestions(
            context_turns=context,
            settings=ai_settings,
            latest_client_message=latest_incoming_text,
            dialog_state="incoming_event",
            feedback=feedback,
            business_knowledge=knowledge_block,
        )
        meta = {**meta, **knowledge_meta}
        primary = suggestions[0]["text"] if suggestions else ""
        await ws_manager.broadcast(
            {
                "type": "ai_suggestion",
                "dialog_id": dialog["id"],
                "suggestion": primary,
                "suggestions": suggestions,
                "meta": meta,
            }
        )
    except Exception:
        # Ошибка AI не должна ломать основной realtime-поток сообщений.
        pass


async def sync_incoming_messages() -> None:
    client = telegram_service.client
    if not client:
        return
    if not client.is_connected():
        try:
            await client.connect()
        except Exception:
            restored = await _restore_active_session_if_possible()
            if not restored:
                return
            client = telegram_service.client
            if not client:
                return

    phone = (active_phone or "").strip()
    if not phone:
        return
    async for tg_dialog in client.iter_dialogs(limit=30):
        if not tg_dialog.is_user:
            continue
        is_bot = bool(getattr(tg_dialog.entity, "bot", False))
        if is_bot:
            continue
        await db.upsert_dialog(
            int(tg_dialog.id),
            tg_dialog.name or "Без имени",
            dialog_type="user",
            is_bot=False,
            account_phone=phone,
        )
        dialog = await db.get_dialog_by_tg_id(int(tg_dialog.id), phone)
        if not dialog:
            continue

        recent_messages = await client.get_messages(tg_dialog.entity, limit=8)
        for message in reversed(recent_messages):
            if not message or message.out:
                continue
            is_photo = bool(getattr(message, "photo", None))
            text = (message.message or "").strip() or ("Фото" if is_photo else "")
            if not text:
                continue

            tg_message_id = int(message.id)
            if await db.message_exists(dialog["id"], tg_message_id):
                continue

            await handle_incoming_message(
                {
                    "tg_id": int(tg_dialog.id),
                    "message_id": tg_message_id,
                    "text": text,
                    "from_me": False,
                    "message_kind": "photo" if is_photo else "text",
                }
            )


async def sync_loop() -> None:
    while True:
        try:
            await sync_incoming_messages()
        except Exception:
            pass
        await asyncio.sleep(4)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global listener_registered, active_phone, sync_task
    await db.init()
    await _maybe_seed_default_knowledge()
    latest_session = await db.get_latest_session()
    if latest_session:
        phone, session_string = latest_session
        try:
            await telegram_service.restore(session_string)
            active_phone = phone
            await telegram_service.on_new_message(handle_incoming_message)
            listener_registered = True
            if sync_task is None or sync_task.done():
                sync_task = asyncio.create_task(sync_loop())
        except Exception as exc:
            text = str(exc).lower()
            if "auth_key_duplicated" in text or "used under two different ip addresses" in text:
                await db.delete_session(phone)
            # Сессия могла протухнуть, тогда пользователь переавторизуется вручную.
            pass
    try:
        yield
    finally:
        if sync_task and not sync_task.done():
            sync_task.cancel()
        if telegram_service.client and telegram_service.client.is_connected():
            await telegram_service.client.disconnect()


app = FastAPI(title="Telegram AI Panel API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/auth/phone")
async def auth_phone(request: PhoneRequest) -> dict[str, str]:
    try:
        await telegram_service.connect(request.phone)
    except Exception as exc:
        raise _map_auth_exception(exc) from exc
    return {"status": "code_sent"}


@app.post("/auth/code")
async def auth_code(request: CodeRequest) -> dict[str, str]:
    global listener_registered, active_phone, sync_task
    try:
        session_string = await telegram_service.verify(request.phone, request.code)
        await db.save_session(request.phone, session_string)
        active_phone = request.phone
        await telegram_service.on_new_message(handle_incoming_message)
        listener_registered = True
        if sync_task is None or sync_task.done():
            sync_task = asyncio.create_task(sync_loop())
    except Exception as exc:
        raise _map_auth_exception(exc) from exc
    return {"status": "authorized"}


@app.post("/auth/password")
async def auth_password(request: PasswordRequest) -> dict[str, str]:
    global listener_registered, active_phone, sync_task
    try:
        session_string = await telegram_service.verify_password(request.password)
        await db.save_session(request.phone, session_string)
        active_phone = request.phone
        await telegram_service.on_new_message(handle_incoming_message)
        listener_registered = True
        if sync_task is None or sync_task.done():
            sync_task = asyncio.create_task(sync_loop())
    except Exception as exc:
        raise _map_auth_exception(exc) from exc
    return {"status": "authorized"}


@app.post("/auth/restore")
async def auth_restore(request: PhoneRequest) -> dict[str, str]:
    global listener_registered, active_phone, sync_task
    session_string = await db.get_session(request.phone)
    if not session_string:
        raise HTTPException(status_code=404, detail="Сессия не найдена. Войдите заново.")

    try:
        await telegram_service.restore(session_string)
        active_phone = request.phone
        await telegram_service.on_new_message(handle_incoming_message)
        listener_registered = True
        if sync_task is None or sync_task.done():
            sync_task = asyncio.create_task(sync_loop())
    except Exception as exc:
        text = str(exc).lower()
        if "auth_key_duplicated" in text or "used under two different ip addresses" in text:
            await db.delete_session(request.phone)
        raise _map_auth_exception(exc) from exc

    return {"status": "authorized"}


@app.get("/dialogs")
async def dialogs() -> list[dict[str, Any]]:
    cfg = load_config(_BACKEND_DIR / "config.json")
    raw_path = (cfg.bot_pf_db_path or "").strip()
    if raw_path:
        bp = Path(raw_path).expanduser()
        if bp.is_file():
            await db.sync_bot_pf_dialogs(bp)
    return await db.get_user_dialogs(active_phone)


@app.get("/dialogs/bot-pf/stats")
async def dialogs_bot_pf_stats() -> dict[str, Any]:
    """Дубликат /ai/bot-stats — nginx часто не проксирует новые пути под /ai/, а /dialogs/ уже ходит в API."""
    return await _bot_pf_stats_payload()


@app.post("/dialogs/bot-pf/broadcast")
async def dialogs_bot_pf_broadcast(body: BotBroadcastBody) -> dict[str, Any]:
    return await _bot_pf_broadcast_execute(body)


@app.get("/dialogs/{dialog_id}")
async def dialog_messages(dialog_id: int) -> list[dict[str, Any]]:
    """Для bot_pf перед выдачей подтягиваем реплики из SQLite бота (иначе UI ждёт следующий опрос /dialogs)."""
    cfg = load_config(_BACKEND_DIR / "config.json")
    dialog = await _require_dialog_access(dialog_id)
    if str(dialog.get("dialog_type") or "") == "bot_pf":
        raw_path = (cfg.bot_pf_db_path or "").strip()
        if raw_path:
            bp = Path(raw_path).expanduser()
            if bp.is_file():
                await db.sync_bot_pf_dialogs(bp)
    return await db.get_messages(dialog_id)


@app.post("/dialogs/{dialog_id}/send")
async def send_dialog_message(dialog_id: int, request: SendMessageRequest) -> dict[str, str]:
    dialog = await _require_dialog_access(dialog_id)

    cfg = load_config(_BACKEND_DIR / "config.json")
    dialog_type = str(dialog.get("dialog_type") or "user")

    if dialog_type == "bot_pf":
        token = (cfg.bot_pf_bot_token or "").strip()
        if not token:
            raise HTTPException(
                status_code=503,
                detail="BOT_PF_BOT_TOKEN не задан — отправка ответов клиентам бота из панели недоступна",
            )
        real_uid = int(dialog["tg_id"]) - BOT_PF_TG_ID_OFFSET
        bp_db = (cfg.bot_pf_db_path or "").strip() or None
        if cfg.bot_pf_routing_admin_id is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Не задан админ для ответов клиента: укажи ADMIN_IDS или BOT_PF_ROUTING_ADMIN_ID "
                    "в bot_pf_client/.env (или BOT_PF_ROUTING_ADMIN_ID в config.json / env панели)."
                ),
            )
        if not bp_db:
            raise HTTPException(
                status_code=503,
                detail="Не найден путь к bot.db (BOT_PF_DB_PATH) — без него кнопка «Ответить» не свяжется с админом.",
            )
        try:
            sent_tg_message_id = await _send_bot_pf_message(
                token,
                real_uid,
                request.text,
                reply_label=cfg.bot_pf_reply_from_label,
                routing_admin_id=cfg.bot_pf_routing_admin_id,
                bot_db_path=bp_db,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Telegram Bot API: {exc}") from exc
        await db.save_message(
            dialog_id=dialog_id,
            text=request.text,
            from_me=True,
            tg_message_id=sent_tg_message_id,
            message_kind="text",
        )
        await ws_manager.broadcast(
            {
                "type": "new_message",
                "dialog_id": dialog_id,
                "dialog": {
                    "id": dialog["id"],
                    "tg_id": dialog["tg_id"],
                    "name": dialog["name"],
                    "avatar": dialog.get("avatar"),
                    "last_message": request.text,
                    "dialog_type": "bot_pf",
                },
                "text": request.text,
                "from_me": True,
                "message_kind": "text",
            }
        )
        return {"status": "sent"}

    sent_tg_message_id: int | None = None
    try:
        sent_tg_message_id = await telegram_service.send_message(chat_id=dialog["tg_id"], text=request.text)
    except Exception as exc:
        error_message = str(exc).lower()
        if (
            "not connected" in error_message
            or "disconnected" in error_message
            or "connection" in error_message
        ) and active_phone:
            session_string = await db.get_session(active_phone)
            if session_string:
                await telegram_service.restore(session_string)
                await telegram_service.on_new_message(handle_incoming_message)
                sent_tg_message_id = await telegram_service.send_message(chat_id=dialog["tg_id"], text=request.text)
            else:
                raise HTTPException(status_code=401, detail=f"Сессия не найдена: {str(exc)}") from exc
        else:
            raise HTTPException(status_code=500, detail=f"Не удалось отправить сообщение: {str(exc)}") from exc

    await db.save_message(
        dialog_id=dialog_id,
        text=request.text,
        from_me=True,
        tg_message_id=sent_tg_message_id,
        message_kind="text",
    )
    await ws_manager.broadcast(
        {
            "type": "new_message",
            "dialog_id": dialog_id,
            "dialog": {
                "id": dialog["id"],
                "tg_id": dialog["tg_id"],
                "name": dialog["name"],
                "avatar": dialog.get("avatar"),
                "last_message": request.text,
                "dialog_type": dialog_type,
            },
            "text": request.text,
            "from_me": True,
            "message_kind": "text",
        }
    )
    return {"status": "sent"}


@app.post("/dialogs/{dialog_id}/send_photo")
async def send_dialog_photo(
    dialog_id: int,
    caption: str | None = Form(None),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    dialog = await _require_dialog_access(dialog_id)

    dialog_type = str(dialog.get("dialog_type") or "user")
    if dialog_type == "bot_pf":
        raise HTTPException(
            status_code=400,
            detail="Для диалогов из бота отправка фото из панели не поддерживается — только текст.",
        )

    body = await file.read()
    if len(body) == 0:
        raise HTTPException(status_code=400, detail="Пустой файл")
    if len(body) > 8_000_000:
        raise HTTPException(status_code=400, detail="Файл слишком большой (макс. 8 МБ)")

    caption_clean = (caption or "").strip()
    display_text = caption_clean or "Фото"

    sent_tg_message_id: int | None = None
    try:
        sent_tg_message_id = await telegram_service.send_photo(
            chat_id=dialog["tg_id"],
            data=body,
            caption=caption_clean,
        )
    except Exception as exc:
        error_message = str(exc).lower()
        if (
            "not connected" in error_message
            or "disconnected" in error_message
            or "connection" in error_message
        ) and active_phone:
            session_string = await db.get_session(active_phone)
            if session_string:
                await telegram_service.restore(session_string)
                await telegram_service.on_new_message(handle_incoming_message)
                sent_tg_message_id = await telegram_service.send_photo(
                    chat_id=dialog["tg_id"],
                    data=body,
                    caption=caption_clean,
                )
            else:
                raise HTTPException(status_code=401, detail=f"Сессия не найдена: {str(exc)}") from exc
        else:
            raise HTTPException(status_code=500, detail=f"Не удалось отправить фото: {str(exc)}") from exc

    await db.save_message(
        dialog_id=dialog_id,
        text=display_text,
        from_me=True,
        tg_message_id=sent_tg_message_id,
        message_kind="photo",
    )
    await ws_manager.broadcast(
        {
            "type": "new_message",
            "dialog_id": dialog_id,
            "dialog": {
                "id": dialog["id"],
                "tg_id": dialog["tg_id"],
                "name": dialog["name"],
                "avatar": dialog.get("avatar"),
                "last_message": display_text,
            },
            "text": display_text,
            "from_me": True,
            "message_kind": "photo",
        }
    )
    return {"status": "sent", "tg_message_id": sent_tg_message_id}


@app.get("/dialogs/{dialog_id}/meta")
async def dialog_meta(dialog_id: int) -> dict[str, Any]:
    dialog = await _require_dialog_access(dialog_id)

    dialog_type = str(dialog.get("dialog_type") or "user")
    if dialog_type == "bot_pf":
        return {"is_online": None, "last_seen": "", "last_outgoing_read": None}

    runtime = await telegram_service.get_dialog_runtime_meta(int(dialog["tg_id"]))
    last_outgoing_tg_message_id = await db.get_last_outgoing_tg_message_id(dialog_id)
    read_outbox_max_id = runtime.get("read_outbox_max_id")

    is_read: bool | None = None
    if isinstance(last_outgoing_tg_message_id, int) and isinstance(read_outbox_max_id, int):
        is_read = read_outbox_max_id >= last_outgoing_tg_message_id

    return {
        "is_online": runtime.get("is_online"),
        "last_seen": runtime.get("last_seen"),
        "last_outgoing_read": is_read,
    }


@app.post("/ai/suggest")
async def suggest(request: SuggestRequest) -> dict[str, Any]:
    await _require_dialog_access(request.dialog_id)
    context = [turn for turn in (request.context or []) if str(turn.get("text") or "").strip()]
    if not context:
        messages = await db.get_messages(request.dialog_id)
        context = _build_dialogue_context(messages, limit=12)
    focused = [str(t).strip() for t in (request.focused_client_messages or []) if str(t).strip()][:12]
    latest_incoming_text = str(request.latest_incoming_text or "").strip() or _extract_latest_incoming_text(context)
    if focused:
        latest_incoming_text = focused[-1]
    knowledge_blob = "\n".join(focused) if focused else latest_incoming_text
    settings = _sanitize_ai_settings(request.settings) if request.settings else ai_settings
    feedback, (knowledge_block, knowledge_meta) = await asyncio.gather(
        _get_feedback_for_dialog(request.dialog_id),
        _retrieve_business_knowledge(knowledge_blob, context),
    )
    suggestions, meta = await get_ai_service().get_suggestions(
        context_turns=context,
        settings=settings,
        latest_client_message=latest_incoming_text,
        dialog_state=str(request.dialog_state or "manual_refresh"),
        excluded=request.excluded or [],
        feedback=feedback,
        business_knowledge=knowledge_block,
        focus_client_messages=focused if focused else None,
    )
    meta = {**meta, **knowledge_meta}
    return {"suggestion": suggestions[0]["text"] if suggestions else "", "suggestions": suggestions, "meta": meta}


async def _bot_pf_stats_payload() -> dict[str, Any]:
    cfg = load_config(_BACKEND_DIR / "config.json")
    raw = (cfg.bot_pf_db_path or "").strip()
    if not raw:
        raise HTTPException(status_code=503, detail="BOT_PF_DB_PATH не настроен — укажите путь к bot.db в config.json")
    p = Path(raw).expanduser()
    if not p.is_file():
        raise HTTPException(status_code=503, detail=f"Файл bot.db не найден: {p}")
    try:
        return await asyncio.to_thread(_bot_pf_sqlite_stats, str(p))
    except Exception as exc:
        log.exception("bot_pf_stats failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


async def _bot_pf_broadcast_execute(body: BotBroadcastBody) -> dict[str, Any]:
    cfg = load_config(_BACKEND_DIR / "config.json")
    token = (cfg.bot_pf_bot_token or "").strip()
    if not token:
        raise HTTPException(status_code=503, detail="BOT_PF_BOT_TOKEN не задан")
    raw = (cfg.bot_pf_db_path or "").strip()
    if not raw:
        raise HTTPException(status_code=503, detail="BOT_PF_DB_PATH не настроен")
    p = Path(raw).expanduser()
    if not p.is_file():
        raise HTTPException(status_code=503, detail=f"Файл bot.db не найден: {p}")

    text = (body.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Пустой текст рассылки")

    ids = await asyncio.to_thread(_bot_pf_list_broadcast_recipient_ids, str(p))
    if not ids:
        return {"sent": 0, "failed": 0, "total": 0, "note": "Нет получателей (chat_users и user_start_counts пусты)"}

    sem = asyncio.Semaphore(25)

    async def _one(uid: int) -> bool:
        async with sem:
            return await asyncio.to_thread(_telegram_send_broadcast_plain_ok, token, uid, text)

    results = await asyncio.gather(*(_one(u) for u in ids))
    sent = sum(1 for ok in results if ok)
    failed = len(results) - sent
    return {"sent": sent, "failed": failed, "total": len(ids)}


@app.get("/ai/llm")
async def ai_llm_status() -> dict[str, Any]:
    """Активный LLM после чтения config.json / .env (удобно проверить Mistral vs Cerebras)."""
    svc = get_ai_service()
    return {"provider": svc.provider, "model": svc.model, "client_configured": svc.client is not None}


@app.get("/ai/bot-stats")
async def ai_bot_stats() -> dict[str, Any]:
    """Статистика /start из bot.db плюс размер базы для рассылки (UTC-календарные окна)."""
    return await _bot_pf_stats_payload()


@app.post("/ai/bot-broadcast")
async def ai_bot_broadcast(body: BotBroadcastBody) -> dict[str, Any]:
    return await _bot_pf_broadcast_execute(body)


@app.get("/ai/settings")
async def get_ai_settings() -> dict[str, Any]:
    return ai_settings


@app.post("/ai/settings")
async def update_ai_settings(request: AISettingsRequest) -> dict[str, Any]:
    global ai_settings
    ai_settings = _sanitize_ai_settings(request.model_dump())
    return ai_settings


@app.get("/ai/knowledge")
async def list_knowledge() -> list[dict[str, Any]]:
    rows = await db.list_business_knowledge()
    return [
        {
            "id": row["id"],
            "title": row.get("title") or "",
            "preview": (str(row.get("content") or "")[:200] + ("…" if len(str(row.get("content") or "")) > 200 else "")),
            "created_at": row.get("created_at"),
        }
        for row in rows
    ]


@app.post("/ai/knowledge")
async def add_knowledge(request: KnowledgeDocCreate) -> dict[str, Any]:
    title = str(request.title or "").strip()[:200]
    content = str(request.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Текст документа пустой")
    if len(content) > 120_000:
        raise HTTPException(status_code=400, detail="Слишком большой текст (макс. 120000 символов)")
    doc_id = await db.add_business_knowledge(title, content)
    return {"id": doc_id, "title": title, "status": "saved"}


@app.delete("/ai/knowledge/{doc_id}")
async def delete_knowledge(doc_id: int) -> dict[str, str]:
    await db.delete_business_knowledge(doc_id)
    return {"status": "deleted"}


@app.post("/ai/feedback")
async def ai_feedback(request: AIFeedbackRequest) -> dict[str, str]:
    await _require_dialog_access(request.dialog_id)
    action = str(request.action or "").strip().lower()
    if action not in {"send", "edit", "dismiss"}:
        raise HTTPException(status_code=400, detail="action должен быть одним из: send, edit, dismiss")
    text = str(request.suggestion_text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="suggestion_text обязателен")

    state = ai_feedback_cache.setdefault(request.dialog_id, {"accepted": [], "rejected": []})
    bucket = "accepted" if action in {"send", "edit"} else "rejected"
    state[bucket].append(text)
    state[bucket] = state[bucket][-5:]

    await db.save_ai_feedback(
        dialog_id=request.dialog_id,
        suggestion_text=text,
        intent=str(request.intent or "").strip() or None,
        action=action,
    )
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        while True:
            payload = await websocket.receive_json()
            data = WebSocketSendMessage(**payload)
            if data.type == "send_message":
                await send_dialog_message(data.dialog_id, SendMessageRequest(text=data.text))
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
