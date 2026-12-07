import asyncio
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import (Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, WebAppInfo)
from aiogram.fsm.context import FSMContext
from urllib.parse import urlencode
import json
from sqlalchemy import text
from app.states.states import ListingCreate
from app.keyboards.user_kb import (
    cancel_kb, deal_type_kb, ranks_kb, links_kb, media_done_kb, preview_kb,
    preview_edit_kb, confirm_kb, my_listings_kb, balance_kb
)
from app.utils.formatters import format_listing_preview
from app.utils.validators import parse_positive_int, validate_media_combo
from app.utils.security import safe_edit, safe_answer
from app.services.listing_service import listing_service
from app.services.settings_service import settings_service
from app.services.balance_service import balance_service
from app.config import RANK_OPTIONS, config, MAX_IMPORTANT_SKINS
from app.database.db import async_session
from app.database.repository import UserRepo

router = Router(name="listing_create")
logger = logging.getLogger(__name__)
_PUBLISH_LOCKS: dict[int, asyncio.Lock] = {}

async def _preview_edit_done(state: FSMContext) -> bool:
    data = await state.get_data()
    if not data.get("editing_preview_field"):
        return False
    await state.update_data(editing_preview_field=None)
    await state.set_state(ListingCreate.preview)
    return True



def _empty_draft() -> dict:
    return {
        "deal_type": "SALE",
        "current_rank": None,
        "peak_rank": None,
        "hero_count": None,
        "skin_count": None,
        "win_rate": None,
        "main_hero": None,
        "main_hero_key": None,
        "collection_value": None,
        "important_skins": [],
        "account_links": [],
        "media": [],  # list of (type, file_id)
        "price": None,
        "description": None,
    }



