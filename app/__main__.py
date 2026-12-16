import asyncio
import logging
import os
from pathlib import Path

from aiohttp import web, ClientSession, ClientTimeout
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent, MenuButtonWebApp, WebAppInfo
from aiogram.webhook.aiohttp_server import SimpleRequestHandler

from app.config import config
from app.database.db import init_db
from app.handlers import register_all_handlers
from app.middlewares import UserMiddleware, ThrottleMiddleware
from app.services.channel_service import channel_service
from app.services.listing_service import listing_service
from app.services.payment_service import payment_service
from app.services.giveaway_service import giveaway_service
from app.services.settings_service import settings_service
from app.miniapp_api import register_miniapp_routes
from app.utils.premium_emoji import PremiumEmojiMiddleware, set_channel_ids

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)

WEBHOOK_PATH = "/telegram/webhook"
DEFAULT_WEBHOOK_BASE = "https://mlbb-market-bot.onrender.com"


async def health_server(port: int, dp: Dispatcher, bot: Bot):
    app = web.Application()

    async def health(request: web.Request):
        return web.Response(text="OK")

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    static_dir = Path(__file__).resolve().parent / "static" / "miniapp"

    async def miniapp_index(request):
        response = web.FileResponse(static_dir / "index.html")
        # Telegram iOS may preserve an old WebView document between opens.
        # Never cache the entry HTML; hashed/versioned assets can still cache.
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    async def skin_picker_index(request):
        response = web.FileResponse(static_dir / "skin-picker.html")
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    app.router.add_get("/miniapp", miniapp_index)
    app.router.add_get("/miniapp/", miniapp_index)
    app.router.add_get("/miniapp/skin-picker", skin_picker_index)
    app.router.add_static("/miniapp/assets/", path=str(static_dir / "assets"), name="miniapp_assets")
    register_miniapp_routes(app)

    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        handle_in_background=True,
    )
    webhook_handler.register(app, path=WEBHOOK_PATH)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logger.info("HTTP server running on :%s", port)
    logger.info("Telegram webhook endpoint: %s", WEBHOOK_PATH)
    return runner


async def keep_alive():
    # Render Free spins down after 15 minutes without inbound traffic.
    # This uses the existing aiohttp server; no second Flask server/thread
    # is needed and no bot/webhook logic is changed.
    base_url = (
        os.getenv("RENDER_EXTERNAL_URL")
        or config.webhook_url
        or DEFAULT_WEBHOOK_BASE
    ).rstrip("/")
    health_url = f"{base_url}/health"
    timeout = ClientTimeout(total=10)

    async with ClientSession(timeout=timeout) as session:
        while True:
            await asyncio.sleep(50)
            try:
                async with session.get(health_url) as response:
                    if response.status >= 400:
                        logger.warning(
                            "Keep-alive ping returned HTTP %s",
                            response.status,
                        )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Keep-alive ping failed", exc_info=True)


async def main():
    if not config.bot_token:
        raise RuntimeError("BOT_TOKEN sozlanmagan")
    if not config.db_url:
        raise RuntimeError("DATABASE_URL yoki DB_URL sozlanmagan")

    await init_db()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    # Central Premium Custom Emoji conversion for outgoing messages and keyboards.
    bot.session.middleware.register(PremiumEmojiMiddleware())

    bot_identity = await bot.get_me()
    config.bot_username = bot_identity.username or ""
    # Keep Mini App beside the message input, not in the reply keyboard.
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="MARKET APP",
            web_app=WebAppInfo(url=config.webapp_url),
        )
    )
    dp = Dispatcher(storage=MemoryStorage())

    channel_service.set_bot(bot)
    cid = await settings_service.get_int("channel_id", config.channel_id)
    set_channel_ids(cid)
    await channel_service.update_channel_id(cid)

    # Bring the existing giveaway post button in sync with the committed DB total.
    giveaway_button_sync_task = asyncio.create_task(
        giveaway_service.sync_active_channel_button(bot)
    )
    channel_buttons_sync_task = asyncio.create_task(
        channel_service.sync_existing_listing_buttons()
    )

    dp.update.middleware(UserMiddleware())
    dp.message.middleware(ThrottleMiddleware(rate=0.15))
    dp.include_router(register_all_handlers())

    @dp.errors()
    async def global_error_handler(event: ErrorEvent):
        logger.exception("Global error: %s", event.exception)
        try:
            if event.update.callback_query:
                await event.update.callback_query.answer(
                    "⚠️ Texnik xatolik yuz berdi",
                    show_alert=False,
                )
            elif event.update.message:
                await event.update.message.answer(
                    "⚠️ Texnik xatolik. Keyinroq urinib ko'ring."
                )
        except Exception:
            pass
        return True

    runner = await health_server(config.port, dp, bot)
    keep_alive_task = asyncio.create_task(keep_alive())

    async def auto_loop():
        while True:
            try:
                await payment_service.auto_confirm_expired(bot)
            except Exception:
                logger.exception("Auto-confirm loop error")
            try:
                ads, expired = await listing_service.top_maintenance()
                for listing_id in ads:
                    await channel_service.send_top_ad(listing_id)
                for listing_id in expired:
                    await channel_service.unpin_listing(listing_id)
                    logger.info("TOP expired: listing #%s", listing_id)
            except Exception:
                logger.exception("TOP maintenance loop error")
            await asyncio.sleep(60)

    task = asyncio.create_task(auto_loop())

    webhook_base = (config.webhook_url or DEFAULT_WEBHOOK_BASE).rstrip("/")
    webhook_url = f"{webhook_base}{WEBHOOK_PATH}"

    try:
        await bot.set_webhook(
            webhook_url,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=False,
        )
        logger.info("Telegram webhook configured: %s", webhook_url)
        logger.info("Bot is ready in webhook mode")
        await asyncio.Event().wait()
    finally:
        task.cancel()
        keep_alive_task.cancel()
        giveaway_button_sync_task.cancel()
        try:
            await giveaway_button_sync_task
        except asyncio.CancelledError:
            pass
        try:
            await task
        except asyncio.CancelledError:
            pass
        try:
            await keep_alive_task
        except asyncio.CancelledError:
            pass

        # Keep the webhook registered across Render restarts/spin-downs.
        # Telegram must still know the endpoint when the next /start arrives,
        # so that the incoming HTTPS request can wake the sleeping service.

        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
