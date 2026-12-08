from pyrogram import Client, filters

import config
from database import settings as cfg
from database.db import tokens
from database.users import add_user, get_user, give_premium
from helpers.delivery import deliver, deliver_batch
from helpers.ui import btn, kb
from helpers.utils import esc, human_time, now
from helpers.verify import claim, finish, is_premium


def home_markup():
    rows = []
    if cfg.get("premium_on"):
        rows.append([btn("💎 Premium", cb="u:premium", color="blue")])
    if cfg.get("refer_on"):
        rows.append([btn("👥 Refer & Earn", cb="u:refer", color="green")])
    rows.append([btn("📊 My Plan", cb="u:plan")])
    return kb(rows)


def home_text(name):
    return (f"👋 <b>Hi {esc(name)}!</b>\n\nSend a movie or series name here or in the group "
            "and I will find the files for you.")


@Client.on_message(filters.command("start") & filters.private)
async def start_cmd(c, m):
    u = m.from_user
    new = await add_user(u)
    if (await get_user(u.id)).get("banned"):
        return
    param = m.command[1] if len(m.command) > 1 else ""

    if param.startswith("ref_") and new and cfg.get("refer_on") and param[4:].isdigit():
        ref = int(param[4:])
        if ref != u.id and (await get_user(ref)):
            days = cfg.get("refer_days")
            await give_premium(u.id, days)
            await give_premium(ref, days)
            await m.reply(f"🎁 Welcome bonus: <b>{days} day(s) premium</b> activated, no verification needed.")
            try:
                await c.send_message(ref, f"🎉 Someone joined with your link. You got <b>{days} day(s) premium</b>!")
            except Exception:
                pass

    if param.startswith("file_"):
        return await deliver(c, u.id, param[5:])

    if param.startswith("batch_"):
        return await deliver_batch(c, u.id, param[6:])

    if param.startswith("vt_"):
        t = param[3:]
        doc = await tokens.find_one({"_id": t})
        if not doc or doc["uid"] != u.id:
            return await m.reply("❌ This verification link is invalid or belongs to another account.")
        if doc["used"]:
            return await m.reply("⚠️ This link was already used. Open the file link again.")
        if (now() - doc["at"]).total_seconds() < cfg.get("verify_min_gap"):
            return await m.reply("🚫 Too fast! Complete the verification page properly, then try again.")
        claimed = await claim(t, u.id)
        if claimed:
            await finish(c, claimed)
        return

    await m.reply(home_text(u.first_name), reply_markup=home_markup())


@Client.on_callback_query(filters.regex(r"^u:"))
async def user_cb(c, q):
    act = q.data[2:]
    uid = q.from_user.id
    back = [[btn("« Back", cb="u:home")]]
    if act == "home":
        return await q.message.edit_text(home_text(q.from_user.first_name), reply_markup=home_markup())
    if act == "premium":
        await q.message.reply(cfg.get("premium_msg"))
        return await q.answer()
    if act == "refer":
        if not cfg.get("refer_on"):
            return await q.answer("Refer & Earn is off.", show_alert=True)
        link = f"https://t.me/{config.BOT_USERNAME}?start=ref_{uid}"
        return await q.message.edit_text(
            f"👥 <b>Refer & Earn</b>\n\nShare your link. When someone joins, you both get "
            f"<b>{cfg.get('refer_days')} day(s) premium</b>.\n\n<code>{link}</code>", reply_markup=kb(back))
    if act == "plan":
        u = await get_user(uid)
        lines = []
        if is_premium(u):
            lines.append(f"💎 Premium until <b>{u['premium_until']:%d %b %Y %H:%M} UTC</b>")
        elif u.get("v_until") and u["v_until"] > now():
            left = int((u["v_until"] - now()).total_seconds() // 60) + 1
            lines.append(f"✅ Verified, free access for <b>{human_time(left)}</b> more")
        else:
            lines.append("🆓 Free plan")
        return await q.message.edit_text("📊 <b>My Plan</b>\n\n" + "\n".join(lines), reply_markup=kb(back))


@Client.on_callback_query(filters.regex(r"^noop$"))
async def noop(c, q):
    await q.answer()
