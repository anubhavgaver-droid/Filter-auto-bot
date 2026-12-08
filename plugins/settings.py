"""/settings - every option of the bot is changed from these buttons."""
from pyrogram import Client, filters
from pyrogram.errors import MessageNotModified

import config
from database import settings as cfg
from database.db import files, state, stats, users
from database.users import give_premium, remove_premium
from helpers.fsub import make_link
from helpers.ui import btn, kb
from helpers.utils import esc, human_time, now, parse_buttons, parse_duration, today_ist

OWNER = filters.user(config.OWNER_IDS)


def onoff(v):
    return "✅ ON" if v else "❌ OFF"


def back(to="main"):
    return [btn("« Back", cb=f"m:{to}")]


def tg(label, key, menu):
    return [btn(f"{label}: {onoff(cfg.get(key))}", cb=f"t:{key}:{menu}", color="green" if cfg.get(key) else "red")]


def ed(label, key, menu):
    return [btn(label, cb=f"e:{key}:{menu}")]


def mask(s):
    return "—" if not s else (s[:4] + "…")


# ---- simple value editors: key -> (kind, prompt) --------------------------------------------
EDITS = {
    "verify_min_gap": ("int", "Send the minimum seconds a user must take to finish a shortener link (e.g. 15)."),
    "monetag_zone": ("str", "Send your Monetag <b>Zone ID</b> (Telegram Mini App, rewarded interstitial)."),
    "monetag_min_sec": ("int", "Send the minimum seconds between ad start and reward (e.g. 8)."),
    "log_channel": ("cid", "Send the log channel ID (bot must be admin). Send 0 to turn it off."),
    "premium_msg": ("text", "Send the new Premium Plan message (formatting allowed)."),
    "limit_count": ("int", "Send how many free files per period. 0 disables the limit."),
    "refer_days": ("int", "Send how many premium days each referral gives."),
    "fsub_msg": ("text", "Send the new Force Subscribe message."),
    "caption": ("text", "Send the caption template.\nPlaceholders: {file_name} {file_size} {caption} {quality} {episode} {language}"),
    "autodel_min": ("dur", "Send the delete time like <code>30m</code>, <code>2h</code> or <code>1d</code>."),
    "autodel_msg": ("text", "Send the message shown after a file is deleted."),
    "results_per_page": ("int", "Send results per page (3-15)."),
    "fuzzy_cutoff": ("int", "Send typo tolerance 0-100 (lower = more forgiving, default 70)."),
    "getall_max": ("int", "Send the maximum files one 'Get All' can send (1-100)."),
}
for _n in (1, 2, 3):
    EDITS[f"v{_n}_api"] = ("str", "Send the shortener domain, e.g. <code>gplinks.in</code>. Send - to clear.")
    EDITS[f"v{_n}_key"] = ("str", "Send the shortener API key. Send - to clear.")
    EDITS[f"v{_n}_time"] = ("dur", f"Send how long files stay free after step {_n} (30m, 2h, 1d).")
    EDITS[f"v{_n}_tut"] = ("url", "Send the tutorial video link. Send - to clear.")

# ---- multi-step flows --------------------------------------------------------------------------
SPECIAL = {
    "padd": ("premium", "Send <code>user_id days</code>, e.g. <code>12345678 30</code>"),
    "prem": ("premium", "Send the user ID to remove from premium."),
    "fadd": ("fsub", "Send the channel ID (e.g. <code>-100123456789</code>). The bot must be admin there."),
    "iadd": ("index", "Send the channel ID to auto-index. The bot must be admin there."),
    "btns": ("buttons", "Send buttons, one row per line:\n<code>Text | URL | color</code> (color optional: red, green, blue)\n"
                        "Two in a row: <code>A | url && B | url</code>\nSend <code>-</code> to clear all."),
}


# ---- menus ---------------------------------------------------------------------------------------
async def m_main():
    rows = [
        [btn("🔐 Verification", cb="m:verify"), btn("💎 Premium", cb="m:premium")],
        [btn("🆓 Free Limit", cb="m:limit"), btn("🌍 Refer & Earn", cb="m:refer")],
        [btn("📢 Force Sub", cb="m:fsub"), btn("♻️ Auto Delete", cb="m:autodel")],
        [btn("📝 Caption", cb="m:caption"), btn("🔘 Buttons", cb="m:buttons")],
        [btn("🔎 Search", cb="m:search"), btn("📂 Index Channels", cb="m:index")],
        tg("🛡 Protect Content", "protect", "main"),
        tg("🎬 IMDb Info", "imdb_on", "main"),
        [btn("📊 Stats", cb="m:stats")],
    ]
    return "⚙️ <b>Bot Settings</b>\nPick a section. Changes apply instantly.", rows


