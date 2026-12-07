import base64
import json
import re
from urllib.parse import urlparse

from aiohttp import web
from sqlalchemy import Float, cast, func, or_, select, text

from app.config import config
from app.database.db import async_session
from app.database.models import Listing, ListingMedia, User, ChannelPost
from app.miniapp_api import _check_admin, _init_user, _json


RARITIES = {"basic", "elite", "special", "epic", "collector", "legend", "starlight", "zodiac", "collaboration", "limited"}


def _key(value: str, maximum: int = 32) -> str:
    value = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower()).strip("-_")
    if not value or len(value) > maximum:
        raise web.HTTPBadRequest(text=f"Key 1-{maximum} ta belgidan iborat bo'lishi kerak")
    return value


def _channel_post_url(channel_id, message_id):
    if not message_id:
        return ""
    username = (config.channel_username or "").strip().lstrip("@")
    if username:
        return f"https://t.me/{username}/{int(message_id)}"
    raw_id = str(channel_id or "")
    if raw_id.startswith("-100"):
        return f"https://t.me/c/{raw_id[4:]}/{int(message_id)}"
    return ""


def _image_fields(body):
    image_url = str(body.get("imageUrl") or "").strip()
    image_data = str(body.get("imageData") or "").strip()
    if image_url:
        parsed = urlparse(image_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise web.HTTPBadRequest(text="Rasm URL noto'g'ri")
    if image_data:
        if not image_data.startswith(("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")):
            raise web.HTTPBadRequest(text="Faqat PNG, JPEG yoki WebP rasm qabul qilinadi")
        if len(image_data) > 650_000:
            raise web.HTTPRequestEntityTooLarge(max_size=650_000, actual_size=len(image_data))
    return image_url or None, image_data or None


async def catalog(request):
    async with async_session() as session:
        heroes = (await session.execute(text("""
            SELECT key, name, role, image_url, image_data
            FROM mlbb_heroes WHERE active=TRUE
            ORDER BY sort_order, name
        """))).mappings().all()
        skins = (await session.execute(text("""
            SELECT s.key, s.hero_key, s.name, s.rarity, s.image_url, s.image_data
            FROM mlbb_skins s
            JOIN mlbb_heroes h ON h.key=s.hero_key
            WHERE s.active=TRUE AND h.active=TRUE
            ORDER BY CASE s.rarity
                WHEN 'legend' THEN 0
                WHEN 'collector' THEN 1
                WHEN 'epic' THEN 2
                WHEN 'zodiac' THEN 3
                WHEN 'collaboration' THEN 4
                WHEN 'special' THEN 5
                WHEN 'starlight' THEN 6
                WHEN 'elite' THEN 7
                WHEN 'basic' THEN 8
                ELSE 9
            END, s.sort_order, s.name
        """))).mappings().all()
    return _json(request, {
        "heroes": [
            {"key": x["key"], "name": x["name"], "role": x["role"] or "",
             "image": (f"/miniapp/catalog/image/hero/{x['key']}" if x["image_data"] else (x["image_url"] or ""))}
            for x in heroes
        ],
        "skins": [
            {"key": x["key"], "heroKey": x["hero_key"], "name": x["name"],
             "rarity": x["rarity"], "image": (f"/miniapp/catalog/image/skin/{x['key']}" if x["image_data"] else (x["image_url"] or ""))}
            for x in skins
        ]
    })


async def admin_catalog(request):
    tg = _init_user(request.headers.get("Authorization", "")[4:] if request.headers.get("Authorization", "").startswith("tma ") else request.headers.get("X-Telegram-Init-Data", ""))
    await _check_admin(tg)
    async with async_session() as session:
        heroes = (await session.execute(text("""
            SELECT key, name, role, image_url, image_data, active, sort_order
            FROM mlbb_heroes ORDER BY sort_order, name
        """))).mappings().all()
        skins = (await session.execute(text("""
            SELECT key, hero_key, name, rarity, image_url, image_data, active, sort_order
            FROM mlbb_skins ORDER BY sort_order, name
        """))).mappings().all()
    return _json(request, {
        "heroes": [
            {"key": x["key"], "name": x["name"], "role": x["role"] or "",
             "image": (f"/miniapp/catalog/image/hero/{x['key']}" if x["image_data"] else (x["image_url"] or "")), "active": bool(x["active"]),
             "sortOrder": x["sort_order"]}
            for x in heroes
        ],
        "skins": [
            {"key": x["key"], "heroKey": x["hero_key"], "name": x["name"],
             "rarity": x["rarity"], "image": (f"/miniapp/catalog/image/skin/{x['key']}" if x["image_data"] else (x["image_url"] or "")),
             "active": bool(x["active"]), "sortOrder": x["sort_order"]}
            for x in skins
        ]
    })


async def save_hero(request):
    auth = request.headers.get("Authorization", "")
    tg = _init_user(auth[4:] if auth.startswith("tma ") else request.headers.get("X-Telegram-Init-Data", ""))
    await _check_admin(tg)
    body = await request.json()
    key = _key(body.get("key") or body.get("name"), 32)
    name = str(body.get("name") or "").strip()[:96]
    if not name:
        raise web.HTTPBadRequest(text="Hero nomi majburiy")
    role = str(body.get("role") or "").strip()[:48]
    image_url, image_data = _image_fields(body)
    async with async_session() as session:
        await session.execute(text("""
            INSERT INTO mlbb_heroes (key,name,role,image_url,image_data,active,sort_order)
            VALUES (:key,:name,:role,:url,:data,:active,:sort)
            ON CONFLICT (key) DO UPDATE SET
              name=EXCLUDED.name, role=EXCLUDED.role, image_url=COALESCE(EXCLUDED.image_url, mlbb_heroes.image_url),
              image_data=COALESCE(EXCLUDED.image_data, mlbb_heroes.image_data),
              active=EXCLUDED.active, sort_order=EXCLUDED.sort_order
        """), {
            "key": key, "name": name, "role": role, "url": image_url,
            "data": image_data, "active": bool(body.get("active", True)),
            "sort": max(0, min(9999, int(body.get("sortOrder", 0) or 0)))
        })
        await session.commit()
    return _json(request, {"ok": True, "key": key})


async def save_skin(request):
    auth = request.headers.get("Authorization", "")
    tg = _init_user(auth[4:] if auth.startswith("tma ") else request.headers.get("X-Telegram-Init-Data", ""))
    await _check_admin(tg)
    body = await request.json()
    key = _key(body.get("key") or body.get("name"), 40)
    hero_key = _key(body.get("heroKey"), 32)
    name = str(body.get("name") or "").strip()[:120]
    rarity = str(body.get("rarity") or "basic").strip().lower()
    if not name:
        raise web.HTTPBadRequest(text="Skin nomi majburiy")
    if rarity not in RARITIES:
        raise web.HTTPBadRequest(text="Skin rarity qiymati noto'g'ri")
    image_url, image_data = _image_fields(body)
    async with async_session() as session:
        exists = await session.scalar(text("SELECT key FROM mlbb_heroes WHERE key=:key AND active=TRUE"), {"key": hero_key})
        if not exists:
            raise web.HTTPBadRequest(text="Avval faol hero yarating")
        await session.execute(text("""
            INSERT INTO mlbb_skins (key,hero_key,name,rarity,image_url,image_data,active,sort_order)
            VALUES (:key,:hero,:name,:rarity,:url,:data,:active,:sort)
            ON CONFLICT (key) DO UPDATE SET
              hero_key=EXCLUDED.hero_key, name=EXCLUDED.name, rarity=EXCLUDED.rarity,
              image_url=COALESCE(EXCLUDED.image_url, mlbb_skins.image_url),
              image_data=COALESCE(EXCLUDED.image_data, mlbb_skins.image_data),
              active=EXCLUDED.active, sort_order=EXCLUDED.sort_order
        """), {
            "key": key, "hero": hero_key, "name": name, "rarity": rarity,
            "url": image_url, "data": image_data,
            "active": bool(body.get("active", True)),
            "sort": max(0, min(9999, int(body.get("sortOrder", 0) or 0)))
        })
        await session.commit()
    return _json(request, {"ok": True, "key": key})


async def delete_hero(request):
    auth = request.headers.get("Authorization", "")
    tg = _init_user(auth[4:] if auth.startswith("tma ") else request.headers.get("X-Telegram-Init-Data", ""))
    await _check_admin(tg)
    key = _key(request.match_info["key"], 32)
    async with async_session() as session:
        await session.execute(text("UPDATE mlbb_heroes SET active=FALSE WHERE key=:key"), {"key": key})
        await session.execute(text("UPDATE mlbb_skins SET active=FALSE WHERE hero_key=:key"), {"key": key})
        await session.commit()
    return _json(request, {"ok": True})


async def delete_skin(request):
    auth = request.headers.get("Authorization", "")
    tg = _init_user(auth[4:] if auth.startswith("tma ") else request.headers.get("X-Telegram-Init-Data", ""))
    await _check_admin(tg)
    key = _key(request.match_info["key"], 40)
    async with async_session() as session:
        await session.execute(text("UPDATE mlbb_skins SET active=FALSE WHERE key=:key"), {"key": key})
        await session.commit()
    return _json(request, {"ok": True})


async def filtered_listings(request):
    q = request.query.get("q", "").strip().lower()[:120]
    rank = request.query.get("rank", "").strip().lower()[:48]
    peak_rank = request.query.get("peakRank", "").strip().lower()[:48]
    raw_listing_id = request.query.get("id", "").strip()
    try:
        listing_id = int(raw_listing_id) if raw_listing_id else 0
    except ValueError:
        raise web.HTTPBadRequest(text="E'lon ID noto'g'ri")
    if listing_id < 0:
        raise web.HTTPBadRequest(text="E'lon ID noto'g'ri")
    raw_skin_keys = [x for x in request.query.get("skinKeys", "").split(",") if x]
    if len(raw_skin_keys) > 30:
        raise web.HTTPBadRequest(text="Ko'pi bilan 30 ta skin bo'yicha qidirish mumkin")
    skin_keys = {_key(x, 40) for x in raw_skin_keys}
    try:
        min_price = int(request.query.get("minPrice", "0") or 0)
        max_price = int(request.query.get("maxPrice", "0") or 0)
        min_win_rate = float(request.query.get("minWinRate", "0") or 0)
        min_skins = int(request.query.get("minSkins", "0") or 0)
        min_heroes = int(request.query.get("minHeroes", "0") or 0)
        min_collection = int(request.query.get("minCollectionValue", "0") or 0)
        max_collection = int(request.query.get("maxCollectionValue", "0") or 0)
    except ValueError:
        raise web.HTTPBadRequest(text="Filtr qiymati noto'g'ri")
    if min_price < 0 or max_price < 0 or min_skins < 0 or min_heroes < 0 or min_collection < 0 or max_collection < 0 or not 0 <= min_win_rate <= 100:
        raise web.HTTPBadRequest(text="Filtr chegaradan tashqarida")
    if max_price and min_price > max_price:
        raise web.HTTPBadRequest(text="Minimal narx maksimal narxdan katta")
    if max_collection and min_collection > max_collection:
        raise web.HTTPBadRequest(text="Minimal kolleksiya maksimal qiymatdan katta")
    from datetime import datetime
    now = datetime.utcnow()

    async with async_session() as session:
        # A listing is public in Mini App only after its channel post was
        # successfully created and recorded. Drafts/failed posts stay invisible.
        statement = (
            select(Listing, User, ChannelPost)
            .join(User, User.id == Listing.user_id)
            .join(ChannelPost, ChannelPost.listing_id == Listing.id)
            .where(Listing.status == "ACTIVE", Listing.marketplace_enabled.is_(True))
        )
        if listing_id:
            statement = statement.where(Listing.id == listing_id)
        if q:
            pattern = f"%{q}%"
            statement = statement.where(or_(
                Listing.current_rank.ilike(pattern),
                Listing.peak_rank.ilike(pattern),
                Listing.main_hero.ilike(pattern),
                Listing.description.ilike(pattern),
                User.username.ilike(pattern),
                User.first_name.ilike(pattern),
            ))
        if rank:
            statement = statement.where(Listing.current_rank.ilike(f"%{rank}%"))
        if peak_rank:
            statement = statement.where(Listing.peak_rank.ilike(f"%{peak_rank}%"))
        if skin_keys:
            for skin_key in skin_keys:
                statement = statement.where(Listing.important_skins.contains(json.dumps(skin_key), autoescape=True))
        if min_price:
            statement = statement.where(Listing.price >= min_price)
        if max_price:
            statement = statement.where(Listing.price <= max_price)
        if min_win_rate:
            statement = statement.where(func.coalesce(cast(Listing.win_rate, Float), 0.0) >= min_win_rate)
        if min_skins:
            statement = statement.where(Listing.skin_count >= min_skins)
        if min_heroes:
            statement = statement.where(Listing.hero_count >= min_heroes)
        if min_collection:
            statement = statement.where(func.coalesce(Listing.collection_value, 0) >= min_collection)
        if max_collection:
            statement = statement.where(func.coalesce(Listing.collection_value, 0) <= max_collection)

        rows = (await session.execute(
            statement.order_by(Listing.is_top.desc(), Listing.created_at.desc()).limit(300)
        )).all()
        items = []
        for listing, seller, channel_post in rows:
            channel_url = _channel_post_url(
                channel_post.channel_id, channel_post.message_id
            )
            try:
                owned_skins = json.loads(listing.important_skins or "[]")
                if not isinstance(owned_skins, list):
                    owned_skins = []
            except (TypeError, ValueError):
                owned_skins = []
            try:
                win_rate = float(listing.win_rate or 0)
            except (TypeError, ValueError):
                win_rate = 0.0
            collection_value = int(listing.collection_value or 0)
            items.append({
                "id": listing.id,
                "title": f"{listing.current_rank} · {listing.hero_count} hero · {listing.skin_count} skin",
                "price": int(listing.price or 0),
                "seller": seller.username or seller.first_name or "Seller",
                "sellerUsername": seller.username or "",
                "ownerId": seller.telegram_id,
                "rank": listing.current_rank,
                "peakRank": listing.peak_rank,
                "heroCount": int(listing.hero_count or 0),
                "skinCount": int(listing.skin_count or 0),
                "winRate": win_rate,
                "collectionValue": collection_value,
                "mainHero": listing.main_hero or "",
                "importantSkins": [str(x) for x in owned_skins],
                "description": listing.description or "",
                "links": [x for x in (listing.account_links or "").split(",") if x],
                "isTop": bool(listing.is_top),
                "promo": listing.promo_level if listing.promo_until and listing.promo_until > now else "NONE",
                "createdAt": listing.created_at.isoformat() if listing.created_at else None,
                "channelUrl": channel_url
            })
        return _json(request, {"items": items})



async def catalog_image(request):
    kind = request.match_info["kind"]
    key = _key(request.match_info["key"], 40)
    if kind == "hero":
        query = text("SELECT image_data FROM mlbb_heroes WHERE key=:key AND active=TRUE")
    elif kind == "skin":
        query = text("SELECT image_data FROM mlbb_skins WHERE key=:key AND active=TRUE")
    else:
        raise web.HTTPNotFound()
    async with async_session() as session:
        data_uri = await session.scalar(query, {"key": key})
    if not data_uri or "," not in data_uri:
        raise web.HTTPNotFound()
    header, encoded = data_uri.split(",", 1)
    mime = header[5:].split(";", 1)[0]
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise web.HTTPNotFound()
    try:
        binary = base64.b64decode(encoded, validate=True)
    except Exception:
        raise web.HTTPNotFound()
    return web.Response(
        body=binary,
        content_type=mime,
        headers={"Cache-Control": "public, max-age=86400"}
    )

def register_catalog_routes(app):
    app.router.add_get("/miniapp/catalog", catalog)
    app.router.add_get("/miniapp/catalog/image/{kind}/{key}", catalog_image)
    app.router.add_get("/miniapp/admin/catalog", admin_catalog)
    app.router.add_post("/miniapp/admin/catalog/hero", save_hero)
    app.router.add_post("/miniapp/admin/catalog/skin", save_skin)
    app.router.add_delete("/miniapp/admin/catalog/hero/{key}", delete_hero)
    app.router.add_delete("/miniapp/admin/catalog/skin/{key}", delete_skin)
    app.router.add_get("/miniapp/v2/listings", filtered_listings)
