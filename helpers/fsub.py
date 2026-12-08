import config
from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import UserNotParticipant

from database import settings as cfg
from database.db import jreq
from helpers.ui import btn, kb


async def make_link(client, cid, mode):
    """-> (title, invite link) for normal or join-request mode."""
    chat = await client.get_chat(cid)
    if mode == "request":
        link = await client.create_chat_invite_link(cid, creates_join_request=True)
        return chat.title, link.invite_link
    if chat.username:
        return chat.title, f"https://t.me/{chat.username}"
    return chat.title, chat.invite_link or await client.export_chat_invite_link(cid)


async def not_joined(client, uid):
    if not cfg.get("fsub_on"):
        return []
    missing = []
    for ch in cfg.get("fsub"):
        try:
            m = await client.get_chat_member(ch["id"], uid)
            if m.status in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED):
                raise UserNotParticipant()
        except UserNotParticipant:
            if ch["mode"] == "request" and await jreq.find_one({"chat_id": ch["id"], "user_id": uid}):
                continue
            missing.append(ch)
        except Exception:
            continue  # bot not admin / chat gone: never block users because of a setup problem
    return missing


async def send_fsub(client, uid, chans, payload=""):
    rows = [[btn(f"{'🔒' if ch['mode'] == 'request' else '📢'} Join {ch['title'][:28]}", url=ch["link"], color="blue")]
            for ch in chans]
    again = f"https://t.me/{config.BOT_USERNAME}" + (f"?start={payload}" if payload else "")
    rows.append([btn("🔄 Try Again", url=again, color="green")])
    await client.send_message(uid, cfg.get("fsub_msg"), reply_markup=kb(rows))