async def m_verify():
    steps = "  ".join(f"{i}/3 {'✅' if cfg.get(f'v{i}_on') else '❌'}" for i in (1, 2, 3))
    text = (f"🔐 <b>Token Verification</b>: {onoff(cfg.get('verify_on'))}\n{steps}\n\n"
            "🕛 Users who have not finished the last step go back to <b>1/3</b> at 12:00 AM IST.\n"
            f"Min gap: <b>{cfg.get('verify_min_gap')}s</b> · Monetag zone: <code>{esc(cfg.get('monetag_zone') or '-')}</code>")
    rows = [tg("Verification", "verify_on", "verify"),
            [btn("1️⃣ Step 1", cb="m:vs1"), btn("2️⃣ Step 2", cb="m:vs2"), btn("3️⃣ Step 3", cb="m:vs3")],
            ed("⏱ Min Verify Gap", "verify_min_gap", "verify"),
            ed("🎯 Monetag Zone ID", "monetag_zone", "verify"),
            ed("⏳ Monetag Min Watch Sec", "monetag_min_sec", "verify"),
            ed("📣 Verify Log Channel", "log_channel", "verify"),
            back()]
    return text, rows


async def m_vs(n):
    t = cfg.get(f"v{n}_type")
    today = (await stats.find_one({"_id": f"v{n}:{today_ist()}"}) or {}).get("n", 0)
    text = (f"⏰ <b>Verification {n}/3</b>: {onoff(cfg.get(f'v{n}_on'))}\n"
            f"Type: <b>{t}</b>\n"
            f"Free time after this step: <b>{human_time(cfg.get(f'v{n}_time'))}</b>\n")
    if t == "shortener":
        text += f"Shortener: <code>{esc(cfg.get(f'v{n}_api') or '-')}</code> · key <code>{mask(cfg.get(f'v{n}_key'))}</code>\n"
    text += f"Tutorial: {esc(cfg.get(f'v{n}_tut') or '-')}\n👥 Verified today: <b>{today}</b>"
    rows = [tg(f"Step {n}", f"v{n}_on", f"vs{n}"),
            [btn(f"🔁 Type: {t.title()} (tap to switch)", cb=f"x:vtype:{n}", color="blue")]]
    if t == "shortener":
        rows += [ed("🔗 Shortener Domain", f"v{n}_api", f"vs{n}"), ed("🔑 Shortener API Key", f"v{n}_key", f"vs{n}")]
    rows += [ed("⏳ Free Time", f"v{n}_time", f"vs{n}"), ed("🎓 Tutorial Link", f"v{n}_tut", f"vs{n}"), back("verify")]
    return text, rows


async def m_premium():
    cnt = await users.count_documents({"premium_until": {"$gt": now()}})
    text = f"💎 <b>Premium</b>: {onoff(cfg.get('premium_on'))}\nActive premium users: <b>{cnt}</b>\n\nPremium users skip verification and limits."
    rows = [tg("Premium", "premium_on", "premium"), ed("🧵 Premium Plan Message", "premium_msg", "premium"),
            [btn("➕ Add Premium User", cb="x:padd"), btn("➖ Remove", cb="x:prem")],
            [btn("🚦 Premium Users List", cb="x:plist")], back()]
    return text, rows


async def m_limit():
    cnt, per = cfg.get("limit_count"), cfg.get("limit_period")
    state_txt = f"<b>{cnt}</b> files per <b>{per}</b>" if cnt else "❌ Disabled (unlimited)"
    text = (f"🆓 <b>Free Usage Limit</b>: {state_txt}\n\nUsers get this many files free, then must verify "
            "or buy premium. Works only when Verification or Premium is ON.")
    rows = [ed("✏️ Set Free Limit", "limit_count", "limit"),
            [btn(("✅ " if per == p else "") + p.title(), cb=f"x:per:{p}") for p in ("day", "week", "month", "year")],
            [btn("🗑 Delete Limit", cb="x:limdel", color="red")], back()]
    return text, rows


