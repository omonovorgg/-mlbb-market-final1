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
            # Telegram's aiogram Message/Update models are frozen. Replace the
            # nested Message with a copied instance instead of assigning to
            # incoming.text, which raises Pydantic frozen_instance on every update.
            incoming_field = (
                "message" if event.message is not None
                else "edited_message" if event.edited_message is not None
                else None
            )
            if incoming_field is not None:
                incoming = getattr(event, incoming_field)
                if incoming is not None and incoming.text is not None:
                    restored_text = restore_button_text(incoming.chat.id, incoming.text)
                    if restored_text != incoming.text:
                        restored_message = incoming.model_copy(update={"text": restored_text})
                        object.__setattr__(event, incoming_field, restored_message)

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