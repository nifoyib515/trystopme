import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

# Увеличивайте при смене правил чтения секретов из JSON/env (сброс кэша LLM в main.py).
CONFIG_LOADER_REVISION = 7


def _resolve_bot_pf_auto(backend_dir: Path, bot_pf_db_path: str, bot_pf_bot_token: str) -> tuple[str, str]:
    """Если путь/токен не заданы — берём bot_pf_client/data/bot.db и BOT_TOKEN из bot_pf_client/.env."""
    bot_root = (backend_dir.parent.parent).resolve()
    db_path = bot_pf_db_path.strip()
    token = bot_pf_bot_token.strip()

    if not db_path:
        candidate = bot_root / "data" / "bot.db"
        if candidate.is_file():
            db_path = str(candidate)

    if not token:
        env_file = bot_root / ".env"
        if env_file.is_file():
            try:
                from dotenv import dotenv_values

                vals = dotenv_values(env_file)
                token = str(vals.get("BOT_TOKEN") or "").strip()
            except Exception:
                token = ""

    return db_path, token


def _first_admin_id_from_string(raw: str) -> int | None:
    s = (raw or "").strip().lstrip("\ufeff")
    if not s:
        return None
    for part in re.split(r"[\s,;]+", s):
        part = part.strip().strip('"').strip("'")
        if part.isdigit():
            return int(part)
    return None


def _int_from_cfg(val: object | None) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    s = str(val).strip().strip('"').strip("'")
    if not s or not s.isdigit():
        return None
    return int(s)


def _dotenv_read(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        from dotenv import dotenv_values

        vals = dotenv_values(path)
        return {str(k): str(v or "") for k, v in vals.items()}
    except Exception:
        return {}


def _resolve_bot_pf_routing_admin(backend_dir: Path, data: dict) -> int | None:
    """Куда слать ответ клиента после «↩ Ответить»: BOT_PF_ROUTING_ADMIN_ID или ADMIN_IDS (env / bot_pf_client/.env / backend/.env)."""
    v = _int_from_cfg(os.getenv("BOT_PF_ROUTING_ADMIN_ID"))
    if v is not None:
        return v
    v = _int_from_cfg(data.get("BOT_PF_ROUTING_ADMIN_ID"))
    if v is not None:
        return v

    for env_key in ("ADMIN_IDS", "admin_ids"):
        aid = _first_admin_id_from_string(os.getenv(env_key) or "")
        if aid is not None:
            return aid

    bot_root = (backend_dir.parent.parent).resolve()
    for env_path in (bot_root / ".env", backend_dir / ".env"):
        vals = _dotenv_read(env_path)
        rv = _int_from_cfg(vals.get("BOT_PF_ROUTING_ADMIN_ID"))
        if rv is not None:
            return rv
        for ak in ("ADMIN_IDS", "admin_ids"):
            aid = _first_admin_id_from_string(vals.get(ak) or "")
            if aid is not None:
                return aid

    return None


def _resolve_bot_pf_reply_label(backend_dir: Path) -> str:
    bot_root = (backend_dir.parent.parent).resolve()
    for env_path in (bot_root / ".env", backend_dir / ".env"):
        vals = _dotenv_read(env_path)
        label = str(vals.get("BOT_REPLY_FROM_LABEL") or "").strip()
        if label:
            return label
    return "Антона"


@dataclass(frozen=True)
class AppConfig:
    openai_api_key: str
    mistral_api_key: str
    mistral_model: str
    cerebras_api_key: str
    cerebras_model: str
    tg_api_id: int
    tg_api_hash: str
    secret_key: str
    bot_pf_db_path: str = ""
    bot_pf_bot_token: str = ""
    bot_pf_routing_admin_id: int | None = None
    bot_pf_reply_from_label: str = "Антона"


def load_config(config_path: Path | None = None) -> AppConfig:
    path = config_path or (Path(__file__).resolve().parent / "config.json")
    if not path.exists():
        raise RuntimeError(
            "Файл config.json не найден. Создайте его рядом с main.py на основе config.example.json."
        )

    with path.open("r", encoding="utf-8") as config_file:
        data = json.load(config_file)

    tg_api_id_raw = data.get("TG_API_ID", 0)
    tg_api_hash = str(os.getenv("TG_API_HASH") or data.get("TG_API_HASH", "")).strip()
    openai_api_key = str(os.getenv("OPENAI_API_KEY") or data.get("OPENAI_API_KEY", "")).strip()
    mistral_api_key = str(os.getenv("MISTRAL_API_KEY") or data.get("MISTRAL_API_KEY", "")).strip()
    mistral_model = str(
        os.getenv("MISTRAL_MODEL") or data.get("MISTRAL_MODEL", "mistral-small-latest")
    ).strip()
    # Явная пустая строка в config.json отключает Cerebras даже при CEREBRAS_API_KEY в окружении
    # (иначе старый ключ из shell перебивает JSON и снова включается очередь queue_exceeded).
    if "CEREBRAS_API_KEY" in data and not str(data.get("CEREBRAS_API_KEY") or "").strip():
        cerebras_api_key = ""
    else:
        cerebras_api_key = str(os.getenv("CEREBRAS_API_KEY") or data.get("CEREBRAS_API_KEY", "")).strip()
    cerebras_model = str(
        os.getenv("CEREBRAS_MODEL")
        or data.get("CEREBRAS_MODEL", "qwen-3-235b-a22b-instruct-2507")
    ).strip()
    secret_key = str(os.getenv("SECRET_KEY") or data.get("SECRET_KEY", "")).strip()
    bot_pf_db_path = str(os.getenv("BOT_PF_DB_PATH") or data.get("BOT_PF_DB_PATH") or "").strip()
    bot_pf_bot_token = str(os.getenv("BOT_PF_BOT_TOKEN") or data.get("BOT_PF_BOT_TOKEN") or "").strip()

    backend_dir = Path(__file__).resolve().parent
    bot_pf_db_path, bot_pf_bot_token = _resolve_bot_pf_auto(backend_dir, bot_pf_db_path, bot_pf_bot_token)
    bot_pf_routing_admin_id = _resolve_bot_pf_routing_admin(backend_dir, data)
    bot_pf_reply_from_label = _resolve_bot_pf_reply_label(backend_dir)

    try:
        tg_api_id = int(tg_api_id_raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("TG_API_ID должен быть числом в config.json") from exc

    return AppConfig(
        openai_api_key=openai_api_key,
        mistral_api_key=mistral_api_key,
        mistral_model=mistral_model or "mistral-small-latest",
        cerebras_api_key=cerebras_api_key,
        cerebras_model=cerebras_model or "qwen-3-235b-a22b-instruct-2507",
        tg_api_id=tg_api_id,
        tg_api_hash=tg_api_hash,
        secret_key=secret_key,
        bot_pf_db_path=bot_pf_db_path,
        bot_pf_bot_token=bot_pf_bot_token,
        bot_pf_routing_admin_id=bot_pf_routing_admin_id,
        bot_pf_reply_from_label=bot_pf_reply_from_label,
    )
