import secrets
import time

from pyrogram import Client, enums, filters

import config
from database import settings as cfg
from database.db import state
from database.files import search_files
from database.users import get_user
from helpers.delivery import make_batch, schedule_delete
from helpers.imdb import lookup
from helpers.ui import btn, kb
from helpers.utils import esc, human_size

CACHE = {}  # short key -> {uid, q, all, r (filtered), f (active filters), imdb, t}
KINDS = {"q": "🎞 Quality", "l": "🌐 Language", "s": "📺 Season"}
_QORDER = ["360P", "480P", "720P", "1080P", "2160P", "4K"]


def _put(uid, q, res, imdb_url):
    for k in [k for k, v in CACHE.items() if time.time() - v["t"] > 1800]:
        CACHE.pop(k, None)
    if len(CACHE) > 500:
        CACHE.pop(next(iter(CACHE)))
    key = secrets.token_hex(3)
    CACHE[key] = {"uid": uid, "q": q, "all": res, "r": res, "f": {"q": "", "l": "", "s": ""},
                  "imdb": imdb_url, "t": time.time()}
    return key


def _values(d, kind):
    """Options for one filter, taken from the files of this search."""
    out = set()
    for f in d["all"]:
        m = f["m"]
        vals = [m.get("q")] if kind == "q" else m.get("l", []) if kind == "l" else [m.get("e", "")[:3]]
        out.update(v for v in vals if v)
    if kind == "q":
        return sorted(out, key=lambda x: _QORDER.index(x) if x in _QORDER else 99)
    return sorted(out)


def _match(f, flt):
    m = f["m"]
    return ((not flt["q"] or m.get("q") == flt["q"])
            and (not flt["l"] or flt["l"] in m.get("l", []))
            and (not flt["s"] or m.get("e", "")[:3] == flt["s"]))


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

    if cfg.get("filters_on"):
        bar = []
        for kind, name in KINDS.items():
            if len(_values(d, kind)) >= 2 or d["f"][kind]:
                bar.append(btn(f"{name}: {d['f'][kind]}" if d["f"][kind] else name, cb=f"ft:{key}:{kind}",
                               color="green" if d["f"][kind] else None))
        if bar:
            rows.append(bar)
    if cfg.get("getall_on"):
        n = min(len(d["r"]), cfg.get("getall_max"))
        rows.append([btn(f"📥 Get All Files ({n})", cb=f"ga:{key}", color="blue")])
    if d["imdb"]:
        rows.append([btn("⭐ IMDb", url=d["imdb"])])
    return kb(rows)


def _mine(q):
    d = CACHE.get(q.data.split(":")[1])
    if not d:
        return None, "Search expired. Please search again."
    if q.from_user.id != d["uid"]:
        return None, "This is not your search."
    return d, None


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
                sent = await m.reply_photo(info["poster"], caption=cap, reply_markup=markup)
            except Exception:
                sent = None
        if not sent:
            sent = await m.reply_text(cap, reply_markup=markup)
    else:
        sent = await m.reply_text(head, reply_markup=markup)

    if cfg.get("autodel_on") and not private:
        await schedule_delete(m.chat.id, [sent.id])


@Client.on_callback_query(filters.regex(r"^pg:"))
async def paginate(c, q):
    d, err = _mine(q)
    if err:
        return await q.answer(err, show_alert=True)
    await q.message.edit_reply_markup(page_markup(q.data.split(":")[1], int(q.data.split(":")[2])))
    await q.answer()


@Client.on_callback_query(filters.regex(r"^ft:"))
async def filter_menu(c, q):
    """Show the options of one filter (quality / language / season)."""
    d, err = _mine(q)
    if err:
        return await q.answer(err, show_alert=True)
    _, key, kind = q.data.split(":")
    vals = _values(d, kind)
    rows, row = [], [btn(("✅ " if not d["f"][kind] else "") + "All", cb=f"fs:{key}:{kind}:0")]
    for i, v in enumerate(vals, 1):
        row.append(btn(("✅ " if d["f"][kind] == v else "") + v, cb=f"fs:{key}:{kind}:{i}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("« Back", cb=f"pg:{key}:0")])
    await q.message.edit_reply_markup(kb(rows))
    await q.answer()


@Client.on_callback_query(filters.regex(r"^fs:"))
async def filter_set(c, q):
    d, err = _mine(q)
    if err:
        return await q.answer(err, show_alert=True)
    _, key, kind, i = q.data.split(":")
    vals = _values(d, kind)
    flt = dict(d["f"])
    flt[kind] = "" if i == "0" or int(i) > len(vals) else vals[int(i) - 1]
    res = [f for f in d["all"] if _match(f, flt)]
    if not res:
        return await q.answer("No files for this combination.", show_alert=True)
    d["f"], d["r"] = flt, res
    await q.message.edit_reply_markup(page_markup(key, 0))
    await q.answer()


@Client.on_callback_query(filters.regex(r"^ga:"))
async def get_all(c, q):
    """Opens the bot in PM, which then sends every file of the (filtered) list."""
    d, err = _mine(q)
    if err:
        return await q.answer(err, show_alert=True)
    ids = [f["_id"] for f in d["r"][:cfg.get("getall_max")]]
    if not ids:
        return await q.answer("Nothing to send.", show_alert=True)
    bid = await make_batch(ids)
    await q.answer(url=f"https://t.me/{config.BOT_USERNAME}?start=batch_{bid}")
