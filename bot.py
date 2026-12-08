import asyncio
import logging

import aiohttp
from aiohttp import web
from pyrogram import Client, enums, idle

import config
from database import settings
from database.db import init_indexes
from helpers.delivery import delete_loop
from web.server import make_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


class Bot(Client):
    def __init__(self):
        super().__init__(
            "filterbot",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            plugins=dict(root="plugins"),
            parse_mode=enums.ParseMode.HTML,
            workers=50,
            in_memory=True,  # Render's disk is wiped on every deploy
        )


async def keepalive():
    """Ping our own public URL so Render's free instance is less likely to sleep.
    (Also add an UptimeRobot monitor on /health.)"""
    if not config.BASE_URL:
        return
    async with aiohttp.ClientSession() as s:
        while True:
            await asyncio.sleep(600)
            try:
                await s.get(config.BASE_URL + "/health", timeout=aiohttp.ClientTimeout(total=20))
            except Exception:
                pass


async def main():
    await init_indexes()
    await settings.load()
    bot = Bot()
    await bot.start()
    config.BOT_USERNAME = (await bot.get_me()).username

    runner = web.AppRunner(make_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()

    asyncio.create_task(delete_loop(bot))
    asyncio.create_task(keepalive())
    logging.info("Bot @%s started, web on :%s", config.BOT_USERNAME, config.PORT)
    await idle()
    await bot.stop()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
