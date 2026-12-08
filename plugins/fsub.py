from pyrogram import Client

from database.db import jreq
from helpers.utils import now


@Client.on_chat_join_request()
async def on_join_request(c, r):
    """Remember join requests so 'request mode' force-sub can let the user in."""
    await jreq.update_one(
        {"chat_id": r.chat.id, "user_id": r.from_user.id}, {"$set": {"at": now()}}, upsert=True)
