import re

from rapidfuzz import fuzz

from helpers.utils import clean, meta, now

from .db import files


async def save_media(m):
    """Index one channel message (document / video / audio). Returns True if it was new."""
    media = m.document or m.video or m.audio
    if not media:
        return False
    cap = m.caption or ""
    name = getattr(media, "file_name", None) or cap.split("\n")[0][:80] or "file"
    doc = {
        "fid": media.file_id,
        "n": name,
        "sz": media.file_size or 0,
        "t": "video" if m.video else "audio" if m.audio else "doc",
        "cap": cap,
        "s": clean(f"{name} {cap}"),   # searchable text: file name + caption
        "cn": clean(name),
        "chat": m.chat.id,
        "mid": m.id,
        "m": meta(name, cap),
        "at": now(),
    }
    r = await files.update_one({"_id": media.file_unique_id}, {"$set": doc}, upsert=True)
    return r.upserted_id is not None


async def search_files(query, cutoff=70, limit=100):
    words = [w for w in clean(query).split() if w]
    if not words:
        return []
    cond = {"$and": [{"s": {"$regex": re.escape(w)}} for w in words]}
    res = await files.find(cond).sort("at", -1).limit(limit).to_list(limit)
    if res:
        return res
    # typo tolerance: shortlist by 3-letter prefixes, then score with rapidfuzz
    pre = [w[:3] for w in words if len(w) >= 3] or words
    cond = {"$or": [{"s": {"$regex": re.escape(p)}} for p in pre]}
    cands = await files.find(cond).limit(1500).to_list(1500)
    q = " ".join(words)
    scored = [(fuzz.token_set_ratio(q, d["cn"]), d) for d in cands]
    scored = [x for x in scored if x[0] >= cutoff]
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:limit]]