def _skin_picker_webapp_keyboard(mode: str, hero_key: str = "", selected_keys: list[str] | None = None):
    """Launch the visual catalog; Telegram sendData returns the selected keys."""
    base_url = config.webapp_url.rstrip("/")
    picker_url = base_url + "/skin-picker" if base_url.endswith("/miniapp") else base_url + "/miniapp/skin-picker"
    params = {"mode": mode}
    if hero_key:
        params["mainHero"] = hero_key
    if selected_keys:
        params["selected"] = ",".join(str(key) for key in selected_keys[:MAX_IMPORTANT_SKINS])
    url = picker_url + "?" + urlencode(params)
    rows = [[KeyboardButton(text="🎮 Katalogni ochish", web_app=WebAppInfo(url=url))]]
    if mode == "skins":
        rows.append([KeyboardButton(text="⏭ O'tkazib yuborish"), KeyboardButton(text="❌ Bekor qilish")])
    else:
        rows.append([KeyboardButton(text="❌ Bekor qilish")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True, input_field_placeholder="Katalogdan tanlang")


async def _hero_key_by_name(name: str | None) -> str:
    value = str(name or "").strip()
    if not value:
        return ""
    async with async_session() as session:
        row = (await session.execute(text("SELECT key FROM mlbb_heroes WHERE active=TRUE AND lower(name)=lower(:name) LIMIT 1"), {"name": value})).first()
    return str(row[0]) if row else ""

async def _skin_hero_keyboard(page: int = 0):
    page = max(0, int(page))
    page_size = 20
    async with async_session() as session:
        total = int(await session.scalar(text(
            "SELECT count(*) FROM mlbb_heroes WHERE active=TRUE"
        )) or 0)
        rows = (await session.execute(text("""
            SELECT key, name FROM mlbb_heroes
            WHERE active=TRUE
            ORDER BY sort_order, name
            LIMIT :limit OFFSET :offset
        """), {"limit": page_size, "offset": page * page_size})).all()
    if not total:
        return None

    buttons = []
    row = []
    for key, name in rows:
        row.append(InlineKeyboardButton(text=f"🦸 {name}", callback_data=f"skinhero:{key}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    pages = max(1, (total + page_size - 1) // page_size)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"skinhero_page:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{pages}", callback_data="skinhero_page:noop"))
    if (page + 1) * page_size < total:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"skinhero_page:{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="✅ Tanlovni yakunlash", callback_data="skin_finish")])
    buttons.append([InlineKeyboardButton(text="O'tkazib yuborish", callback_data="skin_skip")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data.startswith("skinhero_page:"), StateFilter(ListingCreate.skin_hero))
async def change_skin_hero_page(cb: CallbackQuery, state: FSMContext):
    value = cb.data.rsplit(":", 1)[1]
    if value == "noop":
        await safe_answer(cb)
        return
    page = max(0, int(value))
    await state.update_data(skin_hero_page=page)
    markup = await _skin_hero_keyboard(page)
    await safe_edit(
        cb,
        "9️⃣ <b>Muhim skinlar</b>\nHero tanlang va akkauntda mavjud skinlarni belgilang. "
        "Bir nechta hero bo'yicha tanlashingiz mumkin.",
        reply_markup=markup
    )
    await safe_answer(cb)


async def _skin_names(keys: list[str]) -> list[str]:
    keys = [str(key) for key in (keys or [])[:MAX_IMPORTANT_SKINS] if key]
    if not keys:
        return []
    params = {f"k{i}": key for i, key in enumerate(keys)}
    placeholders = ", ".join(f":k{i}" for i in range(len(keys)))
    async with async_session() as session:
        rows = (await session.execute(
            text(f"SELECT key, name FROM mlbb_skins WHERE active=TRUE AND key IN ({placeholders})"),
            params
        )).all()
    names = {key: name for key, name in rows}
    return [names[key] for key in keys if key in names]


async def _skin_picker(hero_key: str, selected: list[str]):
    async with async_session() as session:
        hero = (await session.execute(
            text("SELECT name FROM mlbb_heroes WHERE key=:key AND active=TRUE"),
            {"key": hero_key}
        )).first()
        skins = (await session.execute(
            text("SELECT key, name, rarity FROM mlbb_skins WHERE hero_key=:key AND active=TRUE ORDER BY sort_order, name"),
            {"key": hero_key}
        )).all()
    rows = []
    for key, name, rarity in skins:
        mark = "✅" if key in selected else "▫️"
        rows.append([InlineKeyboardButton(
            text=f"{mark} {name}"[:60],
            callback_data=f"skin_toggle:{key}"
        )])
    rows.append([InlineKeyboardButton(text="⬅️ Boshqa hero", callback_data="skin_done_hero")])
    rows.append([InlineKeyboardButton(text="✅ Tanlovni yakunlash", callback_data="skin_finish")])
    title = hero[0] if hero else hero_key
    note = f"🦸 <b>{title}</b> — sizda bor muhim skinlarni belgilang.\n✅ Tanlangan: {len(selected)} ta"
    if not skins:
        note += "\n\nBu hero uchun skin hali katalogga qo'shilmagan."
    return note, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("skinhero:"), StateFilter(ListingCreate.skin_hero))
async def choose_skin_hero(cb: CallbackQuery, state: FSMContext):
    hero_key = cb.data.split(":", 1)[1]
    await state.update_data(current_skin_hero=hero_key)
    await state.set_state(ListingCreate.important_skins)
    data = await state.get_data()
    note, markup = await _skin_picker(hero_key, data["draft"].get("important_skins", []))
    await safe_edit(cb, note, reply_markup=markup)
    await safe_answer(cb)


@router.callback_query(F.data.startswith("skin_toggle:"), StateFilter(ListingCreate.important_skins))
async def toggle_important_skin(cb: CallbackQuery, state: FSMContext):
    skin_key = cb.data.split(":", 1)[1]
    data = await state.get_data()
    draft = data["draft"]
    selected = draft.setdefault("important_skins", [])
    if skin_key in selected:
        selected.remove(skin_key)
    else:
        if len(selected) >= MAX_IMPORTANT_SKINS:
            await safe_answer(cb, "Bir e'londa ko'pi bilan 6 ta muhim skin tanlash mumkin.", show_alert=True)
            return
        selected.append(skin_key)
    await state.update_data(draft=draft)
    note, markup = await _skin_picker(data.get("current_skin_hero", ""), selected)
    await safe_edit(cb, note, reply_markup=markup)
    await safe_answer(cb)


@router.callback_query(F.data == "skin_done_hero", StateFilter(ListingCreate.important_skins))
async def skin_done_hero(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    page = max(0, int(data.get("skin_hero_page", 0) or 0))
    await state.set_state(ListingCreate.skin_hero)
    markup = await _skin_hero_keyboard(page)
    await safe_edit(cb, "🦸 Yana hero tanlaysizmi? Muhim skinlarni belgilang:", reply_markup=markup)
    await safe_answer(cb)


async def _finish_skin_selection(message_or_callback, state: FSMContext):
    data = await state.get_data()
    data["draft"]["important_skins_names"] = await _skin_names(data["draft"].get("important_skins", []))
    if data.get("editing_preview_field"):
        await state.update_data(editing_preview_field=None, current_skin_hero=None, draft=data["draft"])
        await state.set_state(ListingCreate.preview)
        if isinstance(message_or_callback, CallbackQuery):
            await safe_edit(message_or_callback, format_listing_preview(data["draft"]), reply_markup=preview_kb())
            await safe_answer(message_or_callback)
        else:
            await message_or_callback.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.account_links)
    await state.update_data(current_skin_hero=None, draft=data["draft"])
    text_out = "🔗 <b>Akkauntda bog'langan xizmatlarni belgilang:</b>"
    if data["draft"].get("important_skins"):
        text_out += f"\n✅ {len(data['draft']['important_skins'])} ta muhim skin tanlandi."
    if isinstance(message_or_callback, CallbackQuery):
        await safe_edit(message_or_callback, text_out, reply_markup=links_kb([]))
        await safe_answer(message_or_callback)
    else:
        await message_or_callback.answer(text_out, reply_markup=links_kb([]))


@router.callback_query(F.data.in_({"skin_finish", "skin_skip"}), StateFilter(ListingCreate.skin_hero, ListingCreate.important_skins))
async def finish_skin_selection(cb: CallbackQuery, state: FSMContext):
    await _finish_skin_selection(cb, state)


@router.message(F.web_app_data)
async def handle_miniapp_handoff(msg: Message, state: FSMContext):
    """Handle navigation requests sent by the Mini App keyboard launch."""
    try:
        payload = json.loads(msg.web_app_data.data or "{}")
    except (TypeError, ValueError):
        await msg.answer("Mini App so'rovi noto'g'ri.")
        return
    action = payload.get("action")
    if action == "select_main_hero":
        if await state.get_state() != ListingCreate.main_hero.state:
            await msg.answer("Bu tanlov oynasi eskirgan. E'lon yaratishdagi asosiy hero bosqichini qayta oching.", reply_markup=ReplyKeyboardRemove())
            return
        data = await state.get_data()
        draft = data.get("draft")
        hero_key = str(payload.get("heroKey") or "").strip()
        if not isinstance(draft, dict) or not hero_key:
            await msg.answer("Tanlov oynasi eskirgan. E'lon yaratishni qaytadan oching.", reply_markup=ReplyKeyboardRemove())
            return
        async with async_session() as session:
            hero = (await session.execute(
                text("SELECT key, name FROM mlbb_heroes WHERE key=:key AND active=TRUE"),
                {"key": hero_key},
            )).first()
        if not hero:
            await msg.answer("Bu qahramon katalogda topilmadi. Qayta tanlang.", reply_markup=ReplyKeyboardRemove())
            return
        draft["main_hero"] = hero[1]
        draft["main_hero_key"] = hero[0]
        await state.update_data(draft=draft)
        await msg.answer("✅ Asosiy qahramon tanlandi.", reply_markup=ReplyKeyboardRemove())
        if await _preview_edit_done(state):
            await msg.answer(format_listing_preview(draft), reply_markup=preview_kb())
        else:
            await state.set_state(ListingCreate.collection_value)
            await msg.answer("8️⃣ <b>Kolleksiya qiymati</b>ni kiriting (masalan: 52000):", reply_markup=cancel_kb())
        return
    if action == "select_important_skins":
        if await state.get_state() != ListingCreate.skin_hero.state:
            await msg.answer("Bu skin tanlov oynasi eskirgan. E'lon yaratishdagi skin bosqichini qayta oching.", reply_markup=ReplyKeyboardRemove())
            return
        data = await state.get_data()
        draft = data.get("draft")
        raw_keys = payload.get("skinKeys", [])
        if not isinstance(draft, dict) or not isinstance(raw_keys, list):
            await msg.answer("Tanlov oynasi eskirgan yoki ma'lumot noto'g'ri. Qayta oching.", reply_markup=ReplyKeyboardRemove())
            return
        skin_keys = list(dict.fromkeys(str(key).strip() for key in raw_keys if isinstance(key, str) and key.strip()))
        if len(skin_keys) > MAX_IMPORTANT_SKINS:
            await msg.answer(f"Bir e'londa ko'pi bilan {MAX_IMPORTANT_SKINS} ta muhim skin tanlash mumkin.", reply_markup=ReplyKeyboardRemove())
            return
        skin_names = await _skin_names(skin_keys)
        if len(skin_names) != len(skin_keys):
            await msg.answer("Tanlangan skinlardan biri katalogda topilmadi. Katalogni qayta ochib tanlang.", reply_markup=ReplyKeyboardRemove())
            return
        draft["important_skins"] = skin_keys
        draft["important_skins_names"] = skin_names
        await state.update_data(draft=draft)
        await msg.answer("✅ Skinlar tanlovi saqlandi.", reply_markup=ReplyKeyboardRemove())
        await _finish_skin_selection(msg, state)
        return
    if action == "create_listing":
        await start_create(msg, state)
    elif action == "my_listings":
        await state.clear()
        await msg.answer("📋 <b>E'lonlarim</b>\n\nBo'limni tanlang:", reply_markup=my_listings_kb())
    elif action == "balance":
        await state.clear()
        await msg.answer("💰 <b>Balans</b>\n\nKerakli amalni tanlang:", reply_markup=balance_kb())
    else:
        await msg.answer("Mini App amali tanilmadi. Bot menyusidan kerakli bo'limni oching.")


@router.message(F.text == "➕ E'LON BERISH")
async def start_create(msg: Message, state: FSMContext):
    await state.set_state(ListingCreate.deal_type)
    await state.update_data(draft=_empty_draft())
    await msg.answer(
        "1️⃣ <b>E'lon turini</b> tanlang:",
        reply_markup=deal_type_kb()
    )

@router.callback_query(F.data.startswith("deal_type:"), StateFilter(ListingCreate.deal_type))
async def set_deal_type(cb: CallbackQuery, state: FSMContext):
    deal_type = cb.data.split(":", 1)[1]
    data = await state.get_data()
    data["draft"]["deal_type"] = deal_type
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await safe_edit(cb, format_listing_preview(data["draft"]), reply_markup=preview_kb())
        await safe_answer(cb)
        return
    await state.set_state(ListingCreate.current_rank)
    await safe_edit(cb, "2️⃣ <b>Hozirgi rank</b>ni tanlang:", reply_markup=ranks_kb("cr"))
    await safe_answer(cb)


@router.callback_query(F.data.startswith("cr:"), StateFilter(ListingCreate.current_rank))
async def set_current_rank(cb: CallbackQuery, state: FSMContext):
    rank = cb.data.split(":", 1)[1]
    data = await state.get_data()
    draft = data["draft"]
    draft["current_rank"] = rank
    await state.update_data(draft=draft)
    if await _preview_edit_done(state):
        await safe_edit(cb, format_listing_preview(draft), reply_markup=preview_kb())
        await safe_answer(cb)
        return
    await state.set_state(ListingCreate.peak_rank)
    await safe_edit(cb, "3️⃣ <b>Eng yuqori (peak) rank</b>ni tanlang:",
                    reply_markup=ranks_kb("pr"))
    await safe_answer(cb)


@router.callback_query(F.data.startswith("pr:"), StateFilter(ListingCreate.peak_rank))
async def set_peak_rank(cb: CallbackQuery, state: FSMContext):
    rank = cb.data.split(":", 1)[1]
    data = await state.get_data()
    draft = data["draft"]
    draft["peak_rank"] = rank
    await state.update_data(draft=draft)
    if await _preview_edit_done(state):
        await safe_edit(cb, format_listing_preview(draft), reply_markup=preview_kb())
        await safe_answer(cb)
        return
    await state.set_state(ListingCreate.hero_count)
    await safe_edit(cb, "4️⃣ <b>Hero soni</b>ni kiriting (masalan: 87):", reply_markup=cancel_kb())
    await safe_answer(cb)


@router.message(StateFilter(ListingCreate.hero_count), F.text)
async def set_hero(msg: Message, state: FSMContext):
    v = parse_positive_int(msg.text, min_v=1, max_v=10000)
    if v is None:
        await msg.answer("❌ Iltimos, to'g'ri musbat son kiriting.")
        return
    data = await state.get_data()
    data["draft"]["hero_count"] = v
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.skin_count)
    await msg.answer("5️⃣ <b>Skin soni</b>ni kiriting (masalan: 143):", reply_markup=cancel_kb())


@router.message(StateFilter(ListingCreate.skin_count), F.text)
async def set_skin(msg: Message, state: FSMContext):
    v = parse_positive_int(msg.text, min_v=1, max_v=10000)
    if v is None:
        await msg.answer("❌ Iltimos, to'g'ri musbat son kiriting.")
        return
    data = await state.get_data()
    data["draft"]["skin_count"] = v
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.win_rate)
    await msg.answer("6️⃣ <b>Win Rate</b>ni kiriting (masalan: 72.4):", reply_markup=cancel_kb())

@router.message(StateFilter(ListingCreate.win_rate), F.text)
async def set_win_rate(msg: Message, state: FSMContext):
    try:
        v = float(msg.text.strip().replace(",", "."))
    except ValueError:
        v = -1
    if not 0 <= v <= 100:
        await msg.answer("❌ Win Rate 0 dan 100 gacha bo'lishi kerak.")
        return
    value = f"{v:.1f}".rstrip("0").rstrip(".")
    data = await state.get_data()
    data["draft"]["win_rate"] = value
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.main_hero)
    await msg.answer(
        "7️⃣ <b>Asosiy qahramonni tanlang</b>\n\n"
        "Qahramon nomini qidiring va rasmini ko'rib belgilang. Istasangiz nomini matn qilib ham yuborishingiz mumkin.",
        reply_markup=_skin_picker_webapp_keyboard("main_hero"),
    )

