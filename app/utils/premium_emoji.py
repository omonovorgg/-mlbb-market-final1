"""Premium Custom Emoji conversion for MLBB bot messages and keyboards."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from aiogram import Bot
from aiogram.client.default import Default
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import TelegramMethod
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

logger = logging.getLogger(__name__)

# Curated, non-repeating Premium Custom Emoji icons for the main marketplace menu.
# IDs are sourced from app/data/premium_emoji_map.json.
_MAIN_MENU_PREMIUM_ICONS: dict[str, str] = {
    "E'LON BERISH": "5226945370684140473",
    "AKKAUNTLAR QIDIRISH": "5467583879948803288",
    "E'LONLARIM": "5377599075237502153",
    "TOP E'LONLAR": "5458799228719472718",
    "BALANS": "5274182275704039686",
    "SOTUVCHINI TEKSHIRISH": "5427009714745517609",
    "PROFIL": "5470060791883374114",
    "QOIDALAR": "5454096630372379732",
    "YORDAM": "5237732550415233929",
    "ADMIN PANEL": "5350396951407895212",
}
_MAP_PATH = Path(__file__).resolve().parents[1] / "data" / "premium_emoji_map.json"
_VS = {"\ufe0e", "\ufe0f"}
_ZWJ = "\u200d"
_KEYCAP = "\u20e3"
_NBSP = "\u00a0"
_HTML_TAG_SPLIT = re.compile(r"(<[^>]*>)")
_TAG_CLOSE = re.compile(r"^\s*</\s*([a-zA-Z0-9-]+)")
_TAG_OPEN = re.compile(r"^\s*<\s*([a-zA-Z0-9-]+)")
_REPLY_BUTTON_ALIASES: dict[str, dict[str, str]] = {}
_KNOWN_CHANNEL_IDS: set[str] = set()


def set_channel_ids(*channel_ids: int | str | None) -> None:
    for channel_id in channel_ids:
        if channel_id is not None and str(channel_id).strip():
            _KNOWN_CHANNEL_IDS.add(str(channel_id).strip())


def restore_button_text(chat_id: int | str, value: str | None) -> str | None:
    if not isinstance(value, str):
        return value
    return _REPLY_BUTTON_ALIASES.get(str(chat_id), {}).get(value, value)


def _load_catalog() -> tuple[dict[str, str], str]:
    try:
        payload = json.loads(_MAP_PATH.read_text(encoding="utf-8"))
        ids = {
            str(glyph): str(custom_id)
            for glyph, custom_id in (payload.get("emoji_ids") or {}).items()
            if glyph and str(custom_id).isdigit()
        }
        fallback = str(payload.get("fallback_custom_emoji_id") or "")
        if not fallback.isdigit():
            fallback = next(iter(ids.values()), "")
        if not ids or not fallback:
            raise ValueError("Premium emoji catalogue is empty or has no fallback ID")
        return ids, fallback
    except Exception:
        logger.exception("Could not load Premium Custom Emoji ID catalogue")
        return {}, ""


EMOJI_IDS, FALLBACK_CUSTOM_EMOJI_ID = _load_catalog()
_NORMALIZED_IDS: dict[str, str] = {}
for _glyph, _custom_id in sorted(EMOJI_IDS.items(), key=lambda item: len(item[0]), reverse=True):
    _NORMALIZED_IDS.setdefault(_glyph.replace("\ufe0e", "").replace("\ufe0f", ""), _custom_id)


def _is_emoji_base(cp: int) -> bool:
    if cp in {
        0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139,
        0x2194, 0x2195, 0x2196, 0x2197, 0x2198, 0x2199,
        0x21A9, 0x21AA, 0x24C2, 0x25AA, 0x25AB, 0x25B6,
        0x25C0, 0x25FB, 0x25FC, 0x25FD, 0x25FE, 0x2934,
        0x2935, 0x3030, 0x303D, 0x3297, 0x3299,
    }:
        return True
    return (
        0x2300 <= cp <= 0x23FF
        or 0x2600 <= cp <= 0x27FF
        or 0x2B00 <= cp <= 0x2BFF
        or 0x1F000 <= cp <= 0x1FAFF
    )


def _consume_tail(value: str, index: int) -> int:
    while index < len(value):
        cp = ord(value[index])
        if value[index] in _VS or 0x1F3FB <= cp <= 0x1F3FF:
            index += 1
        elif 0xE0020 <= cp <= 0xE007E or cp == 0xE007F:
            index += 1
        else:
            break
    return index


def emoji_cluster_at(value: str, index: int) -> str | None:
    """Return one emoji grapheme; plain numeric text remains unchanged."""
    if index < 0 or index >= len(value):
        return None
    first, cp = value[index], ord(value[index])
    if first in "#*0123456789":
        j = index + 1
        if j < len(value) and value[j] == "\ufe0f":
            j += 1
        return value[index:j + 1] if j < len(value) and value[j] == _KEYCAP else None
    if 0x1F1E6 <= cp <= 0x1F1FF:
        if index + 1 < len(value) and 0x1F1E6 <= ord(value[index + 1]) <= 0x1F1FF:
            return value[index:index + 2]
        return None
    if not _is_emoji_base(cp):
        return None
    j = _consume_tail(value, index + 1)
    while j + 1 < len(value) and value[j] == _ZWJ and _is_emoji_base(ord(value[j + 1])):
        j = _consume_tail(value, j + 2)
    return value[index:j]


def _next_emoji(value: str, index: int) -> tuple[str, str] | None:
    glyph = emoji_cluster_at(value, index)
    if not glyph:
        return None
    custom_id = EMOJI_IDS.get(glyph) or _NORMALIZED_IDS.get(
        glyph.replace("\ufe0e", "").replace("\ufe0f", "")
    )
    return glyph, custom_id or FALLBACK_CUSTOM_EMOJI_ID


def _convert_plain_text(value: str) -> str:
    if not value or not EMOJI_IDS or not FALLBACK_CUSTOM_EMOJI_ID:
        return value
    output: list[str] = []
    i = 0
    while i < len(value):
        found = _next_emoji(value, i)
        if found:
            glyph, custom_id = found
            output.append(f'<tg-emoji emoji-id="{custom_id}">{glyph}</tg-emoji>')
            i += len(glyph)
        else:
            output.append(value[i])
            i += 1
    return "".join(output)


def convert_html_text(value: str) -> str:
    """Convert visible emoji only; existing HTML tags/attributes are preserved."""
    if not value or not EMOJI_IDS or not FALLBACK_CUSTOM_EMOJI_ID:
        return value
    output: list[str] = []
    protected_depth = 0
    for part in _HTML_TAG_SPLIT.split(value):
        if not part:
            continue
        if part.startswith("<") and part.endswith(">"):
            closing = _TAG_CLOSE.match(part)
            opening = _TAG_OPEN.match(part)
            name = (closing or opening).group(1).lower() if (closing or opening) else ""
            if name == "tg-emoji":
                if closing:
                    protected_depth = max(0, protected_depth - 1)
                elif not part.rstrip().endswith("/>"):
                    protected_depth += 1
            output.append(part)
        else:
            output.append(part if protected_depth else _convert_plain_text(part))
    return "".join(output)


def _strip_button_emoji(value: str) -> tuple[str, str | None]:
    if not value:
        return value, None
    output: list[str] = []
    first_id: str | None = None
    i = 0
    while i < len(value):
        found = _next_emoji(value, i)
        if found:
            glyph, custom_id = found
            if first_id is None:
                first_id = custom_id
            output.append(" ")
            i += len(glyph)
        else:
            output.append(value[i])
            i += 1
    label = re.sub(r"\s+", " ", "".join(output)).strip()
    return label or _NBSP, first_id


def _is_html_parse_mode(method: TelegramMethod[Any], bot: Bot, item: Any | None = None) -> bool:
    target = item if item is not None else method
    if not hasattr(target, "parse_mode"):
        return False
    parse_mode = getattr(target, "parse_mode")
    if isinstance(parse_mode, Default):
        parse_mode = getattr(getattr(bot, "default", None), "parse_mode", None)
    return parse_mode is not None and str(parse_mode).upper().endswith("HTML")


def _is_channel(chat_id: Any) -> bool:
    if chat_id is None:
        return False
    value = str(chat_id).strip()
    if value in _KNOWN_CHANNEL_IDS or value.startswith("@"):
        return True
    try:
        from app.config import config
        if config.channel_id and value == str(config.channel_id):
            return True
        username = (config.channel_username or "").strip()
        if username and value.lstrip("@").lower() == username.lstrip("@").lower():
            return True
    except (ImportError, TypeError, ValueError):
        pass
    return False


def _transform_keyboard(markup: Any, chat_id: Any = None) -> dict[str, str] | None:
    if markup is None:
        return None
    is_reply = isinstance(markup, ReplyKeyboardMarkup)
    is_inline = isinstance(markup, InlineKeyboardMarkup)
    if not (is_reply or is_inline):
        return None
    rows = markup.keyboard if is_reply else markup.inline_keyboard
    aliases: dict[str, str] = {}
    channel_target = _is_channel(chat_id)
    for row in rows or []:
        for button in row:
            original = getattr(button, "text", None)
            if not isinstance(original, str):
                continue
            clean, custom_id = _strip_button_emoji(original)
            # Main-menu labels use curated semantic icons instead of the generic fallback.
            custom_id = _MAIN_MENU_PREMIUM_ICONS.get(clean, custom_id)
            if clean != original:
                button.text = clean
            if custom_id and not channel_target:
                button.icon_custom_emoji_id = custom_id
            elif custom_id:
                button.icon_custom_emoji_id = None
            if is_reply and clean != original:
                aliases[clean] = original
    return aliases if is_reply else None


def _fallback_button_icons(method: TelegramMethod[Any]) -> bool:
    markup = getattr(method, "reply_markup", None)
    if isinstance(markup, ReplyKeyboardMarkup):
        rows = markup.keyboard
    elif isinstance(markup, InlineKeyboardMarkup):
        rows = markup.inline_keyboard
    else:
        return False
    changed = False
    for row in rows or []:
        for button in row:
            if getattr(button, "icon_custom_emoji_id", None):
                button.icon_custom_emoji_id = None
                changed = True
    return changed


def _fallback_text_ids(method: TelegramMethod[Any]) -> bool:
    if not FALLBACK_CUSTOM_EMOJI_ID:
        return False
    changed = False
    pattern = re.compile(r'(<tg-emoji\s+emoji-id=["\'])\d+(["\']\s*>)')
    for field in ("text", "caption"):
        value = getattr(method, field, None)
        if isinstance(value, str) and "<tg-emoji" in value:
            replacement, count = pattern.subn(
                r"\g<1>" + FALLBACK_CUSTOM_EMOJI_ID + r"\g<2>", value
            )
            if count:
                setattr(method, field, replacement)
                changed = True
    media = getattr(method, "media", None)
    if isinstance(media, list):
        for item in media:
            value = getattr(item, "caption", None)
            if isinstance(value, str) and "<tg-emoji" in value:
                replacement, count = pattern.subn(
                    r"\g<1>" + FALLBACK_CUSTOM_EMOJI_ID + r"\g<2>", value
                )
                if count:
                    item.caption = replacement
                    changed = True
    return changed


class PremiumEmojiMiddleware:
    """Global aiogram API-session middleware for all outgoing text and buttons."""

    async def __call__(self, make_request, bot: Bot, method: TelegramMethod[Any]):
        if _is_html_parse_mode(method, bot):
            for field in ("text", "caption"):
                value = getattr(method, field, None)
                if isinstance(value, str):
                    setattr(method, field, convert_html_text(value))

        # sendMediaGroup carries captions on InputMedia items.
        media = getattr(method, "media", None)
        if isinstance(media, list):
            for item in media:
                caption = getattr(item, "caption", None)
                if isinstance(caption, str) and _is_html_parse_mode(method, bot, item):
                    item.caption = convert_html_text(caption)

        markup = getattr(method, "reply_markup", None)
        if markup is not None:
            aliases = _transform_keyboard(markup, getattr(method, "chat_id", None))
            if aliases is not None:
                chat_id = str(getattr(method, "chat_id", ""))
                if chat_id:
                    _REPLY_BUTTON_ALIASES[chat_id] = aliases
                    if len(_REPLY_BUTTON_ALIASES) > 5000:
                        for stale_chat in list(_REPLY_BUTTON_ALIASES)[:500]:
                            _REPLY_BUTTON_ALIASES.pop(stale_chat, None)

        try:
            return await make_request(bot, method)
        except TelegramBadRequest:
            # Retry with the catalogue's known Premium fallback ID instead of
            # failing the bot or ever reverting to standard emoji text.
            changed = _fallback_button_icons(method)
            changed = _fallback_text_ids(method) or changed
            if not changed:
                raise
            logger.warning("Telegram rejected a Premium emoji ID; retrying with the Premium fallback")
            return await make_request(bot, method)
