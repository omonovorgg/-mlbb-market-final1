import re
from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import text

from app.config import config
from app.database.db import async_session
from app.filters.admin_filter import AdminFilter
from app.states.states import AdminCatalog
from app.utils.security import safe_answer, safe_edit


router = Router(name="admin_catalog")
router.message.filter(AdminFilter())
router.callback_query.filter(AdminFilter())

RARITIES = [
    ("basic", "Basic"),
    ("elite", "Elite"),
    ("special", "Special"),
    ("epic", "Epic"),
    ("collector", "Collector"),
    ("legend", "Legend"),
    ("starlight", "Starlight"),
    ("zodiac", "Zodiac"),
    ("collaboration", "Collaboration"),
    ("limited", "Limited"),
]
PAGE_SIZE = 16


def _slug(value: str, maximum: int = 40) -> str:
    value = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower()).strip("-_")
    value = re.sub(r"-{2,}", "-", value)
    return (value[:maximum].strip("-_") or "item")


def _menu_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="➕ Hero qo'shish", callback_data="adcat:hero_add"),
            InlineKeyboardButton(text="➕ Skin qo'shish", callback_data="adcat:skin_add"),
        ],
        [InlineKeyboardButton(text="📋 Hero / skin katalogi", callback_data="adcat:list:0")],
    ]
    if config.webapp_url:
        rows.append([InlineKeyboardButton(text="🖼 Rasmlarni yuklash — Mini App", url=config.webapp_url)])
    rows.append([InlineKeyboardButton(text="⬅️ Admin panel", callback_data="ad:panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _catalog_counts():
    async with async_session() as session:
        heroes = await session.scalar(text("SELECT count(*) FROM mlbb_heroes WHERE active=TRUE")) or 0
        skins = await session.scalar(text("SELECT count(*) FROM mlbb_skins WHERE active=TRUE")) or 0
        return int(heroes), int(skins)


async def _show_menu(target, state: FSMContext, edit: bool = False):
    await state.clear()
    heroes, skins = await _catalog_counts()
    body = (
        "🎮 <b>MLBB HERO / SKIN KATALOGI</b>\n\n"
        f"🦸 Faol hero: <b>{heroes}</b> ta\n"
        f"🎨 Faol skin: <b>{skins}</b> ta\n\n"
        "Hero qo'shing yoki mavjud hero ichiga skin biriktiring. "
        "Rasmlarni keyin Mini App Admin panelidan yuklashingiz mumkin."
    )
    if isinstance(target, CallbackQuery):
        if edit:
            await safe_edit(target, body, reply_markup=_menu_kb())
        else:
            await target.message.answer(body, reply_markup=_menu_kb())
        await safe_answer(target)
    else:
        await target.answer(body, reply_markup=_menu_kb())


async def _hero_keyboard(page: int, prefix: str) -> InlineKeyboardMarkup:
    async with async_session() as session:
        total = int(await session.scalar(text("SELECT count(*) FROM mlbb_heroes WHERE active=TRUE")) or 0)
        rows = (await session.execute(text("""
            SELECT h.key, h.name, count(s.key) AS skin_count
            FROM mlbb_heroes h
            LEFT JOIN mlbb_skins s ON s.hero_key=h.key AND s.active=TRUE
            WHERE h.active=TRUE
            GROUP BY h.key, h.name, h.sort_order
            ORDER BY h.sort_order, h.name
            LIMIT :limit OFFSET :offset
        """), {"limit": PAGE_SIZE, "offset": page * PAGE_SIZE})).all()

    buttons = []
    row = []
    for key, name, skin_count in rows:
        row.append(InlineKeyboardButton(
            text=f"🦸 {name} · {skin_count} skin"[:60],
            callback_data=f"adcat:hero:{key}"
        ))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"{prefix}:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{pages}", callback_data="adcat:noop"))
    if (page + 1) * PAGE_SIZE < total:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"{prefix}:{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="⬅️ Katalog menyusi", callback_data="adcat:open")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "adcat:open")
async def open_catalog(cb: CallbackQuery, state: FSMContext):
    await _show_menu(cb, state, edit=True)


@router.callback_query(F.data == "adcat:noop")
async def catalog_noop(cb: CallbackQuery):
    await safe_answer(cb)


@router.callback_query(F.data == "adcat:hero_add")
async def start_add_hero(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(AdminCatalog.hero_name)
    await safe_edit(
        cb,
        "➕ <b>Yangi hero qo'shish</b>\n\nHero nomini yuboring (masalan: Miya). "
        "Rasmni keyin Mini App Admin panelidan qo'shish mumkin.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcat:cancel")]
        ])
    )
    await safe_answer(cb)


