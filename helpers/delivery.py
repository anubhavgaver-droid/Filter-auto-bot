import asyncio
import logging
import secrets
from datetime import timedelta

from pyrogram.errors import FloodWait

import config
from database import settings as cfg
from database.db import batches, deletes, files
from database.users import get_user
from helpers.fsub import not_joined, send_fsub
from helpers.ui import btn, custom_markup, kb
from helpers.utils import esc, human_size, human_time, now, period_key
from helpers.verify import access, consume_free, send_verify

log = logging.getLogger("delivery")


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


async def _gate(client, uid, payload):
    """Force-sub + access check shared by single files and batches.
    Returns the access status when files may be sent, else None (a prompt was already sent)."""
    missing = await not_joined(client, uid)
    if missing:
        await send_fsub(client, uid, missing, payload)
        return None
    status, step = await access(uid)
    if status == "banned":
        return None
    if status == "verify":
        await send_verify(client, uid, step, payload)
        return None
    if status == "premium":
        await client.send_message(uid, cfg.get("premium_msg"))
        return None
    return status


async def deliver(client, uid, key):
    f = await files.find_one({"_id": key})
    if not f:
        return await client.send_message(uid, "❌ File not found or removed.")
    status = await _gate(client, uid, f"file_{key}")
    if status is None:
        return
    if status == "free":
        await consume_free(uid)
    await send_file(client, uid, f)


async def make_batch(ids):
    bid = secrets.token_hex(4)
    await batches.insert_one({"_id": bid, "ids": ids, "at": now()})
    return bid


async def deliver_batch(client, uid, bid):
    """'Get All Files': one access check, then every file of the list."""
    b = await batches.find_one({"_id": bid})
    if not b:
        return await client.send_message(uid, "❌ This list expired. Please search again.")
    payload = f"batch_{bid}"
    status = await _gate(client, uid, payload)
    if status is None:
        return

    docs = {d["_id"]: d async for d in files.find({"_id": {"$in": b["ids"]}})}
    items = [docs[i] for i in b["ids"] if i in docs]
    leftover = False
    if status == "free":  # free limit: send only what is left of the quota
        u = await get_user(uid)
        used = u.get("used", 0) if u.get("used_key") == period_key(cfg.get("limit_period")) else 0
        remaining = max(0, cfg.get("limit_count") - used)
        leftover = len(items) > remaining
        items = items[:remaining]
        await consume_free(uid, len(items))

    await client.send_message(uid, f"📥 Sending <b>{len(items)}</b> file(s)...")
    for f in items:
        try:
            await send_file(client, uid, f, note=False, notify=False)
        except FloodWait as e:
            await asyncio.sleep(e.value)
            try:
                await send_file(client, uid, f, note=False, notify=False)
            except Exception:
                pass
        except Exception as e:
            log.warning("batch send failed: %s", e)
        await asyncio.sleep(0.6)

    if cfg.get("autodel_on") and items:
        note = await client.send_message(
            uid, f"⏳ These files will be deleted in <b>{human_time(cfg.get('autodel_min'))}</b>. Save or forward them now.")
        await schedule_delete(uid, [note.id], payload)
    if leftover:
        await client.send_message(uid, "🔒 Free limit reached. Verify or get premium to receive the rest.")
        status, step = await access(uid)
        if status == "verify":
            await send_verify(client, uid, step, payload)
        elif status == "premium":
            await client.send_message(uid, cfg.get("premium_msg"))


async def send_file(client, uid, f, note=True, notify=True):
    vals = _Safe(file_name=esc(f["n"]), file_size=human_size(f["sz"]), caption=esc(f.get("cap", "")),
                 quality=f["m"].get("q", ""), episode=f["m"].get("e", ""), language=", ".join(f["m"].get("l", [])))
    try:
        caption = cfg.get("caption").format_map(vals)
    except Exception:
        caption = esc(f["n"])
    msg = await client.send_cached_media(
        uid, f["fid"], caption=caption[:1024], protect_content=bool(cfg.get("protect")),
        reply_markup=custom_markup())
    if cfg.get("autodel_on"):
        ids = [msg.id]
        if note:
            n = await client.send_message(
                uid, f"⏳ This file will be deleted in <b>{human_time(cfg.get('autodel_min'))}</b>. Save or forward it now.")
            ids.append(n.id)
        await schedule_delete(uid, ids, f"file_{f['_id']}" if notify else None)


async def schedule_delete(chat_id, ids, payload=None):
    await deletes.insert_one({"chat_id": chat_id, "ids": ids, "key": payload,
                              "at": now() + timedelta(minutes=cfg.get("autodel_min"))})


async def delete_loop(client):
    """Survives restarts: pending deletions live in MongoDB."""
    while True:
        try:
            async for d in deletes.find({"at": {"$lte": now()}}).limit(50):
                await deletes.delete_one({"_id": d["_id"]})
                try:
                    await client.delete_messages(d["chat_id"], d["ids"])
                except Exception:
                    pass
                if d.get("key") and d["chat_id"] > 0:
                    rows = []
                    if cfg.get("again_btn"):
                        rows.append([btn("🔄 Get File Again",
                                         url=f"https://t.me/{config.BOT_USERNAME}?start={d['key']}", color="green")])
                    try:
                        await client.send_message(d["chat_id"], cfg.get("autodel_msg"),
                                                  reply_markup=kb(rows) if rows else None)
                    except Exception:
                        pass
        except Exception as e:
            log.warning("delete loop: %s", e)
        await asyncio.sleep(20)