@router.message(StateFilter(ListingCreate.main_hero, ListingCreate.skin_hero), F.text == "❌ Bekor qilish")
async def cancel_visual_catalog(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("E'lon yaratish bekor qilindi.", reply_markup=ReplyKeyboardRemove())


@router.message(StateFilter(ListingCreate.skin_hero), F.text == "⏭ O'tkazib yuborish")
async def skip_visual_skins(msg: Message, state: FSMContext):
    await msg.answer("Muhim skinlar o'tkazib yuborildi.", reply_markup=ReplyKeyboardRemove())
    await _finish_skin_selection(msg, state)


@router.message(StateFilter(ListingCreate.main_hero), F.text)
async def set_main_hero(msg: Message, state: FSMContext):
    value = msg.text.strip()[:128]
    if not value:
        await msg.answer("❌ Main Hero nomini kiriting.")
        return
    hero_key = await _hero_key_by_name(value)
    if not hero_key:
        await msg.answer(
            "❌ Bunday qahramon katalogda topilmadi. "
            "«🎮 Katalogni ochish» tugmasidan tanlang yoki hero nomini to‘liq yozing."
        )
        return
    async with async_session() as session:
        hero = (await session.execute(
            text("SELECT name FROM mlbb_heroes WHERE key=:key AND active=TRUE"),
            {"key": hero_key},
        )).first()
    if not hero:
        await msg.answer("❌ Qahramon katalogdan topilmadi. Qayta tanlang.")
        return
    data = await state.get_data()
    data["draft"]["main_hero"] = hero[0]
    data["draft"]["main_hero_key"] = hero_key
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.collection_value)
    await msg.answer("8️⃣ <b>Kolleksiya qiymati</b>ni kiriting (masalan: 52000):", reply_markup=cancel_kb())