@router.message(StateFilter(AdminCatalog.hero_name), F.text)
async def save_hero_name(msg: Message, state: FSMContext):
    name = msg.text.strip()
    if not name or len(name) > 96:
        await msg.answer("Hero nomi 1–96 belgi bo'lishi kerak. Qayta yuboring.")
        return

    base_key = _slug(name, 32)
    async with async_session() as session:
        existing = (await session.execute(
            text("SELECT key, name FROM mlbb_heroes WHERE lower(name)=lower(:name) LIMIT 1"),
            {"name": name}
        )).first()
        if existing:
            await session.execute(
                text("UPDATE mlbb_heroes SET active=TRUE WHERE key=:key"),
                {"key": existing[0]}
            )
            await session.commit()
            await state.clear()
            await msg.answer(
                f"ℹ️ <b>{escape(existing[1])}</b> katalogda oldin bor edi. Faollashtirildi.",
                reply_markup=_menu_kb()
            )
            return

        key = base_key
        suffix = 2
        while await session.scalar(text("SELECT 1 FROM mlbb_heroes WHERE key=:key"), {"key": key}):
            tail = f"-{suffix}"
            key = base_key[:32-len(tail)] + tail
            suffix += 1
        sort_order = int(await session.scalar(text("SELECT COALESCE(MAX(sort_order),0)+1 FROM mlbb_heroes")) or 1)
        await session.execute(text("""
            INSERT INTO mlbb_heroes (key, name, role, image_url, image_data, active, sort_order)
            VALUES (:key, :name, '', NULL, NULL, TRUE, :sort)
        """), {"key": key, "name": name, "sort": sort_order})
        await session.commit()

    await state.clear()
    await msg.answer(
        f"✅ Hero saqlandi: <b>{escape(name)}</b>\n"
        "Rasm biriktirilmagan. Keyin Mini App Admin panelida rasm yuklashingiz mumkin.",
        reply_markup=_menu_kb()
    )


@router.callback_query(F.data == "adcat:skin_add")
async def start_add_skin(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(catalog_mode="pick_skin", hero_page=0)
    await safe_edit(
        cb,
        "🎨 <b>Skin qo'shish</b>\n\nSkin qaysi heroga tegishli? Hero tanlang:",
        reply_markup=await _hero_keyboard(0, "adcat:pickpage")
    )
    await safe_answer(cb)


@router.callback_query(F.data.startswith("adcat:pickpage:"))
async def skin_hero_page(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if data.get("catalog_mode") != "pick_skin":
        await safe_answer(cb, "Skin qo'shish bo'limini qayta oching.")
        return
    page = max(0, int(cb.data.rsplit(":", 1)[1]))
    await state.update_data(hero_page=page)
    await safe_edit(
        cb,
        "🎨 <b>Skin qo'shish</b>\n\nSkin qaysi heroga tegishli? Hero tanlang:",
        reply_markup=await _hero_keyboard(page, "adcat:pickpage")
    )
    await safe_answer(cb)


@router.callback_query(F.data.startswith("adcat:list:"))
async def list_catalog(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    page = max(0, int(cb.data.rsplit(":", 1)[1]))
    await safe_edit(
        cb,
        "📋 <b>HERO / SKIN KATALOGl</b>\nHero tanlang — uning ichidagi skinlar soni ko'rsatiladi:",
        reply_markup=await _hero_keyboard(page, "adcat:list")
    )
    await safe_answer(cb)


@router.callback_query(F.data.startswith("adcat:hero:"))
async def choose_catalog_hero(cb: CallbackQuery, state: FSMContext):
    hero_key = cb.data.rsplit(":", 1)[1]
    data = await state.get_data()

    async with async_session() as session:
        hero = (await session.execute(
            text("SELECT name FROM mlbb_heroes WHERE key=:key AND active=TRUE"),
            {"key": hero_key}
        )).first()
        skins = (await session.execute(text("""
            SELECT key, name, rarity FROM mlbb_skins
            WHERE hero_key=:hero AND active=TRUE
            ORDER BY sort_order, name
        """), {"hero": hero_key})).all()

    if not hero:
        await safe_answer(cb, "Hero topilmadi yoki yashirilgan.", show_alert=True)
        return

    if data.get("catalog_mode") == "pick_skin":
        await state.update_data(pending_hero_key=hero_key)
        await state.set_state(AdminCatalog.skin_name)
        await safe_edit(
            cb,
            f"🎨 <b>{escape(hero[0])}</b> uchun yangi skin nomini yuboring.\n\n"
            "Masalan: Aspirants Angela. Rasmni keyin qo'shishingiz mumkin.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcat:cancel")]
            ])
        )
        await safe_answer(cb)
        return

    skin_lines = [f"• {escape(name)} — {escape(rarity)}" for _, name, rarity in skins[:30]]
    body = f"🦸 <b>{escape(hero[0])}</b>\nSkinlar: <b>{len(skins)}</b> ta"
    if skin_lines:
        body += "\n\n" + "\n".join(skin_lines)
        if len(skins) > 30:
            body += f"\n… yana {len(skins)-30} ta"
    else:
        body += "\n\nHozircha skin qo'shilmagan."
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Shu heroga skin qo'shish", callback_data=f"adcat:skinfor:{hero_key}")],
        [InlineKeyboardButton(text="⬅️ Hero ro'yxati", callback_data="adcat:list:0")],
        [InlineKeyboardButton(text="⬅️ Katalog menyusi", callback_data="adcat:open")],
    ])
    await safe_edit(cb, body, reply_markup=kb)
    await safe_answer(cb)


