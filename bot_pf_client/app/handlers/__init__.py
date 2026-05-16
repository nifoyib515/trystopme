from aiogram import Dispatcher

from app.handlers import admin, fallback, lead, menu, start


def register_handlers(dp: Dispatcher) -> None:
    dp.include_router(start.router)
    dp.include_router(menu.router)
    # До lead: ответ пользователя на смску админа не должен уходить в «быстрый чат»
    dp.include_router(admin.router)
    dp.include_router(lead.router)
    dp.include_router(fallback.router)