async def m_refer():
    text = (f"🌍 <b>Refer & Earn</b>: {onoff(cfg.get('refer_on'))}\n"
            f"Each referral gives <b>{cfg.get('refer_days')} day(s)</b> premium to both users.")
    return text, [tg("Refer & Earn", "refer_on", "refer"), ed("🎁 Premium Days", "refer_days", "refer"), back()]


async def m_fsub():
    ch = cfg.get("fsub")
    text = (f"📢 <b>Force Subscribe</b>: {onoff(cfg.get('fsub_on'))}\nChannels: <b>{len(ch)}</b>\n\n"
            "Tap a channel to switch Normal / Join Request mode.")
    rows = [tg("Force Subscribe", "fsub_on", "fsub")]
    rows += [[btn(f"{'🔒' if c['mode'] == 'request' else '📢'} {c['title'][:30]}", cb=f"m:fc{i}")] for i, c in enumerate(ch)]
    rows += [[btn("➕ Add Channel", cb="x:fadd")], ed("✏️ Force Sub Message", "fsub_msg", "fsub"), back()]
    return text, rows


async def m_fc(i):
    c = cfg.get("fsub")[i]
    mode = "Join Request" if c["mode"] == "request" else "Normal"
    text = f"📄 <b>{esc(c['title'])}</b>\nID: <code>{c['id']}</code>\nMode: <b>{mode}</b>"
    rows = [[btn(f"🔁 Switch to {'Normal' if c['mode'] == 'request' else 'Join Request'}", cb=f"x:fmode:{i}", color="blue")],
            [btn("🗑 Remove Channel", cb=f"x:frem:{i}", color="red")], back("fsub")]
    return text, rows


async def m_caption():
    text = f"📝 <b>Caption template</b>\n\n<code>{esc(cfg.get('caption'))}</code>\n\nPlaceholders: {{file_name}} {{file_size}} {{caption}} {{quality}} {{episode}} {{language}}"
    return text, [ed("✏️ Change Caption", "caption", "caption"), [btn("♻️ Reset Default", cb="x:capreset")], back()]


async def m_buttons():
    rows_cfg = cfg.get("buttons")
    shown = "\n".join(" && ".join(b["t"] for b in r) for r in rows_cfg) or "None"
    text = f"🔘 <b>Message Buttons</b>\nAdded under every file.\n\n{esc(shown)}"
    return text, [[btn("➕ Set Buttons", cb="x:btns")], [btn("🗑 Clear", cb="x:btnclear", color="red")], back()]


async def m_autodel():
    text = (f"♻️ <b>Auto Delete</b>: {onoff(cfg.get('autodel_on'))}\n"
            f"Delete time: <b>{human_time(cfg.get('autodel_min'))}</b>")
    rows = [tg("Auto Delete", "autodel_on", "autodel"), ed("⏱ Set Time", "autodel_min", "autodel"),
            ed("💬 Deleted Message", "autodel_msg", "autodel"), tg("Get File Again button", "again_btn", "autodel"), back()]
    return text, rows


async def m_search():
    text = (f"🔎 <b>Search</b>\nResults per page: <b>{cfg.get('results_per_page')}</b>\n"
            f"Typo tolerance: <b>{cfg.get('fuzzy_cutoff')}</b>\nGet All max: <b>{cfg.get('getall_max')}</b>")
    rows = [tg("IMDb Info", "imdb_on", "search"), tg("Filters (Quality/Language/Season)", "filters_on", "search"),
            tg("Get All Files button", "getall_on", "search"),
            ed("📦 Get All Max Files", "getall_max", "search"),
            ed("📄 Results Per Page", "results_per_page", "search"),
            ed("🧠 Typo Tolerance", "fuzzy_cutoff", "search"), back()]
    return text, rows


async def m_index():
    ch = cfg.get("index_channels")
    text = (f"📂 <b>Auto-index channels</b>: {len(ch)}\n\nNew audio, video and document posts (with caption) are "
            "saved automatically. Old posts: <code>/index CHANNEL_ID LAST_MSG_ID</code>")
    rows = [[btn(f"🗑 {c}", cb=f"x:irem:{i}")] for i, c in enumerate(ch)]
    rows += [[btn("➕ Add Channel", cb="x:iadd")], back()]
    return text, rows