@router.callback_query(F.data.startswith("adcat:skinfor:"))
async def start_skin_for_hero(cb: CallbackQuery, state: FSMContext):
    hero_key = cb.data.rsplit(":", 1)[1]
    async with async_session() as session:
        hero_name = await session.scalar(
            text("SELECT name FROM mlbb_heroes WHERE key=:key AND active=TRUE"),
            {"key": hero_key}
        )
    if not hero_name:
        await safe_answer(cb, "Hero topilmadi yoki yashirilgan.", show_alert=True)
        return
    await state.clear()
    await state.update_data(catalog_mode="pick_skin", pending_hero_key=hero_key)
    await state.set_state(AdminCatalog.skin_name)
    await safe_edit(
        cb,
        f"🎨 <b>{escape(hero_name)}</b> uchun yangi skin nomini yuboring.\\n\\n"
        "Masalan: Aspirants Angela. Rasmni keyin qo'shishingiz mumkin.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcat:cancel")]
        ])
    )
    await safe_answer(cb)


@router.message(StateFilter(AdminCatalog.skin_name), F.text)
async def enter_skin_name(msg: Message, state: FSMContext):
    name = msg.text.strip()
    if not name or len(name) > 120:
        await msg.answer("Skin nomi 1–120 belgi bo'lishi kerak. Qayta yuboring.")
        return
    data = await state.get_data()
    hero_key = data.get("pending_hero_key")
    async with async_session() as session:
        existing = await session.scalar(text("""
            SELECT key FROM mlbb_skins
            WHERE hero_key=:hero AND lower(name)=lower(:name)
        """), {"hero": hero_key, "name": name})
    if existing:
        await msg.answer("Bu skin shu hero uchun katalogda allaqachon bor. Boshqa nom yuboring.")
        return

    await state.update_data(pending_skin_name=name)
    await msg.answer(
        f"🎨 <b>{escape(name)}</b> uchun rarity tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=f"adcat:rarity:{key}")]
            for key, label in RARITIES
        ] + [[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcat:cancel")]])
    )


@router.callback_query(F.data.startswith("adcat:rarity:"), StateFilter(AdminCatalog.skin_name))
async def save_skin_rarity(cb: CallbackQuery, state: FSMContext):
    rarity = cb.data.rsplit(":", 1)[1]
    if rarity not in {key for key, _ in RARITIES}:
        await safe_answer(cb, "Rarity noto'g'ri.", show_alert=True)
        return

    data = await state.get_data()
    hero_key = data.get("pending_hero_key")
    name = data.get("pending_skin_name")
    if not hero_key or not name:
        await state.clear()
        await safe_answer(cb, "Ma'lumot yo'qoldi. Qayta urinib ko'ring.", show_alert=True)
        return

    base_key = _slug(f"{hero_key}-{name}", 40)
    async with async_session() as session:
        key = base_key
        suffix = 2
        while await session.scalar(text("SELECT 1 FROM mlbb_skins WHERE key=:key"), {"key": key}):
            tail = f"-{suffix}"
            key = base_key[:40-len(tail)] + tail
            suffix += 1
        sort_order = int(await session.scalar(
            text("SELECT COALESCE(MAX(sort_order),0)+1 FROM mlbb_skins WHERE hero_key=:hero"),
            {"hero": hero_key}
        ) or 1)
        await session.execute(text("""
            INSERT INTO mlbb_skins (key, hero_key, name, rarity, image_url, image_data, active, sort_order)
            VALUES (:key, :hero, :name, :rarity, NULL, NULL, TRUE, :sort)
        """), {"key": key, "hero": hero_key, "name": name, "rarity": rarity, "sort": sort_order})
        hero_name = await session.scalar(text("SELECT name FROM mlbb_heroes WHERE key=:key"), {"key": hero_key})
        await session.commit()

    await state.clear()
    await safe_edit(
        cb,
        f"✅ <b>Skin saqlandi!</b>\n\n🦸 Hero: <b>{escape(hero_name or hero_key)}</b>\n"
        f"🎨 Skin: <b>{escape(name)}</b>\n🏷 Rarity: <b>{rarity}</b>\n\n"
        "Skin endi e'lon berishda tanlanadi va Mini App qidiruviga ham qo'shiladi. "
        "Rasmni keyin Mini App Admin panelidan yuklashingiz mumkin.",
        reply_markup=_menu_kb()
    )
    await safe_answer(cb)


@router.callback_query(F.data == "adcat:cancel")
async def cancel_catalog_action(cb: CallbackQuery, state: FSMContext):
    await _show_menu(cb, state, edit=True)
