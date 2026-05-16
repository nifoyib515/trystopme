import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "bot.db"

_db: sqlite3.Connection | None = None


def _get_db() -> sqlite3.Connection:
    """Одно соединение на процесс (раньше каждый with открывал/закрывал БД + CREATE TABLE)."""
    global _db
    if _db is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _db = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _db.execute("PRAGMA journal_mode=WAL")
        _db.execute("PRAGMA synchronous=NORMAL")
        _db.executescript(
            """
            CREATE TABLE IF NOT EXISTS admin_replies (
                admin_chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (admin_chat_id, message_id)
            );
            CREATE TABLE IF NOT EXISTS user_bot_messages (
                user_id INTEGER NOT NULL,
                user_message_id INTEGER NOT NULL,
                admin_chat_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, user_message_id)
            );
            CREATE TABLE IF NOT EXISTS admin_text_outbox (
                user_id INTEGER NOT NULL,
                admin_chat_id INTEGER NOT NULL,
                user_message_id INTEGER NOT NULL,
                body TEXT NOT NULL,
                PRIMARY KEY (user_id, admin_chat_id)
            );
            CREATE TABLE IF NOT EXISTS thread_pending (
                side TEXT NOT NULL,
                actor_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                PRIMARY KEY (side, actor_id)
            );
            CREATE TABLE IF NOT EXISTS chat_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                last_text TEXT,
                last_at INTEGER NOT NULL,
                unread INTEGER NOT NULL DEFAULT 0
            );

            -- Cabinet (FastAPI) tables
            CREATE TABLE IF NOT EXISTS cabinet_users (
                tg_user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                avatar_url TEXT,
                tariff_id TEXT,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cabinet_tariffs (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                projects_limit INTEGER NOT NULL,
                keys_per_project INTEGER NOT NULL DEFAULT 100,
                price_rub INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS cabinet_auth_tokens (
                token TEXT PRIMARY KEY,
                tg_user_id INTEGER,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                bound_at INTEGER,
                consumed_at INTEGER
            );

            CREATE TABLE IF NOT EXISTS cabinet_sessions (
                session_id TEXT PRIMARY KEY,
                tg_user_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cabinet_projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                site_url TEXT NOT NULL,
                keys_total INTEGER NOT NULL DEFAULT 100,
                status TEXT NOT NULL DEFAULT 'active',
                created_at INTEGER NOT NULL,
                updated_at INTEGER
            );

            CREATE TABLE IF NOT EXISTS cabinet_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_tg_user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                target_tg_user_id INTEGER,
                project_id INTEGER,
                meta_json TEXT,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cabinet_payments (
                id TEXT PRIMARY KEY,
                tg_user_id INTEGER NOT NULL,
                tariff_id TEXT NOT NULL,
                amount_rub INTEGER NOT NULL,
                status TEXT NOT NULL, -- pending | paid | canceled | failed
                provider TEXT NOT NULL, -- mock | yookassa
                provider_payment_id TEXT,
                confirmation_url TEXT,
                created_at INTEGER NOT NULL,
                paid_at INTEGER
            );

            INSERT OR IGNORE INTO cabinet_tariffs (id, title, projects_limit, keys_per_project, price_rub) VALUES
                ('t1_100_20k', '100 ключей', 1, 100, 20000),
                ('t2_200_30k', '2 проекта по 100 ключей', 2, 100, 30000);
            """
        )
        # Lightweight migrations for existing DBs
        _migrate_cabinet(_db)
        _migrate_bot_panel_messages(_db)
        _migrate_user_start_counts(_db)
        _migrate_bot_analytics(_db)
        _db.commit()
    return _db


def _has_column(c: sqlite3.Connection, table: str, column: str) -> bool:
    rows = c.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r[1] == column for r in rows)


def _migrate_bot_panel_messages(c: sqlite3.Connection) -> None:
    """Лог переписки для панели «чат с клиентами» (чатсклиентами)."""
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS bot_panel_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            from_admin INTEGER NOT NULL,
            body TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    c.execute(
        "CREATE INDEX IF NOT EXISTS idx_bot_panel_messages_user ON bot_panel_messages(user_id, id)"
    )


