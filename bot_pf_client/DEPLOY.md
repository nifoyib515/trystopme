# Деплой на сервер (Docker)

Токен и админы **только** в файле `.env` на сервере. В git этот файл не попадает.

## На сервере один раз

1. Установи Docker и Docker Compose plugin.
2. Скопируй папку `bot_pf_client` на сервер (git clone / rsync / scp).
3. В `bot_pf_client` создай файл `.env`:

```env
BOT_TOKEN=123456:ABC-DEF...
ADMIN_IDS=111111111,222222222
```

Опционально: первый экран `/start` — JPG `2026-05-13 20.00.51.jpg` в корне бота (см. `app/media.py`).

4. Ролики `video.mp4` — только если нужны прочие сценарии (см. `media.py`); положи в корень или `assets/`.

5. Запуск:

```bash
cd bot_pf_client
docker compose up -d --build
```

Логи: `docker compose logs -f`

Остановка: `docker compose down` (данные БД в volume `bot_data` сохраняются).

## Обновление кода

```bash
cd bot_pf_client
git pull   # или залей новые файлы
docker compose up -d --build
```

`.env` и `assets/` на сервере не трогаются.
