"""Access control: premium -> free limit -> token verification 1/3, 2/3, 3/3."""
import secrets
from datetime import timedelta

import config
from database import settings as cfg
from database.db import stats, tokens, users
from database.users import get_user
from helpers.shortener import shorten
from helpers.ui import btn, kb
from helpers.utils import esc, human_time, now, period_key, today_ist


def enabled_steps():
    return [i for i in (1, 2, 3) if cfg.get(f"v{i}_on")]


def is_premium(u):
    p = u.get("premium_until")
    return bool(p and p > now())


async def access(uid):
    """-> ('ok'|'free'|'verify'|'premium'|'banned', step_needed)"""
    u = await get_user(uid)
    if u.get("banned"):
        return "banned", 0
    if is_premium(u):
        return "ok", 0
    steps = enabled_steps()
    verify_on = bool(cfg.get("verify_on") and steps)
    if not (verify_on or cfg.get("premium_on")):
        return "ok", 0

    lim = cfg.get("limit_count")
    if lim:
        used = u.get("used", 0) if u.get("used_key") == period_key(cfg.get("limit_period")) else 0
        if used < lim:
            return "free", 0

    if verify_on:
        vs = u.get("v_step", 0)
        # not finished the last step today -> back to 1/3 after 12 AM IST
        if 0 < vs < steps[-1] and u.get("v_day") != today_ist():
            vs = 0
            await users.update_one({"_id": uid}, {"$set": {"v_step": 0}})
        if u.get("v_until") and u["v_until"] > now():
            return "ok", 0
        return "verify", next((i for i in steps if i > vs), steps[0])
    return "premium", 0


async def consume_free(uid, n=1):
    key = period_key(cfg.get("limit_period"))
    u = await get_user(uid)
    if u.get("used_key") != key:
        await users.update_one({"_id": uid}, {"$set": {"used_key": key, "used": n}}, upsert=True)
    else:
        await users.update_one({"_id": uid}, {"$inc": {"used": n}})


async def send_verify(client, uid, step, payload=""):
    steps = enabled_steps()
    n, total = steps.index(step) + 1, len(steps)
    t = secrets.token_urlsafe(6)
    await tokens.insert_one({"_id": t, "uid": uid, "step": step, "payload": payload, "at": now(), "used": False})

    text = (f"🔐 <b>Verification {n}/{total}</b>\n\n"
            f"Complete this step to unlock files for <b>{human_time(cfg.get(f'v{step}_time'))}</b>.")
    rows = []
    if cfg.get(f"v{step}_type") == "monetag":
        if not (config.BASE_URL.startswith("https://") and cfg.get("monetag_zone")):
            return await client.send_message(uid, "⚠️ Verification is not set up yet. Please tell the owner.")
        rows.append([btn("▶️ Watch Ad & Verify", web=f"{config.BASE_URL}/ads?t={t}", color="green")])
    else:
        link = f"https://t.me/{config.BOT_USERNAME}?start=vt_{t}"
        short = await shorten(cfg.get(f"v{step}_api"), cfg.get(f"v{step}_key"), link)
        if not short:
            return await client.send_message(uid, "⚠️ Could not create the verify link. Try again in a minute.")
        rows.append([btn("✅ Verify Now", url=short, color="green")])
    if cfg.get(f"v{step}_tut"):
        rows.append([btn("❓ How to Verify", url=cfg.get(f"v{step}_tut"))])
    if cfg.get("premium_on"):
        rows.append([btn("💎 Buy Premium - No Verification", cb="u:premium", color="blue")])
    await client.send_message(uid, text, reply_markup=kb(rows))


async def claim(token, uid):
    """Atomically mark a token as used. Returns the token doc or None."""
    return await tokens.find_one_and_update(
        {"_id": token, "uid": uid, "used": False}, {"$set": {"used": True}})


async def finish(client, tdoc):
    """A verification step was completed (shortener return or Monetag reward)."""
    uid, step = tdoc["uid"], tdoc["step"]
    mins = cfg.get(f"v{step}_time")
    await users.update_one(
        {"_id": uid},
        {"$set": {"v_step": step, "v_until": now() + timedelta(minutes=mins), "v_day": today_ist()}},
        upsert=True)
    await stats.update_one({"_id": f"v{step}:{today_ist()}"}, {"$inc": {"n": 1}}, upsert=True)

    steps = enabled_steps()
    n = steps.index(step) + 1 if step in steps else step
    await client.send_message(
        uid, f"✅ <b>Verification {n}/{len(steps)} complete!</b>\nFiles are free for <b>{human_time(mins)}</b>.")
    log = cfg.get("log_channel")
    if log:
        try:
            await client.send_message(log, f"✅ <code>{uid}</code> finished verification {n}/{len(steps)} ({cfg.get(f'v{step}_type')})")
        except Exception:
            pass
    payload = tdoc.get("payload") or ""
    if payload.startswith("file_"):
        from helpers.delivery import deliver
        await deliver(client, uid, payload[5:])
    elif payload.startswith("batch_"):
        from helpers.delivery import deliver_batch
        await deliver_batch(client, uid, payload[6:])
