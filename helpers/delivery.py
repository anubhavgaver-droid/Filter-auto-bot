import asyncio
import logging
from datetime import timedelta

import config
from database import settings as cfg
from database.db import deletes, files
from helpers.fsub import not_joined, send_fsub
from helpers.ui import btn, custom_markup, kb
from helpers.utils import esc, human_size, human_time, now
from helpers.verify import access, consume_free, send_verify

log = logging.getLogger("delivery")


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


async def deliver(client, uid, key):
    f = await files.find_one({"_id": key})
    if not f:
        return await client.send_message(uid, "❌ File not found or removed.")
    payload = f"file_{key}"

    missing = await not_joined(client, uid)
    if missing:
        return await send_fsub(client, uid, missing, payload)

    status, step = await access(uid)
    if status == "banned":
        return
    if status == "verify":
        return await send_verify(client, uid, step, payload)
    if status == "premium":
        return await client.send_message(uid, cfg.get("premium_msg"))
    if status == "free":
        await consume_free(uid)
    await send_file(client, uid, f)


async def send_file(client, uid, f):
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
        mins = cfg.get("autodel_min")
        note = await client.send_message(
            uid, f"⏳ This file will be deleted in <b>{human_time(mins)}</b>. Save or forward it now.")
        await schedule_delete(uid, [msg.id, note.id], f["_id"])


async def schedule_delete(chat_id, ids, key=None):
    await deletes.insert_one({"chat_id": chat_id, "ids": ids, "key": key,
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
                                         url=f"https://t.me/{config.BOT_USERNAME}?start=file_{d['key']}", color="green")])
                    try:
                        await client.send_message(d["chat_id"], cfg.get("autodel_msg"),
                                                  reply_markup=kb(rows) if rows else None)
                    except Exception:
                        pass
        except Exception as e:
            log.warning("delete loop: %s", e)
        await asyncio.sleep(20)