async def m_stats():
    d = today_ist()
    vs = [(await stats.find_one({"_id": f"v{i}:{d}"}) or {}).get("n", 0) for i in (1, 2, 3)]
    text = (f"📊 <b>Stats</b>\nUsers: <b>{await users.count_documents({})}</b>\n"
            f"Files: <b>{await files.count_documents({})}</b>\n"
            f"Premium: <b>{await users.count_documents({'premium_until': {'$gt': now()}})}</b>\n"
            f"Verified today: 1/3 <b>{vs[0]}</b> · 2/3 <b>{vs[1]}</b> · 3/3 <b>{vs[2]}</b>")
    return text, [back()]


MENUS = {"main": m_main, "verify": m_verify, "premium": m_premium, "limit": m_limit, "refer": m_refer,
         "fsub": m_fsub, "caption": m_caption, "buttons": m_buttons, "autodel": m_autodel,
         "search": m_search, "index": m_index, "stats": m_stats}


async def render(name):
    if name.startswith("vs"):
        return await m_vs(int(name[2:]))
    if name.startswith("fc"):
        return await m_fc(int(name[2:]))
    return await MENUS[name]()


async def show(q, name):
    text, rows = await render(name)
    try:
        await q.message.edit_text(text, reply_markup=kb(rows))
    except MessageNotModified:
        pass


@Client.on_message(filters.command("settings") & filters.private & OWNER)
async def settings_cmd(c, m):
    await state.delete_one({"_id": m.from_user.id})
    text, rows = await m_main()
    await m.reply(text, reply_markup=kb(rows))


@Client.on_callback_query(filters.regex(r"^m:") & OWNER)
async def cb_menu(c, q):
    await show(q, q.data[2:])
    await q.answer()


@Client.on_callback_query(filters.regex(r"^t:") & OWNER)
async def cb_toggle(c, q):
    _, key, menu = q.data.split(":")
    await cfg.put(key, not cfg.get(key))
    await show(q, menu)
    await q.answer("Saved")


async def ask(q, kind, key, menu, prompt):
    await state.update_one({"_id": q.from_user.id},
                           {"$set": {"key": key, "menu": menu, "kind": kind, "at": now()}}, upsert=True)
    await q.message.reply(f"✏️ {prompt}\n\n/cancel to stop")
    await q.answer()


@Client.on_callback_query(filters.regex(r"^e:") & OWNER)
async def cb_edit(c, q):
    _, key, menu = q.data.split(":")
    kind, prompt = EDITS[key]
    await ask(q, kind, key, menu, prompt)


@Client.on_callback_query(filters.regex(r"^x:") & OWNER)
async def cb_action(c, q):
    parts = q.data.split(":")
    act = parts[1]
    arg = parts[2] if len(parts) > 2 else ""
    if act in SPECIAL:
        menu, prompt = SPECIAL[act]
        return await ask(q, act, act, menu, prompt)
    if act == "vtype":
        k = f"v{arg}_type"
        await cfg.put(k, "monetag" if cfg.get(k) == "shortener" else "shortener")
        await show(q, f"vs{arg}")
    elif act == "per":
        await cfg.put("limit_period", arg)
        await show(q, "limit")
    elif act == "limdel":
        await cfg.put("limit_count", 0)
        await show(q, "limit")
    elif act == "capreset":
        await cfg.put("caption", "{file_name}\n\n💾 {file_size}")
        await show(q, "caption")
    elif act == "btnclear":
        await cfg.put("buttons", [])
        await show(q, "buttons")
    elif act == "irem":
        ch = cfg.get("index_channels")
        ch.pop(int(arg))
        await cfg.put("index_channels", ch)
        await show(q, "index")
    elif act == "frem":
        ch = cfg.get("fsub")
        ch.pop(int(arg))
        await cfg.put("fsub", ch)
        await show(q, "fsub")
    elif act == "fmode":
        ch = cfg.get("fsub")
        i = int(arg)
        new = "normal" if ch[i]["mode"] == "request" else "request"
        try:
            title, link = await make_link(c, ch[i]["id"], new)
        except Exception as e:
            return await q.answer(f"Failed: {e}"[:190], show_alert=True)
        ch[i].update(mode=new, link=link, title=title)
        await cfg.put("fsub", ch)
        await show(q, f"fc{i}")
    elif act == "plist":
        rows = await users.find({"premium_until": {"$gt": now()}}).limit(40).to_list(40)
        txt = "\n".join(f"<code>{u['_id']}</code> - until {u['premium_until']:%d %b %Y}" for u in rows) or "No premium users."
        await q.message.reply(f"🚦 <b>Premium users</b>\n\n{txt}")
    await q.answer()


