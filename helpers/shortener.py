from urllib.parse import quote

import aiohttp


async def shorten(domain, key, link):
    """Works with the common '/api?api=KEY&url=LINK' shorteners. Returns None on failure
    (never the raw link, so users cannot skip verification)."""
    if not domain or not key:
        return None
    domain = domain.replace("https://", "").replace("http://", "").strip("/")
    url = f"https://{domain}/api?api={key}&url={quote(link, safe='')}"
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                d = await r.json(content_type=None)
        return d.get("shortenedUrl") or d.get("shortened_url") or d.get("short_url")
    except Exception:
        return None