@router.message(StateFilter(ListingCreate.collection_value), F.text)
async def set_collection_value(msg: Message, state: FSMContext):
    v = parse_positive_int(msg.text, min_v=0, max_v=10_000_000)
    if v is None:
        await msg.answer("❌ To'g'ri kolleksiya qiymatini kiriting.")
        return
    data = await state.get_data()
    data["draft"]["collection_value"] = v
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.skin_hero)
    hero_key = data["draft"].get("main_hero_key") or await _hero_key_by_name(data["draft"].get("main_hero"))
    await state.update_data(main_hero_key=hero_key)
    await msg.answer(
        "9️⃣ <b>Muhim skinlarni rasmdan tanlang</b>\n\n"
        "Asosiy qahramoningiz oldindan tanlangan bo'ladi. Skinni nomidan emas, rasmini ko'rib belgilang. "
        "Boshqa qahramonlarni ham shu oynada qo'shishingiz mumkin.",
        reply_markup=_skin_picker_webapp_keyboard(
            "skins",
            hero_key=hero_key,
            selected_keys=data["draft"].get("important_skins", []),
        ),
    )


@router.callback_query(F.data.startswith("link_toggle:"), StateFilter(ListingCreate.account_links))
async def toggle_link(cb: CallbackQuery, state: FSMContext):
    name = cb.data.split(":", 1)[1]
    data = await state.get_data()
    links = data["draft"]["account_links"]
    if name in links:
        links.remove(name)
    else:
        links.append(name)
    data["draft"]["account_links"] = links
    await state.update_data(draft=data["draft"])
    await safe_edit(cb, "9️⃣ Akkauntda <b>bog'langan</b> xizmatlarni belgilang:",
                    reply_markup=links_kb(links))
    await safe_answer(cb)


