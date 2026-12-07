from typing import Optional
import json
import asyncio
from html import escape
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto, InputMediaVideo, ReplyParameters
from sqlalchemy import select, text
from app.config import MAX_IMPORTANT_SKINS
import logging
from app.config import config
from app.database.db import async_session
from app.database.repository import ListingRepo, MediaRepo, ChannelPostRepo, UserRepo, SettingRepo
from app.database.models import ChannelPost, Listing, User
from app.utils.formatters import format_listing_channel_text

logger = logging.getLogger(__name__)


class ChannelService:
    def __init__(self):
        self._bot: Optional[Bot] = None
        self._channel_id: int = config.channel_id

    def set_bot(self, bot: Bot):
        self._bot = bot

    @property
    def channel_id(self) -> int:
        return self._channel_id

    async def update_channel_id(self, cid: int):
        self._channel_id = cid

    async def _important_skin_names(self, session, value) -> list[str]:
        try:
            keys = json.loads(value or "[]") if isinstance(value, str) else (value or [])
            if not isinstance(keys, list):
                return []
            keys = [str(key) for key in keys[:MAX_IMPORTANT_SKINS] if key]
        except (TypeError, ValueError):
            return []
        if not keys:
            return []
        params = {f"k{i}": key for i, key in enumerate(keys)}
        placeholders = ", ".join(f":k{i}" for i in range(len(keys)))
        rows = (await session.execute(
            text(f"SELECT key, name FROM mlbb_skins WHERE active=TRUE AND key IN ({placeholders})"),
            params
        )).all()
        by_key = {key: name for key, name in rows}
        return [by_key[key] for key in keys if key in by_key]

    async def _resolve_channel_target(self):
        if not self._bot:
            return None
        if self._channel_id:
            try:
                chat = await self._bot.get_chat(self._channel_id)
                # Persist the canonical numeric channel ID. Telegram accepts a
                # username for sending, but edits and stored post references
                # must use the exact chat ID.
                self._channel_id = int(chat.id)
                return self._channel_id
            except Exception:
                logger.warning("CHANNEL_ID %s is not reachable; trying CHANNEL_USERNAME=%s",
                               self._channel_id, config.channel_username)
        if config.channel_username:
            username = config.channel_username.strip()
            if username:
                try:
                    chat = await self._bot.get_chat(username)
                    self._channel_id = int(chat.id)
                    return self._channel_id
                except Exception:
                    logger.exception("CHANNEL_USERNAME is not reachable")
        return None

    async def publish_listing(self, listing_id: int) -> Optional[int]:
        if not self._bot:
            logger.error("Bot not configured")
            return None
        target = await self._resolve_channel_target()
        if target is None:
            logger.error("Channel is not reachable. Check CHANNEL_ID, CHANNEL_USERNAME and bot channel permissions.")
            return None
        async with async_session() as session:
            l = await ListingRepo.get(session, listing_id)
            if not l:
                return None
            owner = await UserRepo.get_by_id(session, l.user_id)
            media = list(await MediaRepo.get_for_listing(session, listing_id))
            skin_names = await self._important_skin_names(session, getattr(l, "important_skins", "[]"))
            text = format_listing_channel_text(l, owner, skin_names=skin_names)
            kb = self._seller_kb(owner, l.deal_type, listing_id)

        try:
            if not media:
                msg = await self._bot.send_message(target, text, reply_markup=kb)
                return msg.message_id

            if len(media) == 1:
                item = media[0]
                if item.type == "video":
                    msg = await self._bot.send_video(target, item.telegram_file_id,
                                                     caption=text, reply_markup=kb)
                else:
                    msg = await self._bot.send_photo(target, item.telegram_file_id,
                                                     caption=text, reply_markup=kb)
                return msg.message_id

            if 2 <= len(media) <= 10:
                album = []
                for index, item in enumerate(media):
                    caption = text if index == 0 else None
                    if item.type == "video":
                        album.append(InputMediaVideo(media=item.telegram_file_id, caption=caption))
                    else:
                        album.append(InputMediaPhoto(media=item.telegram_file_id, caption=caption))
                sent = await self._bot.send_media_group(target, album)
                # Attach the inline keyboard to the first album item after
                # sending the album. This keeps the listing as one album/post.
                if kb:
                    await self._bot.edit_message_reply_markup(
                        chat_id=target,
                        message_id=sent[0].message_id,
                        reply_markup=kb,
                    )
                return sent[0].message_id

            logger.warning("Telegram albums support 2-10 items; got %s", len(media))
            return None
        except Exception:
            logger.exception("channel publish error")
            return None

    async def edit_listing(self, listing_id: int, sold: bool = False) -> bool:
        if not self._bot:
            return False
        async with async_session() as session:
            l = await ListingRepo.get(session, listing_id)
            if not l:
                return False
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
            owner = await UserRepo.get_by_id(session, l.user_id)
            media = list(await MediaRepo.get_for_listing(session, listing_id))
            skin_names = await self._important_skin_names(session, getattr(l, "important_skins", "[]"))
            new_text = format_listing_channel_text(l, owner, sold=sold, skin_names=skin_names)
            kb = self._seller_kb(owner, l.deal_type) if not sold else None

        try:
            if not media:
                await self._bot.edit_message_text(
                    chat_id=cp.channel_id, message_id=cp.message_id,
                    text=new_text, reply_markup=kb
                )
            else:
                # Edit caption on first media
                try:
                    if media[0].type == "video":
                        await self._bot.edit_message_caption(
                            chat_id=cp.channel_id, message_id=cp.message_id,
                            caption=new_text, reply_markup=kb
                        )
                    else:
                        await self._bot.edit_message_caption(
                            chat_id=cp.channel_id, message_id=cp.message_id,
                            caption=new_text, reply_markup=kb
                        )
                except Exception:
                    logger.exception("edit caption failed")
                    return False
            return True
        except Exception:
            logger.exception("edit_listing failed")
            return False


    async def pin_listing(self, listing_id: int) -> bool:
        if not self._bot:
            return False
        async with async_session() as session:
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
        try:
            await self._bot.pin_chat_message(
                chat_id=cp.channel_id,
                message_id=cp.message_id,
                disable_notification=True,
            )
            return True
        except Exception:
            logger.exception("pin_listing failed")
            return False

    async def unpin_listing(self, listing_id: int) -> bool:
        if not self._bot:
            return False
        async with async_session() as session:
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
        try:
            await self._bot.unpin_chat_message(
                chat_id=cp.channel_id,
                message_id=cp.message_id,
            )
            return True
        except Exception:
            logger.exception("unpin_listing failed")
            return False

    async def send_top_ad(self, listing_id: int) -> bool:
        if not self._bot:
            return False
        target = await self._resolve_channel_target()
        if target is None:
            return False
        async with async_session() as session:
            l = await ListingRepo.get(session, listing_id)
            if not l or l.status != "ACTIVE" or not l.is_top:
                return False
            owner = await UserRepo.get_by_id(session, l.user_id)
            media = list(await MediaRepo.get_for_listing(session, listing_id))
            skin_names = await self._important_skin_names(session, getattr(l, "important_skins", "[]"))
            text = "🔥 <b>TOP REKLAMA</b>\n\n" + format_listing_channel_text(l, owner, skin_names=skin_names)
            kb = self._seller_kb(owner, l.deal_type)
        try:
            if not media:
                await self._bot.send_message(target, text, reply_markup=kb)
            elif len(media) == 1:
                item = media[0]
                if item.type == "video":
                    await self._bot.send_video(target, item.telegram_file_id, caption=text, reply_markup=kb)
                else:
                    await self._bot.send_photo(target, item.telegram_file_id, caption=text, reply_markup=kb)
            elif 2 <= len(media) <= 10:
                album = []
                for index, item in enumerate(media):
                    caption = text if index == 0 else None
                    if item.type == "video":
                        album.append(InputMediaVideo(media=item.telegram_file_id, caption=caption))
                    else:
                        album.append(InputMediaPhoto(media=item.telegram_file_id, caption=caption))
                sent = await self._bot.send_media_group(target, album)
                if kb:
                    await self._bot.edit_message_reply_markup(
                        chat_id=target,
                        message_id=sent[0].message_id,
                        reply_markup=kb,
                    )
            else:
                return False
            return True
        except Exception:
            logger.exception("send_top_ad failed")
            return False

    def _owner_mention(self, owner) -> str:
        if not owner:
            return "Sotuvchi"
        if owner.username:
            return f"@{owner.username}"
        name = escape(owner.first_name or "Sotuvchi")
        return f'<a href="tg://user?id={owner.telegram_id}">{name}</a>'

    async def send_sold_announcement(self, listing_id: int) -> bool:
        """Post a public SOLD announcement and mention the seller."""
        if not self._bot:
            return False
        target = await self._resolve_channel_target()
        if target is None:
            return False
        async with async_session() as session:
            l = await ListingRepo.get(session, listing_id)
            if not l:
                return False
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
        text = "#SOTILDI"
        try:
            await self._bot.send_message(
                target,
                text,
                reply_parameters=ReplyParameters(message_id=cp.message_id),
            )
            return True
        except Exception:
            logger.exception("send_sold_announcement failed")
            return False

    async def send_fast_price_ad(self, listing_id: int, old_price: int, new_price: int) -> bool:
        """Post a FAST NARX advertisement with the seller mention."""
        if not self._bot:
            return False
        target = await self._resolve_channel_target()
        if target is None:
            return False
        async with async_session() as session:
            l = await ListingRepo.get(session, listing_id)
            if not l or l.status != "ACTIVE":
                return False
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
        formatted_price = f"{new_price:,}".replace(",", " ")
        text = f"#FAST {formatted_price} so'm"
        try:
            await self._bot.send_message(
                target,
                text,
                reply_parameters=ReplyParameters(message_id=cp.message_id),
            )
            return True
        except Exception:
            logger.exception("send_fast_price_ad failed")
            return False

    async def delete_listing_post(self, listing_id: int) -> bool:
        if not self._bot:
            return False
        async with async_session() as session:
            cp = await ChannelPostRepo.get_by_listing(session, listing_id)
            if not cp:
                return False
        try:
            await self._bot.delete_message(chat_id=cp.channel_id, message_id=cp.message_id)
            return True
        except Exception:
            logger.exception("delete_listing_post failed")
            return False

    async def send_test(self) -> bool:
        if not self._bot or not self._channel_id:
            return False
        try:
            await self._bot.send_message(self._channel_id, "🧪 Test xabar — kanal ulanishi OK")
            return True
        except Exception:
            logger.exception("test send failed")
            return False

    async def sync_existing_listing_buttons(self):
        """Add the Mini App deep-link CTA to existing active channel posts once."""
        if not self._bot or not config.bot_username:
            return

        target = await self._resolve_channel_target()
        if target is None:
            logger.error("Cannot sync Mini App buttons: channel is unreachable")
            return

        marker = "miniapp_listing_buttons_v2"
        async with async_session() as session:
            if await SettingRepo.get(session, marker) == "done":
                return
            rows = (await session.execute(
                select(ChannelPost, Listing, User)
                .join(Listing, Listing.id == ChannelPost.listing_id)
                .join(User, User.id == Listing.user_id)
                .where(
                    Listing.status == "ACTIVE",
                    Listing.marketplace_enabled.is_(True),
                )
                .order_by(ChannelPost.id.desc())
                .limit(300)
            )).all()

        updated = 0
        stale = 0
        for post, listing, owner in rows:
            markup = self._seller_kb(owner, listing.deal_type, listing.id)
            try:
                await self._bot.edit_message_reply_markup(
                    chat_id=target,
                    message_id=post.message_id,
                    reply_markup=markup,
                )
                async with async_session() as session:
                    current = await session.get(ChannelPost, post.id)
                    if current:
                        current.channel_id = int(target)
                        await session.commit()
                updated += 1
            except Exception as exc:
                message = str(exc).lower()
                if "message is not modified" in message:
                    # Existing correct keyboard; still repair the stored chat ID.
                    async with async_session() as session:
                        current = await session.get(ChannelPost, post.id)
                        if current:
                            current.channel_id = int(target)
                            await session.commit()
                    updated += 1
                elif "message to edit not found" in message or "message_id_invalid" in message:
                    stale += 1
                    logger.warning(
                        "Old channel post for listing #%s is no longer editable: %s",
                        listing.id, exc,
                    )
                else:
                    logger.warning(
                        "Could not update Mini App button for listing #%s: %s",
                        listing.id, exc,
                    )
            await asyncio.sleep(0.25)

        async with async_session() as session:
            await SettingRepo.set(session, marker, "done")
            await session.commit()
        logger.info(
            "Mini App channel buttons synced: %s updated, %s stale, %s checked",
            updated, stale, len(rows),
        )

    def _seller_kb(
        self,
        owner,
        deal_type: str = "SALE",
        listing_id: int | None = None,
    ) -> Optional[InlineKeyboardMarkup]:
        if not owner:
            return None

        rows = []
        bot_username = (config.bot_username or "").strip().lstrip("@")
        if listing_id and bot_username:
            # Channel deep link opens the bot chat with a listing-specific
            # /start payload; the bot then launches the authenticated Mini App
            # at this exact listing.
            rows.append([InlineKeyboardButton(
                text="📱 MINI APP'DA KO'RISH",
                url=f"https://t.me/{bot_username}?start=listing_{int(listing_id)}",
            )])

        seller_url = (
            f"https://t.me/{owner.username}"
            if owner.username
            else f"tg://user?id={owner.telegram_id}"
        )
        rows.append([InlineKeyboardButton(
            text=("🔄 ALMASHAMAN" if deal_type == "EXCHANGE" else "🛒 SOTIB OLAMAN"),
            url=seller_url,
        )])
        return InlineKeyboardMarkup(inline_keyboard=rows)


channel_service = ChannelService()