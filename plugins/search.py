import secrets
import time

from pyrogram import Client, enums, filters

import config
from database import settings as cfg
from database.db import state
from database.files import search_files
from database.users import get_user
from helpers.delivery import schedule_delete
from helpers.imdb import lookup
from helpers.ui import btn, kb
from helpers.utils import esc, human_size

CACHE = {}  # short key -> {uid, q, r, imdb, t}


def _put(uid, q, res, imdb_url):
    for k in [k for k, v in CACHE.items() if time.time() - v["t"] > 1800]:
        CACHE.pop(k, None)
    if len(CACHE) > 500:
        CACHE.pop(next(iter(CACHE)))
    key = secrets.token_hex(3)
    CACHE[key] = {"uid": uid, "q": q, "r": res, "imdb": imdb_url, "t": time.time()}
    return key


def _label(f):
    m = f["m"]
    tag = " ".join(x for x in (m.get("q"), m.get("e")) if x)
    return f"[{human_size(f['sz'])}] {(tag + ' ') if tag else ''}{f['n']}"[:62]


def page_markup(key, page):
    d = CACHE[key]
    per = cfg.get("results_per_page")
    pages = max(1, (len(d["r"]) + per - 1) // per)
    rows = [[btn(_label(f), url=f"https://t.me/{config.BOT_USERNAME}?start=file_{f['_id']}")]
            for f in d["r"][page * per:(page + 1) * per]]
    nav = []
    if page > 0:
        nav.append(btn("⬅️ Prev", cb=f"pg:{key}:{page - 1}"))
    nav.append(btn(f"📄 {page + 1}/{pages}", cb="noop"))
    if page + 1 < pages:
        nav.append(btn("Next ➡️", cb=f"pg:{key}:{page + 1}"))
    rows.append(nav)
    if d["imdb"]:
        rows.append([btn("⭐ IMDb", url=d["imdb"])])
    return kb(rows)


@Client.on_message(filters.text & ~filters.regex(r"^[/!.]") & (filters.group | filters.private), group=1)
async def on_text(c, m):
    u = m.from_user
    if not u or u.is_bot:
        return
    q = m.text.strip()
    if not 2 <= len(q) <= 80:
        return
    private = m.chat.type == enums.ChatType.PRIVATE
    if private and await state.find_one({"_id": u.id}):
        return  # owner is typing a settings value
    if (await get_user(u.id)).get("banned"):
        return

    res = await search_files(q, cfg.get("fuzzy_cutoff"))
    if not res:
        if private:
            await m.reply("❌ No files found. Check the spelling or try fewer words.")
        return

    info = await lookup(q) if cfg.get("imdb_on") else None
    key = _put(u.id, q, res, f"https://www.imdb.com/title/{info['id']}/" if info else None)
    markup = page_markup(key, 0)
    head = f"🔎 <b>{esc(q)}</b> - {len(res)} files"

    sent = None
    if info:
        cap = f"🎬 <b>{esc(info['title'])}</b>" + (f" ({info['year']})" if info.get("year") else "")
        if info.get("kind"):
            cap += f"\n🎞 {esc(info['kind'])}"
        if info.get("cast"):
            cap += f"\n🎭 {esc(info['cast'])}"
        cap += f"\n\n{head}"
        if info.get("poster"):
            try:
                sent = await m.reply_photo(info["poster"], caption=cap, reply_markup=markup, quote=True)
            except Exception:
                sent = None
        if not sent:
            sent = await m.reply_text(cap, reply_markup=markup, quote=True)
    else:
        sent = await m.reply_text(head, reply_markup=markup, quote=True)

    if cfg.get("autodel_on") and not private:
        await schedule_delete(m.chat.id, [sent.id])


@Client.on_callback_query(filters.regex(r"^pg:"))
async def paginate(c, q):
    _, key, page = q.data.split(":")
    d = CACHE.get(key)
    if not d:
        return await q.answer("Search expired. Please search again.", show_alert=True)
    if q.from_user.id != d["uid"]:
        return await q.answer("This is not your search.", show_alert=True)
    await q.message.edit_reply_markup(page_markup(key, int(page)))
    await q.answer()
