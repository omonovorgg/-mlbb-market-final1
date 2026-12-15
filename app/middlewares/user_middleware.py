from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update
from app.services.user_service import user_service
from app.utils.premium_emoji import restore_button_text
import logging

logger = logging.getLogger(__name__)


class UserMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: Dict[str, Any]) -> Any:
        # Restore original reply-keyboard text before exact router filters run.
        if isinstance(event, Update):
            incoming = event.message or event.edited_message
            if incoming is not None and incoming.text is not None:
                incoming.text = restore_button_text(incoming.chat.id, incoming.text)

        user = data.get("event_from_user")
        if user is not None and not user.is_bot:
            try:
                db_user = await user_service.get_or_create(user)
                data["db_user"] = db_user
                if db_user.status == "blocked":
                    # Silent drop except admin
                    from app.config import config
                    if user.id not in config.super_admin_ids:
                        return
            except Exception:
                logger.exception("user middleware failed")
        return await handler(event, data)