@router.callback_query(F.data == "links_done", StateFilter(ListingCreate.account_links))
async def links_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if await _preview_edit_done(state):
        await safe_edit(cb, format_listing_preview(data["draft"]), reply_markup=preview_kb())
        await safe_answer(cb)
        return
    await state.set_state(ListingCreate.media)
    await state.update_data(draft=data["draft"])
    await safe_edit(
        cb,
        "🔟 <b>Media</b> yuboring:\n"
        "• 1 tagacha rasm\n"
        "• 2 tagacha rasm\n"
        "• 1 ta video\n\n"
        "Rasmlarni rasm sifatida yuboring.",
        reply_markup=media_done_kb()
    )
    await safe_answer(cb)


@router.message(StateFilter(ListingCreate.media), F.photo)
async def add_photo(msg: Message, state: FSMContext):
    data = await state.get_data()
    media = data["draft"]["media"]
    if any(t == "video" for t, _ in media):
        await msg.answer("❌ Video bilan rasm aralashtirib bo'lmaydi.")
        return
    photos = [m for m in media if m[0] == "photo"]
    if len(photos) >= 2:
        await msg.answer("❌ Maksimum 2 ta rasm.")
        return
    file_id = msg.photo[-1].file_id
    media.append(("photo", file_id))
    data["draft"]["media"] = media
    await state.update_data(draft=data["draft"])
    await msg.answer(f"✅ Rasm qabul qilindi ({len(media)} ta). Yana yuborishingiz mumkin.", reply_markup=media_done_kb())


