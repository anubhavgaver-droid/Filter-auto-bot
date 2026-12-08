import asyncio

from pyrogram import Client, filters
from pyrogram.errors import FloodWait

import config
from database.db import files, users
from helpers.utils import now

OWNER = filters.user(config.OWNER_IDS)


@Client.on_message(filters.command("stats") & filters.private & OWNER)
async def stats_cmd(c, m):
    await m.reply(
        f"📊 Users: <b>{await users.count_documents({})}</b>\n"
        f"📁 Files: <b>{await files.count_documents({})}</b>\n"
        f"💎 Active premium: <b>{await users.count_documents({'premium_until': {'$gt': now()}})}</b>\n"
        f"🚫 Banned: <b>{await users.count_documents({'banned': True})}</b>")


@Client.on_message(filters.command(["ban", "unban"]) & filters.private & OWNER)
async def ban_cmd(c, m):
    if len(m.command) < 2 or not m.command[1].isdigit():
        return await m.reply("Usage: <code>/ban USER_ID</code> or <code>/unban USER_ID</code>")
    ban = m.command[0].lower() == "ban"
    await users.update_one({"_id": int(m.command[1])}, {"$set": {"banned": ban}}, upsert=True)
    await m.reply("🚫 Banned." if ban else "✅ Unbanned.")


@Client.on_message(filters.command("broadcast") & filters.private & OWNER)
async def broadcast(c, m):
    """Reply to any message with /broadcast."""
    if not m.reply_to_message:
        return await m.reply("Reply to a message with /broadcast")
    st = await m.reply("📣 Sending...")
    ok = fail = 0
    async for u in users.find({"banned": {"$ne": True}}, {"_id": 1}):
        try:
            await m.reply_to_message.copy(u["_id"])
            ok += 1
        except FloodWait as e:
            await asyncio.sleep(e.value)
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await st.edit_text(f"✅ Sent: <b>{ok}</b>  ❌ Failed: <b>{fail}</b>")