def _migrate_user_start_counts(c: sqlite3.Connection) -> None:
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS user_start_counts (
            user_id INTEGER PRIMARY KEY,
            count INTEGER NOT NULL DEFAULT 0
        )
        """
    )


def _migrate_bot_analytics(c: sqlite3.Connection) -> None:
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS bot_analytics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    c.execute("CREATE INDEX IF NOT EXISTS idx_bot_analytics_created ON bot_analytics(created_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_bot_analytics_user_evt ON bot_analytics(user_id, event)")


def record_bot_analytics(user_id: int, event: str) -> None:
    """Событие для статистики в панели (start, …)."""
    c = _get_db()
    c.execute(
        "INSERT INTO bot_analytics (user_id, event, created_at) VALUES (?, ?, ?)",
        (int(user_id), str(event)[:48], int(time.time())),
    )
    c.commit()


def list_broadcast_recipient_ids() -> list[int]:
    """Все user_id для рассылки: писали боту или хоть раз нажимали /start."""
    c = _get_db()
    rows = c.execute(
        """
        SELECT DISTINCT user_id FROM (
            SELECT user_id FROM chat_users
            UNION
            SELECT user_id FROM user_start_counts
        )
        ORDER BY user_id
        """
    ).fetchall()
    return [int(r[0]) for r in rows]


def bump_user_start_count(user_id: int) -> int:
    """Сколько раз пользователь нажал /start (без payload кабинета). Первый раз — 1, второй — 2, …"""
    c = _get_db()
    c.execute(
        """
        INSERT INTO user_start_counts (user_id, count) VALUES (?, 1)
        ON CONFLICT(user_id) DO UPDATE SET count = user_start_counts.count + 1
        """,
        (int(user_id),),
    )
    row = c.execute("SELECT count FROM user_start_counts WHERE user_id = ?", (int(user_id),)).fetchone()
    c.commit()
    return int(row[0]) if row else 1


def _migrate_cabinet(c: sqlite3.Connection) -> None:
    # cabinet_projects.updated_at (added later)
    if _has_column(c, "cabinet_projects", "updated_at") is False:
        c.execute("ALTER TABLE cabinet_projects ADD COLUMN updated_at INTEGER")
    # cabinet_projects.expires_at (subscription end timestamp)
    if _has_column(c, "cabinet_projects", "expires_at") is False:
        c.execute("ALTER TABLE cabinet_projects ADD COLUMN expires_at INTEGER")
    # cabinet_projects.tariff_id (tariff chosen for this project/subscription)
    if _has_column(c, "cabinet_projects", "tariff_id") is False:
        c.execute("ALTER TABLE cabinet_projects ADD COLUMN tariff_id TEXT")

    # Keep tariff titles stable (price is stored separately)
    c.execute("UPDATE cabinet_tariffs SET title = ? WHERE id = ?", ("100 ключей", "t1_100_20k"))
    c.execute("UPDATE cabinet_tariffs SET title = ? WHERE id = ?", ("2 проекта по 100 ключей", "t2_200_30k"))

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS cabinet_support_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_user_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_cabinet_support_tickets_user
        ON cabinet_support_tickets(tg_user_id)
        """
    )

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS cabinet_support_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id INTEGER NOT NULL,
            author TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_cabinet_support_messages_ticket
        ON cabinet_support_messages(ticket_id)
        """
    )
    rows = c.execute(
        """
        SELECT t.id, t.body, t.created_at FROM cabinet_support_tickets t
        WHERE NOT EXISTS (
            SELECT 1 FROM cabinet_support_messages m WHERE m.ticket_id = t.id
        )
        """
    ).fetchall()
    for tid, body, created in rows:
        c.execute(
            """
            INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
            VALUES (?, 'user', ?, ?)
            """,
            (int(tid), str(body), int(created)),
        )

    if _has_column(c, "cabinet_support_tickets", "guest_access_token") is False:
        c.execute("ALTER TABLE cabinet_support_tickets ADD COLUMN guest_access_token TEXT")
    c.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_cabinet_support_guest_token
        ON cabinet_support_tickets(guest_access_token)
        WHERE guest_access_token IS NOT NULL
        """
    )


# Зарезервировано для анонимных обращений (не настоящий Telegram id).
GUEST_TG_USER_ID = 0


def get_tariff_by_id(tariff_id: str) -> dict | None:
    c = _get_db()
    row = c.execute(
        "SELECT id, title, projects_limit, keys_per_project, price_rub FROM cabinet_tariffs WHERE id = ?",
        (str(tariff_id),),
    ).fetchone()
    if not row:
        return None
    tid, title, projects_limit, keys_per_project, price_rub = row
    return {
        "id": str(tid),
        "title": str(title),
        "projects_limit": int(projects_limit),
        "keys_per_project": int(keys_per_project),
        "price_rub": int(price_rub),
    }


def create_payment(
    *,
    payment_id: str,
    tg_user_id: int,
    tariff_id: str,
    amount_rub: int,
    provider: str,
    status: str = "pending",
    provider_payment_id: str | None = None,
    confirmation_url: str | None = None,
) -> None:
    c = _get_db()
    now = _now_ts()
    c.execute(
        """
        INSERT INTO cabinet_payments
          (id, tg_user_id, tariff_id, amount_rub, status, provider, provider_payment_id, confirmation_url, created_at, paid_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """,
        (
            str(payment_id),
            int(tg_user_id),
            str(tariff_id),
            int(amount_rub),
            str(status),
            str(provider),
            provider_payment_id,
            confirmation_url,
            int(now),
        ),
    )
    c.commit()


def set_payment_status(*, payment_id: str, status: str, paid: bool = False) -> bool:
    c = _get_db()
    now = _now_ts()
    status = str(status).strip().lower()
    paid_at = now if paid else None
    res = c.execute(
        "UPDATE cabinet_payments SET status = ?, paid_at = COALESCE(paid_at, ?) WHERE id = ?",
        (status, paid_at, str(payment_id)),
    )
    c.commit()
    return res.rowcount > 0


def get_payment(*, payment_id: str, tg_user_id: int | None = None) -> dict | None:
    c = _get_db()
    if tg_user_id is None:
        row = c.execute(
            """
            SELECT id, tg_user_id, tariff_id, amount_rub, status, provider, provider_payment_id,
                   confirmation_url, created_at, paid_at
            FROM cabinet_payments
            WHERE id = ?
            """,
            (str(payment_id),),
        ).fetchone()
    else:
        row = c.execute(
            """
            SELECT id, tg_user_id, tariff_id, amount_rub, status, provider, provider_payment_id,
                   confirmation_url, created_at, paid_at
            FROM cabinet_payments
            WHERE id = ? AND tg_user_id = ?
            """,
            (str(payment_id), int(tg_user_id)),
        ).fetchone()
    if not row:
        return None
    (
        pid,
        uid,
        tariff_id,
        amount_rub,
        status,
        provider,
        provider_payment_id,
        confirmation_url,
        created_at,
        paid_at,
    ) = row
    return {
        "id": str(pid),
        "tg_user_id": int(uid),
        "tariff_id": str(tariff_id),
        "amount_rub": int(amount_rub),
        "status": str(status),
        "provider": str(provider),
        "provider_payment_id": provider_payment_id,
        "confirmation_url": confirmation_url,
        "created_at": int(created_at),
        "paid_at": int(paid_at) if paid_at is not None else None,
    }