@router.message(StateFilter(ListingCreate.media), F.video)
async def add_video(msg: Message, state: FSMContext):
    data = await state.get_data()
    media = data["draft"]["media"]
    if media:
        await msg.answer("❌ Faqat 1 ta video yuborilishi mumkin va boshqa media bilan aralashmaydi.")
        return
    data["draft"]["media"] = [("video", msg.video.file_id)]
    await state.update_data(draft=data["draft"])
    await msg.answer("✅ Video qabul qilindi.", reply_markup=media_done_kb())


@router.callback_query(F.data == "media_reset", StateFilter(ListingCreate.media))
async def media_reset(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    data["draft"]["media"] = []
    await state.update_data(draft=data["draft"])
    await safe_edit(cb, "🔄 Media tozalandi. Qayta yuboring:", reply_markup=media_done_kb())
    await safe_answer(cb)


@router.callback_query(F.data == "media_done", StateFilter(ListingCreate.media))
async def media_done(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not validate_media_combo(data["draft"]["media"]):
        await safe_answer(cb, "❌ 1-2 rasm yoki 1 video yuboring", show_alert=True)
        return
    if await _preview_edit_done(state):
        await safe_edit(cb, format_listing_preview(data["draft"]), reply_markup=preview_kb())
        await safe_answer(cb)
        return
    await state.set_state(ListingCreate.price)
    await safe_edit(cb, "1️⃣1️⃣ <b>Narxni</b> so'mda kiriting (masalan: 350000):",
                    reply_markup=cancel_kb())
    await safe_answer(cb)


@router.message(StateFilter(ListingCreate.price), F.text)
async def set_price(msg: Message, state: FSMContext):
    v = parse_positive_int(msg.text, min_v=1000, max_v=1_000_000_000)
    if v is None:
        await msg.answer("❌ To'g'ri narx kiriting (kamida 1 000 so'm).")
        return
    data = await state.get_data()
    data["draft"]["price"] = v
    await state.update_data(draft=data["draft"])
    if await _preview_edit_done(state):
        await msg.answer(format_listing_preview(data["draft"]), reply_markup=preview_kb())
        return
    await state.set_state(ListingCreate.description)
    await msg.answer(
        "1️⃣2️⃣ Qo'shimcha <b>tavsif</b> kiriting (ixtiyoriy).\n"
        "O'tkazib yuborish uchun <b>-</b> yuboring.",
        reply_markup=cancel_kb()
    )


@router.message(StateFilter(ListingCreate.description), F.text)
async def set_desc(msg: Message, state: FSMContext):
    text = msg.text.strip()
    data = await state.get_data()
    if text == "-":
        data["draft"]["description"] = None
    else:
        data["draft"]["description"] = text[:800]
    await state.update_data(draft=data["draft"])
    await state.set_state(ListingCreate.preview)
    preview = format_listing_preview(data["draft"])
    await msg.answer(preview, reply_markup=preview_kb())


@router.callback_query(F.data == "preview_edit", StateFilter(ListingCreate.preview))
async def preview_edit(cb: CallbackQuery, state: FSMContext):
    await safe_edit(cb, "✏️ Qaysi maydonni o'zgartirmoqchisiz?", reply_markup=preview_edit_kb())
    await safe_answer(cb)


@router.callback_query(F.data == "preview_back", StateFilter(ListingCreate.preview))
async def preview_back(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await safe_edit(cb, format_listing_preview(data["draft"]), reply_markup=preview_kb())
    await safe_answer(cb)


@router.callback_query(F.data.startswith("edit_field:"), StateFilter(ListingCreate.preview))
async def edit_field(cb: CallbackQuery, state: FSMContext):
    field = cb.data.split(":", 1)[1]
    data = await state.get_data()
    draft = data["draft"]
    await state.update_data(editing_preview_field=field)
    if field == "deal_type":
        await state.set_state(ListingCreate.deal_type)
        await safe_edit(cb, "🔥 E'lon turini tanlang:", reply_markup=deal_type_kb())
    elif field == "current_rank":
        await state.set_state(ListingCreate.current_rank)
        await safe_edit(cb, "🏆 Hozirgi rankni tanlang:", reply_markup=ranks_kb("cr"))
    elif field == "peak_rank":
        await state.set_state(ListingCreate.peak_rank)
        await safe_edit(cb, "⭐ Peak rankni tanlang:", reply_markup=ranks_kb("pr"))
    elif field == "win_rate":
        await state.set_state(ListingCreate.win_rate)
        await safe_edit(cb, "🎯 Yangi Win Rate:", reply_markup=cancel_kb())
    elif field == "main_hero":
        await state.set_state(ListingCreate.main_hero)
        await safe_edit(cb, "🦸 Asosiy qahramonni katalogdan tanlang:", reply_markup=cancel_kb())
        await cb.message.answer("👇 Hero rasmlaridan tanlang yoki nomini yozing:", reply_markup=_skin_picker_webapp_keyboard("main_hero"))
    elif field == "collection_value":
        await state.set_state(ListingCreate.collection_value)
        await safe_edit(cb, "💎 Yangi kolleksiya qiymati:", reply_markup=cancel_kb())
    elif field == "important_skins":
        await state.set_state(ListingCreate.skin_hero)
        hero_key = draft.get("main_hero_key") or await _hero_key_by_name(draft.get("main_hero"))
        await safe_edit(cb, "🌟 Skinlarni rasmlaridan ko'rib yangilang:", reply_markup=cancel_kb())
        await cb.message.answer(
            "👇 Skin katalogini oching. Oldingi tanlovlaringiz belgilangan holda chiqadi:",
            reply_markup=_skin_picker_webapp_keyboard("skins", hero_key=hero_key, selected_keys=draft.get("important_skins", [])),
        )
    elif field == "hero_count":
        await state.set_state(ListingCreate.hero_count)
        await safe_edit(cb, "🦸 Hero sonini kiriting:", reply_markup=cancel_kb())
    elif field == "skin_count":
        await state.set_state(ListingCreate.skin_count)
        await safe_edit(cb, "🎨 Skin sonini kiriting:", reply_markup=cancel_kb())
    elif field == "account_links":
        await state.set_state(ListingCreate.account_links)
        await safe_edit(cb, "🔗 Linklarni belgilang:", reply_markup=links_kb(draft["account_links"]))
    elif field == "media":
        draft["media"] = []
        await state.update_data(draft=draft)
        await state.set_state(ListingCreate.media)
        await safe_edit(cb, "📷 Media yuboring:", reply_markup=media_done_kb())
    elif field == "price":
        await state.set_state(ListingCreate.price)
        await safe_edit(cb, "💰 Narxni kiriting:", reply_markup=cancel_kb())
    elif field == "description":
        await state.set_state(ListingCreate.description)
        await safe_edit(cb, "📝 Tavsif kiriting (yoki - yuboring):", reply_markup=cancel_kb())
    await safe_answer(cb)


@router.callback_query(F.data == "publish_listing", StateFilter(ListingCreate.preview))
async def publish(cb: CallbackQuery, state: FSMContext):
    lock = _PUBLISH_LOCKS.setdefault(cb.from_user.id, asyncio.Lock())
    async with lock:
        if await state.get_state() != ListingCreate.preview.state:
            await safe_answer(cb, "E'lon joylash jarayoni allaqachon bajarilmoqda.")
            return
        await state.set_state(ListingCreate.publishing)
        try:
            await _publish_listing_flow(cb, state)
        except Exception:
            logger.exception("Unhandled publish callback error for user %s", cb.from_user.id)
            try:
                await cb.message.answer("❌ E'lonni joylashda texnik xatolik yuz berdi. Balans holatini tekshiring.")
            except Exception:
                pass
        finally:
            await state.clear()


async def _publish_listing_flow(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    draft = data["draft"]
    tg_id = cb.from_user.id

    # Validate draft
    if not all([draft["current_rank"], draft["peak_rank"], draft["hero_count"],
                draft["skin_count"], draft["price"], draft["media"]]):
        await safe_answer(cb, "❌ Ma'lumotlar to'liq emas", show_alert=True)
        return

    price = await settings_service.get_int("listing_create_price", 2000)

    # Create and persist the draft exactly once. This is also needed when
    # the user must top up their balance and continue later.
    try:
        listing = await listing_service.create_draft(
            tg_id,
            deal_type=draft["deal_type"],
            current_rank=draft["current_rank"],
            peak_rank=draft["peak_rank"],
            hero_count=draft["hero_count"],
            skin_count=draft["skin_count"],
            win_rate=draft["win_rate"],
            main_hero=draft["main_hero"],
            collection_value=draft["collection_value"],
            important_skins=json.dumps(draft.get("important_skins", [])),
            account_links=draft["account_links"],
            price=draft["price"],
            description=draft["description"] or "",
        )
        await listing_service.save_media(listing.id, draft["media"])
    except Exception as e:
        await cb.message.answer(f"❌ Draftni saqlab bo'lmadi: {e}")
        await state.clear()
        return

    bal = await balance_service.get_balance(tg_id)
    if bal < price:
        await safe_answer(cb, "Balans yetarli emas", show_alert=False)
        await cb.message.answer(
            "❌ <b>Balans yetarli emas</b>\n\n"
            f"E'lon joylash: <b>{price:,} so'm</b>\n".replace(",", " ") +
            f"Balansingiz: <b>{bal:,} so'm</b>\n\n".replace(",", " ") +
            "Avval balansingizni to'ldiring.\n\n"
            "Draft saqlandi — balans to'ldirilgach davom ettirishingiz mumkin.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💰 BALANSNI TO'LDIRISH", callback_data=f"bal_deposit:{listing.id}")],
            ])
        )
        await state.clear()
        return

    # Publish the persisted draft. activate_and_publish performs the balance
    # debit and refunds automatically if channel publication fails.
    await safe_answer(cb, "⏳ Joylanmoqda...")
    ok, msg = await listing_service.activate_and_publish(listing.id, tg_id)
    if ok:
        await cb.message.answer(
            f"✅ <b>E'lon #{listing.id} muvaffaqiyatli joylandi!</b>\n\n"
            "E'lon kanalga va Mini App Marketplace'ga birgalikda chiqarildi."
        )
    else:
        await cb.message.answer(f"❌ {msg}")
    await state.clear()


@router.callback_query(F.data == "publish_marketplace", StateFilter(ListingCreate.preview))
async def publish_marketplace(cb: CallbackQuery, state: FSMContext):
    # Backward compatibility for old Telegram messages: same single publication,
    # same single so'm fee, same channel post and Mini App listing.
    await publish(cb, state)



@router.callback_query(F.data == "cancel_fsm")
async def cancel_fsm(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(cb, "❌ Bekor qilindi.", reply_markup=None)
    await safe_answer(cb)


@router.callback_query(F.data == "cancel_confirm")
async def cancel_confirm(cb: CallbackQuery, state: FSMContext):
    await safe_edit(cb, "❌ Bekor qilindi.")
    await safe_answer(cb)