from urllib.parse import quote

import aiohttp

from helpers.utils import imdb_query

_cache = {}
_KINDS = ("movie", "tvSeries", "tvMiniSeries", "tvMovie", "tvSpecial", "video")


async def lookup(query):
    """IMDb title info through IMDb's public suggestion endpoint (no API key)."""
    q = imdb_query(query)
    if len(q) < 3 or not q[0].isalnum():
        return None
    if q in _cache:
        return _cache[q]
    info = None
    try:
        url = f"https://v3.sg.media-imdb.com/suggestion/{q[0]}/{quote(q)}.json"
        async with aiohttp.ClientSession(headers={"User-Agent": "Mozilla/5.0"}) as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
                data = await r.json(content_type=None)
        for d in data.get("d", []):
            if str(d.get("id", "")).startswith("tt") and d.get("qid") in _KINDS:
                info = {
                    "id": d["id"],
                    "title": d.get("l", ""),
                    "year": d.get("y"),
                    "cast": d.get("s", ""),
                    "poster": (d.get("i") or {}).get("imageUrl"),
                    "kind": d.get("q", ""),
                }
                break
    except Exception:
        info = None
    if len(_cache) > 500:
        _cache.clear()
    _cache[q] = info
    return info
