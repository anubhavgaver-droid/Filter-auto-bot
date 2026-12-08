import asyncio

from pyrogram import Client, filters
from pyrogram.errors import FloodWait

import config
from database import settings as cfg
from database.files import save_media

MEDIA = filters.document | filters.video | filters.audio


@Client.on_message(filters.channel & MEDIA)
async def auto_index(c, m):
    if m.chat.id in cfg.get("index_channels"):
        await save_media(m)


@Client.on_edited_message(filters.channel & MEDIA)
async def auto_reindex(c, m):
    if m.chat.id in cfg.get("index_channels"):
        await save_media(m)  # caption edits update the searchable text


@Client.on_message(filters.command("index") & filters.private & filters.user(config.OWNER_IDS))
async def index_old(c, m):
    """/index <channel_id> <last_message_id>  - index old posts (bot must be admin)."""
    if len(m.command) < 3 or not m.command[2].isdigit():
        return await m.reply("Usage: <code>/index -100123456789 LAST_MESSAGE_ID</code>")
    cid, last = int(m.command[1]), int(m.command[2])
    st = await m.reply("⏳ Indexing...")
    new = skipped = 0
    for start in range(1, last + 1, 200):
        ids = list(range(start, min(start + 200, last + 1)))
        try:
            msgs = await c.get_messages(cid, ids)
        except FloodWait as e:
            await asyncio.sleep(e.value)
            msgs = await c.get_messages(cid, ids)
        except Exception as e:
            return await st.edit_text(f"❌ {e}")
        for x in msgs:
            if x.empty:
                continue
            if await save_media(x):
                new += 1
            else:
                skipped += 1
        if (start // 200) % 5 == 0:
            await st.edit_text(f"⏳ Indexing... new <b>{new}</b>, skipped <b>{skipped}</b>")
    await st.edit_text(f"✅ Done. New files: <b>{new}</b>, skipped/duplicates: <b>{skipped}</b>")
