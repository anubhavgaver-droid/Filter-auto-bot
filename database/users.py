from datetime import timedelta

from helpers.utils import now

from .db import users


async def get_user(uid):
    return await users.find_one({"_id": uid}) or {}


async def add_user(user):
    r = await users.update_one(
        {"_id": user.id},
        {"$set": {"name": user.first_name or ""}, "$setOnInsert": {"joined": now()}},
        upsert=True,
    )
    return r.upserted_id is not None


async def give_premium(uid, days):
    u = await get_user(uid)
    base = max(now(), u.get("premium_until") or now())
    until = base + timedelta(days=days)
    await users.update_one({"_id": uid}, {"$set": {"premium_until": until}}, upsert=True)
    return until


async def remove_premium(uid):
    r = await users.update_one({"_id": uid}, {"$unset": {"premium_until": ""}})
    return r.matched_count > 0