def save_admin_thread(admin_chat_id: int, message_id: int, user_id: int) -> None:
    c = _get_db()
    c.execute(
        "INSERT OR REPLACE INTO admin_replies (admin_chat_id, message_id, user_id) VALUES (?, ?, ?)",
        (admin_chat_id, message_id, user_id),
    )
    c.commit()


def get_user_for_admin_reply(admin_chat_id: int, reply_to_message_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        "SELECT user_id FROM admin_replies WHERE admin_chat_id = ? AND message_id = ?",
        (admin_chat_id, reply_to_message_id),
    ).fetchone()
    return int(row[0]) if row else None


def save_user_bot_message(user_id: int, user_message_id: int, admin_chat_id: int) -> None:
    c = _get_db()
    c.execute(
        """
        INSERT OR REPLACE INTO user_bot_messages (user_id, user_message_id, admin_chat_id)
        VALUES (?, ?, ?)
        """,
        (user_id, user_message_id, admin_chat_id),
    )
    c.commit()


def get_admin_for_user_reply_to_bot(user_id: int, reply_to_message_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        """
        SELECT admin_chat_id FROM user_bot_messages
        WHERE user_id = ? AND user_message_id = ?
        """,
        (user_id, reply_to_message_id),
    ).fetchone()
    return int(row[0]) if row else None


def get_text_outbox(user_id: int, admin_chat_id: int) -> tuple[int, str] | None:
    c = _get_db()
    row = c.execute(
        """
        SELECT user_message_id, body FROM admin_text_outbox
        WHERE user_id = ? AND admin_chat_id = ?
        """,
        (user_id, admin_chat_id),
    ).fetchone()
    if not row:
        return None
    return int(row[0]), str(row[1])


def set_text_outbox(user_id: int, admin_chat_id: int, user_message_id: int, body: str) -> None:
    c = _get_db()
    c.execute(
        """
        INSERT OR REPLACE INTO admin_text_outbox
        (user_id, admin_chat_id, user_message_id, body) VALUES (?, ?, ?, ?)
        """,
        (user_id, admin_chat_id, user_message_id, body),
    )
    c.commit()


def clear_text_outbox(user_id: int, admin_chat_id: int) -> None:
    c = _get_db()
    c.execute(
        "DELETE FROM admin_text_outbox WHERE user_id = ? AND admin_chat_id = ?",
        (user_id, admin_chat_id),
    )
    c.commit()


def clear_all_text_outboxes_for_user(user_id: int) -> None:
    c = _get_db()
    c.execute("DELETE FROM admin_text_outbox WHERE user_id = ?", (user_id,))
    c.commit()


def set_pending_admin_reply(admin_chat_id: int, target_user_id: int) -> None:
    c = _get_db()
    c.execute(
        "INSERT OR REPLACE INTO thread_pending (side, actor_id, target_id) VALUES ('admin', ?, ?)",
        (admin_chat_id, target_user_id),
    )
    c.commit()


def pop_pending_admin_reply(admin_chat_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        "SELECT target_id FROM thread_pending WHERE side = 'admin' AND actor_id = ?",
        (admin_chat_id,),
    ).fetchone()
    if not row:
        return None
    tid = int(row[0])
    c.execute("DELETE FROM thread_pending WHERE side = 'admin' AND actor_id = ?", (admin_chat_id,))
    c.commit()
    return tid


def set_pending_user_reply(user_id: int, admin_chat_id: int) -> None:
    c = _get_db()
    c.execute(
        "INSERT OR REPLACE INTO thread_pending (side, actor_id, target_id) VALUES ('user', ?, ?)",
        (user_id, admin_chat_id),
    )
    c.commit()


