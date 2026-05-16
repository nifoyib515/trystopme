from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str
    admin_ids: str = ""
    # Кабинет (для ссылки, которую бот отдаёт после /start <token>)
    cabinet_base_url: str = "https://cabinet.trystop.me"
    # Первое сообщение /start: локальный JPG см. intro_hero_photo в media.py.
    # Если файла нет: BOT_INTRO_IMAGE (URL или file_id); если пусто — только текст.
    bot_intro_image: str = ""
    # Подпись для клиента при ответе админа («Ответ от …»), не ник админа в Telegram. Пример: Антона
    bot_reply_from_label: str = "Антона"

    @property
    def admin_id_set(self) -> set[int]:
        if not self.admin_ids.strip():
            return set()
        out: set[int] = set()
        for part in self.admin_ids.split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
        return out


def load_settings() -> Settings:
    return Settings()
