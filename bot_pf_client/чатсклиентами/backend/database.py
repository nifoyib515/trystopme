import asyncio
import aiosqlite
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "app.db"

# Синтетический tg_id в таблице dialogs для клиентов @Bot (нет коллизии с личкой Telethon).
BOT_PF_TG_ID_OFFSET = 1_000_000_000_000


class Database:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT UNIQUE NOT NULL,
                    session_string TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS dialogs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_id INTEGER NOT NULL,
                    account_phone TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    avatar TEXT,
                    dialog_type TEXT DEFAULT 'unknown',
                    is_bot INTEGER DEFAULT 0,
                    UNIQUE(account_phone, tg_id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dialog_id INTEGER NOT NULL,
                    tg_message_id INTEGER,
                    text TEXT NOT NULL,
                    from_me INTEGER NOT NULL,
                    ai_suggestion TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(dialog_id) REFERENCES dialogs(id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS ai_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dialog_id INTEGER NOT NULL,
                    suggestion_text TEXT NOT NULL,
                    intent TEXT,
                    action TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS business_knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor = await db.execute("PRAGMA table_info(messages)")
            columns = [row[1] for row in await cursor.fetchall()]
            if "tg_message_id" not in columns:
                await db.execute("ALTER TABLE messages ADD COLUMN tg_message_id INTEGER")
            if "message_kind" not in columns:
                await db.execute("ALTER TABLE messages ADD COLUMN message_kind TEXT DEFAULT 'text'")
            await db.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_dialog_tg_msg
                ON messages(dialog_id, tg_message_id)
                WHERE tg_message_id IS NOT NULL
                """
            )
            cursor = await db.execute("PRAGMA table_info(dialogs)")
            dialog_columns = [row[1] for row in await cursor.fetchall()]
            if "dialog_type" not in dialog_columns:
                await db.execute("ALTER TABLE dialogs ADD COLUMN dialog_type TEXT DEFAULT 'unknown'")
            if "is_bot" not in dialog_columns:
                await db.execute("ALTER TABLE dialogs ADD COLUMN is_bot INTEGER DEFAULT 0")
            await self._migrate_dialogs_multitenancy(db)
            await db.commit()

    async def _migrate_dialogs_multitenancy(self, db: aiosqlite.Connection) -> None:
        """Один аккаунт Telethon на номер: диалоги не смешиваются между разными входами в панель."""
        await db.execute("CREATE TABLE IF NOT EXISTS _schema_migrations (name TEXT PRIMARY KEY)")
        cur = await db.execute(
            "SELECT 1 FROM _schema_migrations WHERE name = ?",
            ("dialogs_account_phone_v1",),
        )
        if await cur.fetchone():
            return

        cur = await db.execute("PRAGMA table_info(dialogs)")
        cols = [row[1] for row in await cur.fetchall()]
        cur = await db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='dialogs'")
        row = await cur.fetchone()
        ddl_raw = row[0] or ""
        ddl = ddl_raw.lower().replace(" ", "")
        has_ap_col = "account_phone" in cols
        has_composite_unique = "unique(account_phone,tg_id)" in ddl

        if has_ap_col and has_composite_unique:
            await db.execute(
                "INSERT OR IGNORE INTO _schema_migrations VALUES ('dialogs_account_phone_v1')"
            )
            return

        await db.execute("PRAGMA foreign_keys=OFF")
        await db.execute("DROP TABLE IF EXISTS dialogs__mt_new")
        await db.execute(
            """
            CREATE TABLE dialogs__mt_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id INTEGER NOT NULL,
                account_phone TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                avatar TEXT,
                dialog_type TEXT DEFAULT 'unknown',
                is_bot INTEGER DEFAULT 0,
                UNIQUE(account_phone, tg_id)
            )
            """
        )
        if has_ap_col:
            await db.execute(
                """
                INSERT INTO dialogs__mt_new (id, tg_id, account_phone, name, avatar, dialog_type, is_bot)
                SELECT id, tg_id, COALESCE(account_phone, ''), name, avatar,
                       COALESCE(dialog_type, 'unknown'), COALESCE(is_bot, 0)
                FROM dialogs
                """
            )
        else:
            await db.execute(
                """
                INSERT INTO dialogs__mt_new (id, tg_id, account_phone, name, avatar, dialog_type, is_bot)
                SELECT id, tg_id, '', name, avatar,
                       COALESCE(dialog_type, 'unknown'), COALESCE(is_bot, 0)
                FROM dialogs
                """
            )
        await db.execute("DROP TABLE dialogs")
        await db.execute("ALTER TABLE dialogs__mt_new RENAME TO dialogs")
        await db.execute("PRAGMA foreign_keys=ON")
        cur_sess = await db.execute("SELECT phone FROM sessions ORDER BY id DESC LIMIT 1")
        sess_row = await cur_sess.fetchone()
        if sess_row and str(sess_row[0] or "").strip():
            legacy_phone = str(sess_row[0]).strip()
            await db.execute(
                """
                UPDATE dialogs SET account_phone = ?
                WHERE COALESCE(account_phone, '') = ''
                  AND COALESCE(dialog_type, '') != 'bot_pf'
                """,
                (legacy_phone,),
            )
        await db.execute(
            "INSERT OR IGNORE INTO _schema_migrations VALUES ('dialogs_account_phone_v1')"
        )

    async def save_session(self, phone: str, session_string: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO sessions (phone, session_string)
                VALUES (?, ?)
                ON CONFLICT(phone) DO UPDATE SET
                    session_string = excluded.session_string
                """,
                (phone, session_string),
            )
            await db.commit()

    async def get_session(self, phone: str) -> str | None:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT session_string FROM sessions WHERE phone = ?",
                (phone,),
            )
            row = await cursor.fetchone()
            return row[0] if row else None

    async def delete_session(self, phone: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM sessions WHERE phone = ?", (phone,))
            await db.commit()

    async def get_latest_session(self) -> tuple[str, str] | None:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT phone, session_string FROM sessions ORDER BY id DESC LIMIT 1"
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return str(row[0]), str(row[1])

    async def upsert_dialog(
        self,
        tg_id: int,
        name: str,
        avatar: str | None = None,
        dialog_type: str = "unknown",
        is_bot: bool = False,
        account_phone: str = "",
    ) -> None:
        phone_key = (account_phone or "").strip()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO dialogs (tg_id, account_phone, name, avatar, dialog_type, is_bot)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_phone, tg_id) DO UPDATE SET
                    name = excluded.name,
                    avatar = excluded.avatar,
                    dialog_type = excluded.dialog_type,
                    is_bot = excluded.is_bot
                """,
                (tg_id, phone_key, name, avatar, dialog_type, int(is_bot)),
            )
            await db.commit()

    async def get_dialogs(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT
                    d.id,
                    d.tg_id,
                    d.name,
                    d.avatar,
                    (
                        SELECT m1.text
                        FROM messages m1
                        WHERE m1.dialog_id = d.id
                        ORDER BY m1.id DESC
                        LIMIT 1
                    ) AS last_message,
                    (
                        SELECT m2.created_at
                        FROM messages m2
                        WHERE m2.dialog_id = d.id
                        ORDER BY m2.id DESC
                        LIMIT 1
                    ) AS last_created_at
                FROM dialogs d
                ORDER BY
                    CASE WHEN last_created_at IS NULL THEN 1 ELSE 0 END,
                    last_created_at DESC,
                    d.name ASC
                """
            )
            rows = await cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "tg_id": row["tg_id"],
                    "name": row["name"],
                    "avatar": row["avatar"],
                    "last_message": row["last_message"],
                }
                for row in rows
            ]

    async def get_user_dialogs(self, account_phone: str | None) -> list[dict[str, Any]]:
        phone_key = (account_phone or "").strip()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT
                    d.id,
                    d.tg_id,
                    d.name,
                    d.avatar,
                    (
                        SELECT m1.text
                        FROM messages m1
                        WHERE m1.dialog_id = d.id
                        ORDER BY m1.id DESC
                        LIMIT 1
                    ) AS last_message,
                    (
                        SELECT m2.created_at
                        FROM messages m2
                        WHERE m2.dialog_id = d.id
                        ORDER BY m2.id DESC
                        LIMIT 1
                    ) AS last_created_at,
                    COALESCE(d.dialog_type, 'user') AS dialog_type
                FROM dialogs d
                WHERE COALESCE(d.dialog_type, '') = 'bot_pf'
                   OR (
                        COALESCE(d.dialog_type, 'user') = 'user'
                        AND COALESCE(d.is_bot, 0) = 0
                        AND COALESCE(d.account_phone, '') = ?
                   )
                ORDER BY
                    CASE WHEN last_created_at IS NULL THEN 1 ELSE 0 END,
                    last_created_at DESC,
                    d.name ASC
                """,
                (phone_key,),
            )
            rows = await cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "tg_id": row["tg_id"],
                    "name": row["name"],
                    "avatar": row["avatar"],
                    "last_message": row["last_message"],
                    "dialog_type": row["dialog_type"] or "user",
                }
                for row in rows
            ]

    async def get_dialog_by_tg_id(self, tg_id: int, account_phone: str = "") -> dict[str, Any] | None:
        phone_key = (account_phone or "").strip()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, tg_id, name, avatar,
                       COALESCE(dialog_type, 'user') AS dialog_type,
                       COALESCE(is_bot, 0) AS is_bot,
                       COALESCE(account_phone, '') AS account_phone
                FROM dialogs WHERE tg_id = ? AND COALESCE(account_phone, '') = ?
                """,
                (tg_id, phone_key),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_dialog(self, dialog_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, tg_id, name, avatar,
                       COALESCE(dialog_type, 'user') AS dialog_type,
                       COALESCE(is_bot, 0) AS is_bot,
                       COALESCE(account_phone, '') AS account_phone
                FROM dialogs WHERE id = ?
                """,
                (dialog_id,),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def save_message(
        self,
        dialog_id: int,
        text: str,
        from_me: bool,
        ai_suggestion: str | None = None,
        tg_message_id: int | None = None,
        message_kind: str = "text",
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO messages (dialog_id, tg_message_id, text, from_me, ai_suggestion, message_kind)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (dialog_id, tg_message_id, text, int(from_me), ai_suggestion, message_kind),
            )
            await db.commit()

    async def message_exists(self, dialog_id: int, tg_message_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT 1
                FROM messages
                WHERE dialog_id = ? AND tg_message_id = ?
                LIMIT 1
                """,
                (dialog_id, tg_message_id),
            )
            row = await cursor.fetchone()
            return row is not None

    async def get_messages(self, dialog_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, dialog_id, tg_message_id, text, from_me, ai_suggestion, created_at, message_kind
                FROM messages
                WHERE dialog_id = ?
                ORDER BY id ASC
                """,
                (dialog_id,),
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_last_outgoing_tg_message_id(self, dialog_id: int) -> int | None:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT tg_message_id
                FROM messages
                WHERE dialog_id = ? AND from_me = 1 AND tg_message_id IS NOT NULL
                ORDER BY id DESC
                LIMIT 1
                """,
                (dialog_id,),
            )
            row = await cursor.fetchone()
            if not row or row[0] is None:
                return None
            return int(row[0])

    async def save_ai_feedback(
        self,
        dialog_id: int,
        suggestion_text: str,
        intent: str | None,
        action: str,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO ai_feedback (dialog_id, suggestion_text, intent, action)
                VALUES (?, ?, ?, ?)
                """,
                (dialog_id, suggestion_text, intent, action),
            )
            await db.commit()

    async def get_recent_ai_feedback(self, dialog_id: int, limit: int = 10) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, dialog_id, suggestion_text, intent, action, created_at
                FROM ai_feedback
                WHERE dialog_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (dialog_id, limit),
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def add_business_knowledge(self, title: str, content: str) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO business_knowledge (title, content)
                VALUES (?, ?)
                """,
                (title, content),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def sync_bot_pf_dialogs(self, bot_pf_db: Path) -> None:
        """Импорт диалогов из SQLite aiogram-бота (таблицы chat_users + bot_panel_messages)."""

        def _job() -> None:
            if not bot_pf_db.is_file():
                return
            src = sqlite3.connect(str(bot_pf_db))
            try:
                cur = src.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bot_panel_messages'"
                )
                if cur.fetchone() is None:
                    return

                user_meta: dict[int, tuple[str | None, str | None]] = {}
                try:
                    for row in src.execute(
                        "SELECT user_id, username, full_name, last_text, last_at FROM chat_users"
                    ):
                        uid = int(row[0])
                        user_meta[uid] = (row[1], row[2])
                except sqlite3.Error:
                    pass

                for (uid,) in src.execute("SELECT DISTINCT user_id FROM bot_panel_messages"):
                    uid = int(uid)
                    user_meta.setdefault(uid, (None, None))

                dst = sqlite3.connect(str(self.db_path))
                try:
                    for uid, (uname, fname) in user_meta.items():
                        synthetic = BOT_PF_TG_ID_OFFSET + uid
                        parts = [p for p in (fname or "", (f"@{uname}" if uname else "")) if p]
                        name = " · ".join(parts) if parts else f"id {uid}"
                        dst.execute(
                            """
                            INSERT INTO dialogs (tg_id, account_phone, name, avatar, dialog_type, is_bot)
                            VALUES (?, '', ?, NULL, 'bot_pf', 1)
                            ON CONFLICT(account_phone, tg_id) DO UPDATE SET
                                name = excluded.name,
                                dialog_type = 'bot_pf',
                                is_bot = 1
                            """,
                            (synthetic, name),
                        )
                    dst.commit()

                    for uid in user_meta:
                        synthetic = BOT_PF_TG_ID_OFFSET + uid
                        row_d = dst.execute(
                            "SELECT id FROM dialogs WHERE tg_id = ? AND COALESCE(account_phone, '') = ''",
                            (synthetic,),
                        ).fetchone()
                        if not row_d:
                            continue
                        dialog_id = int(row_d[0])
                        for mid, from_admin, body in src.execute(
                            """
                            SELECT id, from_admin, body
                            FROM bot_panel_messages
                            WHERE user_id = ?
                            ORDER BY id ASC
                            """,
                            (uid,),
                        ):
                            exists = dst.execute(
                                """
                                SELECT 1 FROM messages
                                WHERE dialog_id = ? AND tg_message_id = ?
                                LIMIT 1
                                """,
                                (dialog_id, int(mid)),
                            ).fetchone()
                            if exists:
                                continue
                            dst.execute(
                                """
                                INSERT INTO messages (dialog_id, tg_message_id, text, from_me, message_kind)
                                VALUES (?, ?, ?, ?, 'text')
                                """,
                                (dialog_id, int(mid), str(body), int(from_admin)),
                            )
                    dst.commit()
                finally:
                    dst.close()
            finally:
                src.close()

        await asyncio.to_thread(_job)

    async def list_business_knowledge(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT id, title, content, created_at
                FROM business_knowledge
                ORDER BY id DESC
                """
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def delete_business_knowledge(self, doc_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM business_knowledge WHERE id = ?", (doc_id,))
            await db.commit()