def pop_pending_user_reply(user_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        "SELECT target_id FROM thread_pending WHERE side = 'user' AND actor_id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return None
    aid = int(row[0])
    c.execute("DELETE FROM thread_pending WHERE side = 'user' AND actor_id = ?", (user_id,))
    c.commit()
    return aid


def clear_pending_admin_reply(admin_chat_id: int) -> None:
    c = _get_db()
    c.execute("DELETE FROM thread_pending WHERE side = 'admin' AND actor_id = ?", (admin_chat_id,))
    c.commit()


def clear_pending_user_reply(user_id: int) -> None:
    c = _get_db()
    c.execute("DELETE FROM thread_pending WHERE side = 'user' AND actor_id = ?", (user_id,))
    c.commit()


def get_pending_admin_reply(admin_chat_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        "SELECT target_id FROM thread_pending WHERE side = 'admin' AND actor_id = ?",
        (admin_chat_id,),
    ).fetchone()
    return int(row[0]) if row else None


def get_pending_user_reply(user_id: int) -> int | None:
    c = _get_db()
    row = c.execute(
        "SELECT target_id FROM thread_pending WHERE side = 'user' AND actor_id = ?",
        (user_id,),
    ).fetchone()
    return int(row[0]) if row else None


def append_bot_panel_message(user_id: int, from_admin: bool, body: str) -> None:
    """Дублирует реплики в SQLite для синка с панелью чатсклиентами."""
    text = (body or "").strip()
    if not text:
        return
    c = _get_db()
    now = int(time.time())
    c.execute(
        """
        INSERT INTO bot_panel_messages (user_id, from_admin, body, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (int(user_id), 1 if from_admin else 0, text[:8000], now),
    )
    c.commit()


# ---------------- chat_users (для админ-панели) ----------------

def upsert_chat_user(
    user_id: int,
    username: str | None,
    full_name: str | None,
    last_text: str | None,
    *,
    unread_inc: int = 0,
) -> None:
    c = _get_db()
    now = int(time.time())
    c.execute(
        """
        INSERT INTO chat_users (user_id, username, full_name, last_text, last_at, unread)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            full_name = excluded.full_name,
            last_text = excluded.last_text,
            last_at = excluded.last_at,
            unread = chat_users.unread + ?
        """,
        (user_id, username, full_name, last_text, now, max(unread_inc, 0), max(unread_inc, 0)),
    )
    c.commit()


def mark_chat_read(user_id: int) -> None:
    c = _get_db()
    c.execute("UPDATE chat_users SET unread = 0 WHERE user_id = ?", (user_id,))
    c.commit()


def list_recent_chats(limit: int = 20) -> list[dict]:
    c = _get_db()
    rows = c.execute(
        """
        SELECT user_id, username, full_name, last_text, last_at, unread
        FROM chat_users
        ORDER BY last_at DESC
        LIMIT ?
        """,
        (int(limit),),
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        out.append(
            {
                "user_id": int(r[0]),
                "username": r[1],
                "full_name": r[2],
                "last_text": r[3],
                "last_at": int(r[4] or 0),
                "unread": int(r[5] or 0),
            }
        )
    return out


def get_chat_user(user_id: int) -> dict | None:
    c = _get_db()
    row = c.execute(
        "SELECT user_id, username, full_name, last_text, last_at, unread FROM chat_users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "user_id": int(row[0]),
        "username": row[1],
        "full_name": row[2],
        "last_text": row[3],
        "last_at": int(row[4] or 0),
        "unread": int(row[5] or 0),
    }


# ---------------- Cabinet helpers ----------------

def _now_ts() -> int:
    return int(time.time())


def create_cabinet_auth_token(ttl_seconds: int = 3600) -> str:
    """Создаёт одноразовый токен для входа в кабинет через Telegram (/start <token>)."""
    c = _get_db()
    now = _now_ts()
    expires_at = now + int(ttl_seconds)

    # token_urlsafe -> безопасная строка для deep-link
    for _ in range(5):
        token = secrets.token_urlsafe(32)
        try:
            c.execute(
                """
                INSERT INTO cabinet_auth_tokens (token, tg_user_id, created_at, expires_at, bound_at, consumed_at)
                VALUES (?, NULL, ?, ?, NULL, NULL)
                """,
                (token, now, expires_at),
            )
            c.commit()
            return token
        except sqlite3.IntegrityError:
            continue
    raise RuntimeError("Unable to create cabinet auth token (collision).")


def bind_cabinet_token(
    token: str,
    tg_user_id: int,
    *,
    username: str | None = None,
    full_name: str | None = None,
    avatar_url: str | None = None,
) -> bool:
    """Бот принимает /start <token> и биндинг токена к tg_user_id."""
    c = _get_db()
    now = _now_ts()

    row = c.execute(
        """
        SELECT token, tg_user_id, expires_at, consumed_at
        FROM cabinet_auth_tokens
        WHERE token = ?
        """,
        (token,),
    ).fetchone()
    if not row:
        return False

    _token, bound_user_id, expires_at, consumed_at = row
    if expires_at < now:
        return False
    if consumed_at is not None:
        return False

    # Токен может быть не привязан, либо уже привязан к тому же пользователю (повторный /start)
    if bound_user_id is not None and int(bound_user_id) != int(tg_user_id):
        return False

    # upsert user profile
    c.execute(
        """
        INSERT INTO cabinet_users (tg_user_id, username, full_name, avatar_url, tariff_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, NULL, ?, ?)
        ON CONFLICT(tg_user_id) DO UPDATE SET
          username=excluded.username,
          full_name=excluded.full_name,
          avatar_url=excluded.avatar_url,
          updated_at=excluded.updated_at
        """,
        (tg_user_id, username, full_name, avatar_url, now, now),
    )

    c.execute(
        """
        UPDATE cabinet_auth_tokens
        SET tg_user_id = ?, bound_at = ?
        WHERE token = ? AND expires_at >= ? AND consumed_at IS NULL
        """,
        (tg_user_id, now, token, now),
    )
    c.commit()
    return True


def consume_cabinet_token(token: str, session_ttl_seconds: int = 86400) -> tuple[int, str] | None:
    """Меняет токен на session (для авторизации кабинета)."""
    c = _get_db()
    now = _now_ts()

    row = c.execute(
        """
        SELECT token, tg_user_id, expires_at, consumed_at
        FROM cabinet_auth_tokens
        WHERE token = ?
        """,
        (token,),
    ).fetchone()
    if not row:
        return None

    _token, tg_user_id, expires_at, consumed_at = row
    if expires_at < now:
        return None
    if consumed_at is not None or tg_user_id is None:
        return None

    session_expires = now + int(session_ttl_seconds)
    for _ in range(5):
        session_id = secrets.token_urlsafe(32)
        try:
            c.execute(
                """
                INSERT INTO cabinet_sessions (session_id, tg_user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, int(tg_user_id), now, session_expires),
            )
            c.execute(
                "UPDATE cabinet_auth_tokens SET consumed_at = ? WHERE token = ?",
                (now, token),
            )
            c.commit()
            return int(tg_user_id), session_id
        except sqlite3.IntegrityError:
            continue

    return None


def get_cabinet_me(tg_user_id: int) -> dict | None:
    c = _get_db()
    row = c.execute(
        """
        SELECT u.tg_user_id, u.username, u.full_name, u.avatar_url, u.tariff_id,
               t.title, t.projects_limit, t.keys_per_project, t.price_rub,
               COUNT(p.id) AS projects_active
        FROM cabinet_users u
        LEFT JOIN cabinet_tariffs t ON t.id = u.tariff_id
        LEFT JOIN cabinet_projects p
               ON p.tg_user_id = u.tg_user_id AND p.status = 'active'
        WHERE u.tg_user_id = ?
        GROUP BY u.tg_user_id
        """,
        (int(tg_user_id),),
    ).fetchone()
    if not row:
        return None

    (
        _tg_user_id,
        username,
        full_name,
        avatar_url,
        tariff_id,
        tariff_title,
        projects_limit,
        keys_per_project,
        price_rub,
        projects_active,
    ) = row

    projects = c.execute(
        """
        SELECT id, title, site_url, keys_total, status, created_at, expires_at, tariff_id
        FROM cabinet_projects
        WHERE tg_user_id = ?
        ORDER BY created_at DESC
        """,
        (int(tg_user_id),),
    ).fetchall()

    return {
        "tg_user_id": int(_tg_user_id),
        "username": username,
        "full_name": full_name,
        "avatar_url": avatar_url,
        "tariff": (
            None
            if tariff_id is None
            else {
                "id": tariff_id,
                "title": tariff_title,
                "projects_limit": projects_limit,
                "keys_per_project": keys_per_project,
                "price_rub": price_rub,
                "projects_active": int(projects_active or 0),
            }
        ),
        "projects": [
            {
                "id": int(pid),
                "title": title,
                "site_url": site_url,
                "keys_total": int(keys_total),
                "status": status,
                "created_at": int(created_at),
                "expires_at": int(expires_at) if expires_at is not None else None,
                "tariff_id": str(p_tariff_id) if p_tariff_id is not None else None,
            }
            for (pid, title, site_url, keys_total, status, created_at, expires_at, p_tariff_id) in projects
        ],
    }


def set_cabinet_tariff(tg_user_id: int, tariff_id: str) -> bool:
    c = _get_db()
    now = _now_ts()
    res = c.execute(
        "UPDATE cabinet_users SET tariff_id = ?, updated_at = ? WHERE tg_user_id = ?",
        (tariff_id, now, int(tg_user_id)),
    )
    c.commit()
    return res.rowcount > 0


def list_cabinet_users(limit: int = 200, offset: int = 0) -> list[dict]:
    c = _get_db()
    rows = c.execute(
        """
        SELECT u.tg_user_id, u.username, u.full_name, u.tariff_id, t.title, u.updated_at
        FROM cabinet_users u
        LEFT JOIN cabinet_tariffs t ON t.id = u.tariff_id
        ORDER BY u.updated_at DESC
        LIMIT ? OFFSET ?
        """,
        (int(limit), int(offset)),
    ).fetchall()
    out: list[dict] = []
    for (uid, username, full_name, tariff_id, tariff_title, updated_at) in rows:
        out.append(
            {
                "tg_user_id": int(uid),
                "username": username,
                "full_name": full_name,
                "tariff_id": tariff_id,
                "tariff_title": tariff_title,
                "updated_at": int(updated_at),
            }
        )
    return out


def admin_create_cabinet_project(
    *,
    target_user_id: int,
    title: str,
    site_url: str,
    expires_at: int | None = None,
    tariff_id: str | None = None,
    status: str = "active",
) -> int | None:
    """Создаёт проект (1 проект = 100 ключей) для конкретного user_id. Лимитов нет."""
    c = _get_db()
    target_user_id = int(target_user_id)

    # пользователь должен существовать (появляется после входа в кабинет)
    user_row = c.execute(
        "SELECT 1 FROM cabinet_users WHERE tg_user_id = ?",
        (target_user_id,),
    ).fetchone()
    if not user_row:
        return None

    now = _now_ts()
    cur = c.execute(
        """
        INSERT INTO cabinet_projects (tg_user_id, title, site_url, keys_total, status, created_at, updated_at, expires_at, tariff_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            target_user_id,
            title,
            site_url,
            100,
            status,
            now,
            now,
            int(expires_at) if expires_at is not None else None,
            str(tariff_id) if tariff_id is not None else None,
        ),
    )
    c.commit()
    return int(cur.lastrowid) if cur.lastrowid else None


def admin_invite_user(*, target_user_id: int) -> bool:
    """Создаёт пользователя-заглушку по tg_user_id (чтобы можно было создавать проекты до первого входа)."""
    c = _get_db()
    now = _now_ts()
    target_user_id = int(target_user_id)
    c.execute(
        """
        INSERT INTO cabinet_users (tg_user_id, username, full_name, avatar_url, tariff_id, created_at, updated_at)
        VALUES (?, NULL, NULL, NULL, NULL, ?, ?)
        ON CONFLICT(tg_user_id) DO UPDATE SET updated_at = excluded.updated_at
        """,
        (target_user_id, now, now),
    )
    c.commit()
    return True


def admin_update_project(
    *,
    project_id: int,
    title: str | None = None,
    site_url: str | None = None,
    expires_at: int | None = None,
    tariff_id: str | None = None,
) -> bool:
    c = _get_db()
    now = _now_ts()
    fields: list[str] = []
    params: list[object] = []
    if title is not None:
        fields.append("title = ?")
        params.append(title)
    if site_url is not None:
        fields.append("site_url = ?")
        params.append(site_url)
    if expires_at is not None:
        fields.append("expires_at = ?")
        params.append(int(expires_at))
    if tariff_id is not None:
        fields.append("tariff_id = ?")
        params.append(str(tariff_id))
    if not fields:
        return False
    fields.append("updated_at = ?")
    params.append(now)
    params.append(int(project_id))
    q = f"UPDATE cabinet_projects SET {', '.join(fields)} WHERE id = ?"
    res = c.execute(q, tuple(params))
    c.commit()
    return res.rowcount > 0


def admin_set_project_status(*, project_id: int, status: str) -> bool:
    c = _get_db()
    now = _now_ts()
    status = str(status).strip().lower()
    if status not in {"active", "paused", "deleted"}:
        return False
    res = c.execute(
        "UPDATE cabinet_projects SET status = ?, updated_at = ? WHERE id = ?",
        (status, now, int(project_id)),
    )
    c.commit()
    return res.rowcount > 0


def list_projects_for_user(tg_user_id: int) -> list[dict]:
    c = _get_db()
    rows = c.execute(
        """
        SELECT id, title, site_url, keys_total, status, created_at, COALESCE(updated_at, created_at), expires_at, tariff_id
        FROM cabinet_projects
        WHERE tg_user_id = ?
        ORDER BY created_at DESC
        """,
        (int(tg_user_id),),
    ).fetchall()
    out: list[dict] = []
    for pid, title, site_url, keys_total, status, created_at, updated_at, expires_at, tariff_id in rows:
        out.append(
            {
                "id": int(pid),
                "title": str(title),
                "site_url": str(site_url),
                "keys_total": int(keys_total),
                "status": str(status),
                "created_at": int(created_at),
                "updated_at": int(updated_at),
                "expires_at": int(expires_at) if expires_at is not None else None,
                "tariff_id": str(tariff_id) if tariff_id is not None else None,
            }
        )
    return out


def list_cabinet_users_with_active_subscriptions(*, q: str, limit: int = 200, offset: int = 0) -> list[dict]:
    """
    Users that have at least one non-deleted project with a non-expired expires_at.
    Used for admin right-side list "added users".
    """
    c = _get_db()
    now = _now_ts()
    q = (q or "").strip()
    like = f"%{q.lower()}%"
    rows = c.execute(
        """
        SELECT u.tg_user_id, u.username, u.full_name, u.tariff_id, t.title, u.updated_at,
               COUNT(p.id) as projects_count,
               MAX(p.expires_at) as max_expires_at
        FROM cabinet_users u
        LEFT JOIN cabinet_tariffs t ON t.id = u.tariff_id
        JOIN cabinet_projects p ON p.tg_user_id = u.tg_user_id
        WHERE p.status != 'deleted'
          AND (p.expires_at IS NULL OR p.expires_at > ?)
          AND (
                ? = ''
                OR CAST(u.tg_user_id AS TEXT) LIKE ?
                OR LOWER(COALESCE(u.username,'')) LIKE ?
                OR LOWER(COALESCE(u.full_name,'')) LIKE ?
              )
        GROUP BY u.tg_user_id
        ORDER BY max_expires_at ASC
        LIMIT ? OFFSET ?
        """,
        (int(now), q, like, like, like, int(limit), int(offset)),
    ).fetchall()
    out: list[dict] = []
    for (uid, username, full_name, tariff_id, tariff_title, updated_at, projects_count, max_expires_at) in rows:
        out.append(
            {
                "tg_user_id": int(uid),
                "username": username,
                "full_name": full_name,
                "tariff_id": tariff_id,
                "tariff_title": tariff_title,
                "updated_at": int(updated_at),
                "projects_count": int(projects_count or 0),
                "max_expires_at": int(max_expires_at) if max_expires_at is not None else None,
            }
        )
    return out


def list_cabinet_users_search(*, q: str, limit: int = 200, offset: int = 0) -> list[dict]:
    q = (q or "").strip()
    if not q:
        return list_cabinet_users(limit=limit, offset=offset)
    c = _get_db()
    like = f"%{q.lower()}%"
    rows = c.execute(
        """
        SELECT u.tg_user_id, u.username, u.full_name, u.tariff_id, t.title, u.updated_at
        FROM cabinet_users u
        LEFT JOIN cabinet_tariffs t ON t.id = u.tariff_id
        WHERE CAST(u.tg_user_id AS TEXT) LIKE ?
           OR LOWER(COALESCE(u.username,'')) LIKE ?
           OR LOWER(COALESCE(u.full_name,'')) LIKE ?
        ORDER BY u.updated_at DESC
        LIMIT ? OFFSET ?
        """,
        (like, like, like, int(limit), int(offset)),
    ).fetchall()
    out: list[dict] = []
    for (uid, username, full_name, tariff_id, tariff_title, updated_at) in rows:
        out.append(
            {
                "tg_user_id": int(uid),
                "username": username,
                "full_name": full_name,
                "tariff_id": tariff_id,
                "tariff_title": tariff_title,
                "updated_at": int(updated_at),
            }
        )
    return out


def get_cabinet_user_for_session(session_id: str) -> int | None:
    c = _get_db()
    now = _now_ts()
    row = c.execute(
        """
        SELECT tg_user_id, expires_at
        FROM cabinet_sessions
        WHERE session_id = ?
        """,
        (session_id,),
    ).fetchone()
    if not row:
        return None
    tg_user_id, expires_at = row
    if expires_at < now:
        return None
    return int(tg_user_id)


def list_cabinet_tariffs() -> list[dict]:
    c = _get_db()
    rows = c.execute(
        """
        SELECT id, title, projects_limit, keys_per_project, price_rub
        FROM cabinet_tariffs
        ORDER BY projects_limit ASC
        """
    ).fetchall()
    out: list[dict] = []
    for tariff_id, title, projects_limit, keys_per_project, price_rub in rows:
        out.append(
            {
                "id": str(tariff_id),
                "title": str(title),
                "projects_limit": int(projects_limit),
                "keys_per_project": int(keys_per_project),
                "price_rub": int(price_rub),
            }
        )
    return out


class SupportTicketClosedError(Exception):
    """Пользователь не может писать в закрытый тикет."""


def _sanitize_support_text(s: str) -> str:
    """Убирает NUL и проблемные символы из текста поддержки."""
    return (s or "").replace("\x00", "").replace("\ufeff", "")


def create_support_ticket(tg_user_id: int, subject: str, body: str) -> int:
    """Создаёт тикет поддержки в SQLite (кабинет)."""
    subject = _sanitize_support_text(subject).strip()
    body = _sanitize_support_text(body).strip()
    if not subject or not body:
        raise ValueError("empty")
    subject = subject[:500]
    body = body[:20000]
    c = _get_db()
    now = _now_ts()
    cur = c.execute(
        """
        INSERT INTO cabinet_support_tickets (tg_user_id, guest_access_token, subject, body, status, created_at, updated_at)
        VALUES (?, NULL, ?, ?, 'open', ?, ?)
        """,
        (int(tg_user_id), subject, body, now, now),
    )
    tid = int(cur.lastrowid)
    c.execute(
        """
        INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
        VALUES (?, 'user', ?, ?)
        """,
        (tid, body, now),
    )
    c.commit()
    return tid


def create_guest_support_ticket(subject: str, body: str) -> tuple[int, str]:
    """Анонимный тикет (без входа в кабинет). Возвращает (id, guest_access_token)."""
    subject = _sanitize_support_text(subject).strip()
    body = _sanitize_support_text(body).strip()
    if not subject or not body:
        raise ValueError("empty")
    subject = subject[:500]
    body = body[:20000]
    c = _get_db()
    now = _now_ts()
    for _ in range(10):
        token = secrets.token_urlsafe(24)
        try:
            cur = c.execute(
                """
                INSERT INTO cabinet_support_tickets
                (tg_user_id, guest_access_token, subject, body, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'open', ?, ?)
                """,
                (GUEST_TG_USER_ID, token, subject, body, now, now),
            )
            tid = int(cur.lastrowid)
            c.execute(
                """
                INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
                VALUES (?, 'user', ?, ?)
                """,
                (tid, body, now),
            )
            c.commit()
            return tid, token
        except sqlite3.IntegrityError:
            c.rollback()
            continue
    raise RuntimeError("guest ticket create failed")


def list_support_tickets_for_user(tg_user_id: int, limit: int = 100) -> list[dict[str, Any]]:
    if int(tg_user_id) == GUEST_TG_USER_ID:
        return []
    c = _get_db()
    rows = c.execute(
        """
        SELECT id, subject, status, created_at, updated_at
        FROM cabinet_support_tickets
        WHERE tg_user_id = ? AND guest_access_token IS NULL
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (int(tg_user_id), int(limit)),
    ).fetchall()
    return [
        {
            "id": int(r[0]),
            "subject": str(r[1]),
            "status": str(r[2]),
            "created_at": int(r[3]),
            "updated_at": int(r[4]),
        }
        for r in rows
    ]


def append_support_message_user(ticket_id: int, tg_user_id: int, body: str) -> int | None:
    """Сообщение от пользователя в тикете. Возвращает id строки или None, если тикет не найден / не ваш."""
    body = _sanitize_support_text(body).strip()
    if not body:
        raise ValueError("empty")
    body = body[:20000]
    c = _get_db()
    row = c.execute(
        """
        SELECT id, status FROM cabinet_support_tickets
        WHERE id = ? AND tg_user_id = ? AND guest_access_token IS NULL
        """,
        (int(ticket_id), int(tg_user_id)),
    ).fetchone()
    if not row:
        return None
    if str(row[1]).strip().lower() != "open":
        raise SupportTicketClosedError
    now = _now_ts()
    cur = c.execute(
        """
        INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
        VALUES (?, 'user', ?, ?)
        """,
        (int(ticket_id), body, now),
    )
    c.execute(
        "UPDATE cabinet_support_tickets SET updated_at = ? WHERE id = ?",
        (now, int(ticket_id)),
    )
    c.commit()
    return int(cur.lastrowid)


def append_support_message_support(ticket_id: int, body: str) -> int | None:
    """Ответ поддержки (админ API)."""
    body = _sanitize_support_text(body).strip()
    if not body:
        raise ValueError("empty")
    body = body[:20000]
    c = _get_db()
    row = c.execute(
        "SELECT id FROM cabinet_support_tickets WHERE id = ?",
        (int(ticket_id),),
    ).fetchone()
    if not row:
        return None
    now = _now_ts()
    cur = c.execute(
        """
        INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
        VALUES (?, 'support', ?, ?)
        """,
        (int(ticket_id), body, now),
    )
    c.execute(
        "UPDATE cabinet_support_tickets SET updated_at = ? WHERE id = ?",
        (now, int(ticket_id)),
    )
    c.commit()
    return int(cur.lastrowid)


def admin_toggle_support_ticket_status(ticket_id: int) -> str | None:
    """open ↔ closed. Любой статус кроме open считается «закрытым» и переключается в open."""
    c = _get_db()
    row = c.execute(
        "SELECT status FROM cabinet_support_tickets WHERE id = ?",
        (int(ticket_id),),
    ).fetchone()
    if not row:
        return None
    current = str(row[0]).strip().lower()
    new_status = "closed" if current == "open" else "open"
    now = _now_ts()
    c.execute(
        "UPDATE cabinet_support_tickets SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now, int(ticket_id)),
    )
    c.commit()
    return new_status


def list_support_tickets_admin(*, limit: int = 200, offset: int = 0) -> list[dict[str, Any]]:
    """Все тикеты поддержки (кабинет), новые сверху. Для админ API."""
    c = _get_db()
    lim = max(1, min(int(limit), 500))
    off = max(0, int(offset))
    rows = c.execute(
        """
        SELECT t.id, t.tg_user_id, t.subject, t.status, t.created_at, t.updated_at,
               u.username, u.full_name
        FROM cabinet_support_tickets t
        LEFT JOIN cabinet_users u ON u.tg_user_id = t.tg_user_id
        ORDER BY t.updated_at DESC, t.id DESC
        LIMIT ? OFFSET ?
        """,
        (lim, off),
    ).fetchall()
    return [
        {
            "id": int(r[0]),
            "tg_user_id": int(r[1]),
            "subject": str(r[2]),
            "status": str(r[3]),
            "created_at": int(r[4]),
            "updated_at": int(r[5]),
            "username": str(r[6]) if r[6] is not None else None,
            "full_name": str(r[7]) if r[7] is not None else None,
        }
        for r in rows
    ]


def get_support_ticket_for_admin(ticket_id: int) -> dict[str, Any] | None:
    """Тикет с перепиской без проверки владельца (админ API)."""
    c = _get_db()
    row = c.execute(
        """
        SELECT t.id, t.tg_user_id, t.subject, t.body, t.status, t.created_at, t.updated_at,
               u.username, u.full_name
        FROM cabinet_support_tickets t
        LEFT JOIN cabinet_users u ON u.tg_user_id = t.tg_user_id
        WHERE t.id = ?
        """,
        (int(ticket_id),),
    ).fetchone()
    if not row:
        return None
    tid = int(row[0])
    msg_rows = c.execute(
        """
        SELECT id, author, body, created_at
        FROM cabinet_support_messages
        WHERE ticket_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (tid,),
    ).fetchall()
    messages: list[dict[str, Any]] = [
        {
            "id": int(r[0]),
            "author": str(r[1]),
            "body": str(r[2]),
            "created_at": int(r[3]),
        }
        for r in msg_rows
    ]
    return {
        "id": tid,
        "tg_user_id": int(row[1]),
        "subject": str(row[2]),
        "body": str(row[3]),
        "status": str(row[4]),
        "created_at": int(row[5]),
        "updated_at": int(row[6]),
        "username": str(row[7]) if row[7] is not None else None,
        "full_name": str(row[8]) if row[8] is not None else None,
        "messages": messages,
    }


def _support_ticket_messages(c: sqlite3.Connection, tid: int) -> list[dict[str, Any]]:
    msg_rows = c.execute(
        """
        SELECT id, author, body, created_at
        FROM cabinet_support_messages
        WHERE ticket_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (tid,),
    ).fetchall()
    return [
        {
            "id": int(r[0]),
            "author": str(r[1]),
            "body": str(r[2]),
            "created_at": int(r[3]),
        }
        for r in msg_rows
    ]


def get_support_ticket_by_guest_token(ticket_id: int, guest_token: str) -> dict[str, Any] | None:
    """Тикет с перепиской по секретному токену (гостевой режим)."""
    token = (guest_token or "").strip()
    if len(token) < 16:
        return None
    c = _get_db()
    row = c.execute(
        """
        SELECT id, subject, body, status, created_at, updated_at, guest_access_token
        FROM cabinet_support_tickets
        WHERE id = ?
        """,
        (int(ticket_id),),
    ).fetchone()
    if not row:
        return None
    if not row[6] or not secrets.compare_digest(str(row[6]), token):
        return None
    tid = int(row[0])
    messages = _support_ticket_messages(c, tid)
    return {
        "id": tid,
        "subject": str(row[1]),
        "body": str(row[2]),
        "status": str(row[3]),
        "created_at": int(row[4]),
        "updated_at": int(row[5]),
        "messages": messages,
        "guest": True,
    }


def append_support_message_guest(ticket_id: int, guest_token: str, body: str) -> int | None:
    token = (guest_token or "").strip()
    if len(token) < 16:
        return None
    body = _sanitize_support_text(body).strip()
    if not body:
        raise ValueError("empty")
    body = body[:20000]
    c = _get_db()
    row = c.execute(
        """
        SELECT id, status, guest_access_token
        FROM cabinet_support_tickets
        WHERE id = ?
        """,
        (int(ticket_id),),
    ).fetchone()
    if not row or not row[2] or not secrets.compare_digest(str(row[2]), token):
        return None
    if str(row[1]).strip().lower() != "open":
        raise SupportTicketClosedError
    now = _now_ts()
    cur = c.execute(
        """
        INSERT INTO cabinet_support_messages (ticket_id, author, body, created_at)
        VALUES (?, 'user', ?, ?)
        """,
        (int(ticket_id), body, now),
    )
    c.execute(
        "UPDATE cabinet_support_tickets SET updated_at = ? WHERE id = ?",
        (now, int(ticket_id)),
    )
    c.commit()
    return int(cur.lastrowid)


def list_guest_support_ticket_refs(
    refs: list[tuple[int, str]],
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """По сохранённым у клиента парам (id, token) возвращает краткий список валидных тикетов."""
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    c = _get_db()
    for tid_raw, tok in refs[: int(limit)]:
        try:
            tid = int(tid_raw)
        except (TypeError, ValueError):
            continue
        if tid in seen:
            continue
        seen.add(tid)
        row = c.execute(
            """
            SELECT id, subject, status, created_at, updated_at, guest_access_token
            FROM cabinet_support_tickets
            WHERE id = ?
            """,
            (tid,),
        ).fetchone()
        if not row or not row[5] or not secrets.compare_digest(str(row[5]), (tok or "").strip()):
            continue
        out.append(
            {
                "id": int(row[0]),
                "subject": str(row[1]),
                "status": str(row[2]),
                "created_at": int(row[3]),
                "updated_at": int(row[4]),
            }
        )
    out.sort(key=lambda x: x["updated_at"], reverse=True)
    return out


def get_support_ticket(ticket_id: int, tg_user_id: int) -> dict[str, Any] | None:
    c = _get_db()
    row = c.execute(
        """
        SELECT id, subject, body, status, created_at, updated_at
        FROM cabinet_support_tickets
        WHERE id = ? AND tg_user_id = ? AND guest_access_token IS NULL
        """,
        (int(ticket_id), int(tg_user_id)),
    ).fetchone()
    if not row:
        return None
    tid = int(row[0])
    messages = _support_ticket_messages(c, tid)
    return {
        "id": tid,
        "subject": str(row[1]),
        "body": str(row[2]),
        "status": str(row[3]),
        "created_at": int(row[4]),
        "updated_at": int(row[5]),
        "messages": messages,
    }
