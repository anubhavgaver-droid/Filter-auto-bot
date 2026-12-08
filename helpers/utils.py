import html
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
esc = html.escape


def now():
    """Naive UTC datetime (what MongoDB gives back)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today_ist():
    return datetime.now(IST).strftime("%Y-%m-%d")


def period_key(period):
    d = datetime.now(IST)
    if period == "day":
        return d.strftime("%Y-%m-%d")
    if period == "week":
        y, w, _ = d.isocalendar()
        return f"{y}-W{w}"
    if period == "month":
        return d.strftime("%Y-%m")
    return d.strftime("%Y")


def parse_duration(s):
    """'30m' '2h' '1d' '1w' (plain number = minutes) -> minutes."""
    m = re.fullmatch(r"(\d+)\s*(m|min|h|hr|d|day|days|w)?", s.strip().lower())
    if not m:
        raise ValueError("Use a format like 30m, 2h, 1d")
    mult = {"m": 1, "h": 60, "d": 1440, "w": 10080}[(m.group(2) or "m")[0]]
    mins = int(m.group(1)) * mult
    if mins < 1:
        raise ValueError("Time must be at least 1 minute")
    return mins


def human_time(mins):
    mins = int(mins)
    if mins % 1440 == 0:
        d = mins // 1440
        return f"{d} day" + ("s" if d > 1 else "")
    if mins % 60 == 0:
        h = mins // 60
        return f"{h} hour" + ("s" if h > 1 else "")
    return f"{mins} min"


def human_size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{int(n)} B" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} PB"


def clean(text):
    t = (text or "").lower()
    t = re.sub(r"[._\-\[\](){}@+|:,]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_QUAL = re.compile(r"\b(2160p|4k|1080p|720p|480p|360p)\b", re.I)
_LANGS = ["hindi", "english", "tamil", "telugu", "malayalam", "kannada", "bengali", "punjabi",
          "marathi", "gujarati", "urdu", "korean", "japanese", "chinese", "dual audio", "multi audio"]
_EP = re.compile(r"\bS(\d{1,2})\s?E(\d{1,3})\b", re.I)


def meta(name, caption):
    """Read quality / language / episode out of the file name and caption."""
    s = f"{name} {caption}"
    low = s.lower()
    q = _QUAL.search(s)
    e = _EP.search(s)
    return {
        "q": q.group(1).upper() if q else "",
        "l": [x.title() for x in _LANGS if x in low],
        "e": f"S{int(e.group(1)):02d}E{int(e.group(2)):02d}" if e else "",
    }


_NOISE = re.compile(
    r"\b(s\d{1,2}e\d{1,3}|s\d{1,2}|e\d{1,3}|season \d+|episode \d+|\d{3,4}p|4k|hdrip|webrip|web dl|bluray|"
    r"hindi|english|tamil|telugu|dual audio|multi audio|dubbed|movie|series|download|full)\b")


def imdb_query(q):
    t = _NOISE.sub(" ", clean(q))
    return re.sub(r"\s+", " ", t).strip()


def parse_buttons(text):
    """One row per line. 'Text | URL | color' ; two in a row: 'A | url && B | url'."""
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        row = []
        for part in line.split("&&"):
            bits = [x.strip() for x in part.split("|")]
            if len(bits) < 2 or not bits[0]:
                raise ValueError("Each button needs: Text | URL")
            url = bits[1]
            if url.lower().startswith("t.me/"):
                url = "https://" + url
            if not url.lower().startswith(("http://", "https://", "tg://")):
                raise ValueError(f"Bad URL: {url}")
            color = bits[2].lower() if len(bits) > 2 else ""
            if color not in ("", "red", "green", "blue"):
                raise ValueError("Color must be red, green or blue")
            row.append({"t": bits[0][:40], "u": url, "c": color})
        rows.append(row[:2])
    if not rows:
        raise ValueError("No buttons found")
    return rows[:8]