# ---- value input ------------------------------------------------------------------------------------
async def apply(c, st, m):
    key, kind, text = st["key"], st["kind"], m.text.strip()

    if kind == "int":
        if not text.lstrip("-").isdigit():
            raise ValueError("Send a number.")
        v = int(text)
        lo, hi = {"results_per_page": (3, 15), "fuzzy_cutoff": (0, 100), "getall_max": (1, 100)}.get(key, (0, 10**6))
        if not lo <= v <= hi:
            raise ValueError(f"Send a number from {lo} to {hi}.")
        await cfg.put(key, v)
    elif kind == "dur":
        await cfg.put(key, parse_duration(text))
    elif kind == "str":
        await cfg.put(key, "" if text == "-" else text)
    elif kind == "url":
        if text != "-" and not text.lower().startswith(("http://", "https://")):
            raise ValueError("Send a link starting with http(s)://")
        await cfg.put(key, "" if text == "-" else text)
    elif kind == "text":
        value = m.text.html
        if key == "caption":
            try:
                value.format_map({"file_name": "", "file_size": "", "caption": "", "quality": "", "episode": "", "language": ""})
            except Exception:
                raise ValueError("Bad placeholder. Use only {file_name} {file_size} {caption} {quality} {episode} {language}")
        await cfg.put(key, value)
    elif kind == "cid":
        v = int(text) if text.lstrip("-").isdigit() else None
        if v is None:
            raise ValueError("Send a numeric chat ID.")
        if v:
            await c.get_chat(v)
        await cfg.put(key, v)
    elif kind == "padd":
        bits = text.split()
        if len(bits) != 2 or not (bits[0].isdigit() and bits[1].isdigit()):
            raise ValueError("Send: user_id days")
        until = await give_premium(int(bits[0]), int(bits[1]))
        return f"✅ Premium until {until:%d %b %Y}"
    elif kind == "prem":
        if not text.isdigit():
            raise ValueError("Send a numeric user ID.")
        return "✅ Removed." if await remove_premium(int(text)) else "⚠️ User not found."
    elif kind in ("fadd", "iadd"):
        if not text.lstrip("-").isdigit():
            raise ValueError("Send a numeric channel ID.")
        cid = int(text)
        try:
            title, link = await make_link(c, cid, "normal") if kind == "fadd" else (None, None)
            if kind == "iadd":
                await c.get_chat(cid)
        except Exception as e:
            raise ValueError(f"Cannot access that chat (is the bot admin there?): {e}")
        if kind == "fadd":
            ch = [x for x in cfg.get("fsub") if x["id"] != cid]
            ch.append({"id": cid, "title": title, "mode": "normal", "link": link})
            await cfg.put("fsub", ch)
        else:
            ch = cfg.get("index_channels")
            if cid not in ch:
                ch.append(cid)
            await cfg.put("index_channels", ch)
    elif kind == "btns":
        await cfg.put("buttons", [] if text == "-" else parse_buttons(m.text))
    return "✅ Saved."


@Client.on_message(filters.private & filters.text & OWNER, group=-1)
async def state_input(c, m):
    st = await state.find_one({"_id": m.from_user.id})
    if not st:
        return
    if m.text.startswith("/cancel"):
        await state.delete_one({"_id": m.from_user.id})
        await m.reply("❌ Cancelled.", reply_markup=kb([back(st["menu"])]))
        return m.stop_propagation()
    if m.text.startswith("/"):
        await state.delete_one({"_id": m.from_user.id})
        return  # a normal command: let it run
    err, done = None, None
    try:
        done = await apply(c, st, m)
    except ValueError as e:
        err = str(e)
    except Exception as e:
        err = f"Error: {e}"
    if err:
        await m.reply(f"⚠️ {esc(err)}\nTry again or /cancel")
    else:
        await state.delete_one({"_id": m.from_user.id})
        await m.reply(done, reply_markup=kb([back(st["menu"])]))
    m.stop_propagation()
