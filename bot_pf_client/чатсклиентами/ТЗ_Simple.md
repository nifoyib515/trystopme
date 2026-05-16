# Telegram AI Panel — ТЗ

---

## О проекте

Владелец бизнеса продаёт AI чат-ботов малому бизнесу в Европе через холодные письма на сайты. Клиенты платят $19-69/мес за подключение AI ассистента к своим каналам коммуникации.

Для привлечения клиентов владелец лично переписывается с сотнями потенциальных клиентов в Telegram. Проблема — вручную отвечать на большой поток сообщений долго и неэффективно.

**Решение** — персональная веб-панель где владелец видит все свои Telegram чаты, а нейросеть анализирует каждое входящее сообщение и предлагает готовый ответ. Одно нажатие — ответ отправлен. Это ускоряет обработку входящих в 5-10 раз.

В будущем панель масштабируется в SaaS продукт — каждый клиент подключает свой Telegram аккаунт и получает AI помощника для своих продаж.

---

## Стек
- **Backend:** Python + FastAPI
- **Telegram:** Telethon (MTProto User API) — подключение личного аккаунта
- **AI:** OpenAI API gpt-4o-mini
- **БД:** SQLite (просто, без настройки)
- **Real-time:** WebSocket (встроен в FastAPI)
- **Frontend:** React + Tailwind

---

## Экраны — всего 3

### 1. Логин
- Поле: номер телефона
- Поле: код из Telegram
- Кнопка: войти

### 2. Список чатов (левая колонка)
- Аватар + имя + последнее сообщение
- Клик → открывает чат

### 3. Чат (правая часть)
- История сообщений
- Поле ввода
- Блок AI подсказки над полем:
```
🤖 "Да, завтра в 15:00 удобно"
[Отправить]  [Редактировать]  [↺]
```

---

## Backend — структура файлов

```
backend/
├── main.py           — FastAPI приложение, роуты, WebSocket
├── telegram.py       — Telethon: подключение, чаты, отправка
├── ai.py             — OpenAI: генерация подсказок
├── database.py       — SQLite: модели и запросы
└── .env              — переменные окружения
```

### main.py
```python
# FastAPI + uvicorn
# WebSocket эндпоинт для real-time
# При новом сообщении → вызывает ai.py → шлёт в WebSocket
# Роуты: auth, dialogs, messages, ai
```

### telegram.py
```python
# Telethon TelegramClient
# connect(phone) — отправить код
# verify(code) — войти, сохранить сессию
# get_dialogs() — список чатов
# get_messages(chat_id) — история
# send_message(chat_id, text) — отправить
# on_new_message(callback) — слушатель входящих
```

### ai.py
```python
# openai.chat.completions.create()
# get_suggestion(context: list[str]) -> str
# Берёт последние 5 сообщений как контекст
# Системный промпт: "Предложи короткий естественный ответ"
# Возвращает 1 вариант ответа
```

### database.py
```python
# SQLite через aiosqlite
# Сохранить/получить сессию
# Сохранить сообщения
# Кэш диалогов
```

---

## Frontend — 3 компонента

```
App.jsx
├── LoginPage.jsx      — форма входа
├── ChatList.jsx       — список чатов слева  
└── ChatWindow.jsx     — чат + AI подсказка
```

---

## БД — 3 таблицы

```sql
sessions (id, phone, session_string)
dialogs  (id, tg_id, name, avatar)
messages (id, dialog_id, text, from_me, ai_suggestion, created_at)
```

---

## API эндпоинты

```
POST /auth/phone          — отправить номер телефона
POST /auth/code           — ввести код → создать сессию

GET  /dialogs             — список чатов
GET  /dialogs/{id}        — история сообщений
POST /dialogs/{id}/send   — отправить сообщение

POST /ai/suggest          — получить AI подсказку вручную

WS   /ws                  — WebSocket соединение
```

### WebSocket события

```json
// Сервер → клиент
{ "type": "new_message",   "dialog_id": 1, "text": "...", "from_me": false }
{ "type": "ai_suggestion", "dialog_id": 1, "suggestion": "..." }

// Клиент → сервер
{ "type": "send_message",  "dialog_id": 1, "text": "..." }
```

---

## Порядок разработки

**День 1** — Telethon подключение + авторизация по номеру + сохранение сессии
**День 2** — get_dialogs + get_messages + send_message
**День 3** — OpenAI интеграция + suggested reply
**День 4** — WebSocket: real-time входящие + AI подсказка
**День 5** — React: LoginPage + ChatList + ChatWindow
**День 6** — Связать фронт с бэком + деплой на VPS

---

## Переменные окружения (.env)

```
OPENAI_API_KEY=sk-...
TG_API_ID=12345
TG_API_HASH=abc123
SECRET_KEY=any_random_string
```

TG_API_ID и TG_API_HASH берёшь на my.telegram.org

---

## Себестоимость

| | |
|---|---|
| VPS Hetzner | €6/мес |
| OpenAI токены | ~$1/мес |
| **Итого** | **~$7/мес** |

---

## Главные нюансы

1. **Telethon** — основа. Docs: docs.telethon.dev
2. **session_string** — строка которая даёт полный доступ к аккаунту. Хранить в БД, никогда не логировать
3. **Один аккаунт = один TelegramClient** в памяти сервера. При рестарте — восстанавливать из session_string
4. **asyncio** — Telethon и FastAPI оба async, работают в одном event loop
5. Для мульти-тенантности позже — добавить таблицу users и изолировать сессии
