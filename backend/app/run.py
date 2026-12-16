"""Локальный запуск «Золотой молодёжи»: API + Mini App + бот + воркер в одном процессе.

Зачем так: один процесс — меньше точек отказа и никаких лимитов хостингов.
Бот работает опросом (long polling), поэтому публичный IP и домен не нужны.

    python -m app.run

Что внутри:
  • uvicorn отдаёт API и собранное приложение на одном порту (PUBLIC_URL);
  • aiogram слушает Telegram опросом и отвечает мгновенно;
  • воркер закрывает просроченные брони, шлёт напоминания и рассылки;
  • каждый узел перезапускается сам, если упал, — процесс живёт сутками.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import sys
import time
from pathlib import Path

import uvicorn
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bot"))

from app.config import settings  # noqa: E402
from app.db import init_models  # noqa: E402
from app import worker  # noqa: E402

import bot as bot_module  # noqa: E402  (bot/bot.py)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s · %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("festivo")


async def serve_api(stop: asyncio.Event) -> None:
    """API и Mini App на одном порту."""
    host, _, port = settings.public_url.split("//")[-1].split("/")[0].partition(":")
    config = uvicorn.Config(
        "app.main:app",
        host=host or "0.0.0.0",
        port=int(port or 8080),
        log_level="info",
        access_log=False,
        timeout_graceful_shutdown=5,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    await stop.wait()
    server.should_exit = True
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(task, timeout=8)


async def serve_bot(stop: asyncio.Event) -> None:
    """Бот опросом: отвечает сразу, домен не нужен."""
    if not settings.bot_token:
        log.warning("BOT_TOKEN пустой — бот выключен, работает только приложение")
        await stop.wait()
        return
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        await bot_module.prepare(bot)
        polling = asyncio.create_task(
            bot_module.dp.start_polling(bot, allowed_updates=bot_module.dp.resolve_used_update_types())
        )
        await stop.wait()
        await bot_module.dp.stop_polling()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(polling, timeout=8)
    finally:
        await bot.session.close()


async def supervise(name: str, factory, stop: asyncio.Event) -> None:
    """Держит узел живым: упал — поднимаем с паузой, но не бесконечно часто."""
    delay = 1.0
    while not stop.is_set():
        started = time.monotonic()
        try:
            await factory(stop)
            delay = 1.0
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("%s упал: %s", name, exc)
        if stop.is_set():
            return
        if time.monotonic() - started > 60:
            delay = 1.0
        log.warning("%s перезапускается через %.0f c", name, delay)
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=delay)
        delay = min(delay * 2, 60)


async def amain() -> None:
    await init_models()
    stop = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)

    log.info("Золотая молодёжь · %s · БД: %s", settings.public_url, settings.database_url.split("///")[-1])
    await asyncio.gather(
        supervise("API", serve_api, stop),
        supervise("бот", serve_bot, stop),
        supervise("воркер", lambda s: worker.main(), stop),
    )


def main() -> None:
    if os.name == "nt":
        # Windows: убираем шум от отсутствующих сигналов
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        log.info("остановлено вручную")


if __name__ == "__main__":
    main()
