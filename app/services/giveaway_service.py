import asyncio
import json
import logging
from typing import Optional

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from app.database.db import async_session
from app.database.models import Giveaway
from app.database.repository import GiveawayRepo

logger = logging.getLogger(__name__)

# Serialize button refreshes per giveaway to prevent an older count overwriting a newer one.
_GIVEAWAY_REFRESH_LOCKS: dict[int, asyncio.Lock] = {}


def giveaway_kb(participant_count: int, bot_username: str = "", giveaway_id: int = 0, joined: bool = False) -> InlineKeyboardMarkup:
    url = f"https://t.me/{bot_username}?start=gw_{giveaway_id}" if bot_username else "https://t.me/"
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text=f"🎁 QATNASHISH ({participant_count})",
            url=url
        )
    ]])


class GiveawayService:
    async def get_active(self) -> Optional[Giveaway]:
        async with async_session() as session:
            return await GiveawayRepo.get_active(session)

    async def participant_count(self, giveaway_id: int) -> int:
        async with async_session() as session:
            return await GiveawayRepo.participant_count(session, giveaway_id)

    async def user_joined(self, giveaway_id: int, tg_id: int) -> bool:
        async with async_session() as session:
            return await GiveawayRepo.is_participant(session, giveaway_id, tg_id)

    async def required_channels(self, giveaway: Giveaway) -> list[str]:
        try:
            value = json.loads(giveaway.required_channels or "[]")
            return [str(x) for x in value]
        except Exception:
            return []

    async def missing_channels(self, bot: Bot, tg_id: int, giveaway: Giveaway) -> list[str]:
        missing = []
        for channel in await self.required_channels(giveaway):
            try:
                member = await bot.get_chat_member(channel, tg_id)
                if member.status not in {"creator", "administrator", "member"} and not (
                    member.status == "restricted" and getattr(member, "is_member", False)
                ):
                    missing.append(channel)
            except Exception:
                missing.append(channel)
        return missing

    async def publish(self, bot: Bot, giveaway: Giveaway) -> int:
        target = giveaway.target_channel_id
        if not target:
            raise ValueError("Konkurs kanali belgilanmagan")
        count = await self.participant_count(giveaway.id)
        me = await bot.get_me()
        markup = giveaway_kb(count, me.username or "", giveaway.id)
        if giveaway.video_file_id and giveaway.media_type == "photo":
            sent = await bot.send_photo(target, giveaway.video_file_id, caption=giveaway.text or None, reply_markup=markup)
        elif giveaway.video_file_id and giveaway.media_type == "video":
            sent = await bot.send_video(target, giveaway.video_file_id, caption=giveaway.text or None, reply_markup=markup)
        elif giveaway.text:
            sent = await bot.send_message(target, giveaway.text, reply_markup=markup)
        else:
            raise ValueError("Rasm/video yoki tavsifdan kamida bittasi kerak")
        async with async_session() as session:
            current = await session.get(Giveaway, giveaway.id)
            if current:
                current.post_message_id = sent.message_id
                await session.commit()
        return sent.message_id

    async def notify_if_needed(self, bot: Bot, tg_id: int) -> bool:
        # Giveaways are published to their public channel, never mass-DMed.
        return False

    async def join(self, tg_id: int, giveaway_id: int | None = None) -> tuple[bool, int, Giveaway | None]:
        async with async_session() as session:
            if giveaway_id:
                giveaway = await session.get(Giveaway, giveaway_id)
                if giveaway and not giveaway.active:
                    giveaway = None
            else:
                giveaway = await GiveawayRepo.get_active(session)
            if not giveaway:
                return False, 0, None
            added = await GiveawayRepo.add_participant(session, giveaway.id, tg_id)
            count = await GiveawayRepo.participant_count(session, giveaway.id)
            await session.commit()
            return added, count, giveaway

    async def sync_active_channel_button(self, bot: Bot) -> None:
        """Best-effort startup sync; never block webhook startup on Telegram API."""
        try:
            giveaway = await self.get_active()
            if giveaway:
                await self.refresh_channel_button(bot, giveaway)
        except Exception:
            logger.exception("Could not sync active giveaway participant button on startup")

    async def refresh_channel_button(self, bot: Bot, giveaway: Giveaway, count: int | None = None) -> None:
        if not giveaway.target_channel_id or not giveaway.post_message_id:
            return

        # Always read the committed total again. A join callback may have waited
        # behind another callback; its passed count can already be stale.
        lock = _GIVEAWAY_REFRESH_LOCKS.setdefault(giveaway.id, asyncio.Lock())
        async with lock:
            latest_count = await self.participant_count(giveaway.id)
            try:
                username = (await bot.get_me()).username or ""
                await bot.edit_message_reply_markup(
                    chat_id=int(giveaway.target_channel_id),
                    message_id=giveaway.post_message_id,
                    reply_markup=giveaway_kb(latest_count, username, giveaway.id),
                )
                logger.info(
                    "Giveaway #%s channel button updated: %s participants",
                    giveaway.id,
                    latest_count,
                )
            except Exception as exc:
                # The saved channel message may have been deleted manually.
                # Only in that specific case publish one replacement and persist
                # its new message_id; never duplicate posts for other Telegram errors.
                if "message to edit not found" in str(exc).lower():
                    logger.warning(
                        "Giveaway #%s stored post %s no longer exists; publishing replacement",
                        giveaway.id,
                        giveaway.post_message_id,
                    )
                    try:
                        new_message_id = await self.publish(bot, giveaway)
                        logger.info(
                            "Giveaway #%s replacement post published: message_id=%s, participants=%s",
                            giveaway.id,
                            new_message_id,
                            latest_count,
                        )
                        return
                    except Exception:
                        logger.exception(
                            "Could not republish giveaway #%s after stale message_id",
                            giveaway.id,
                        )
                        return
                logger.exception(
                    "Could not update giveaway #%s channel button (latest count: %s)",
                    giveaway.id,
                    latest_count,
                )


giveaway_service = GiveawayService()
