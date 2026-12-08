"""Web part: health check for Render + Monetag Telegram Mini App for ad verification."""
import hashlib
import hmac
import json
import os
import re
import time
from urllib.parse import parse_qsl

from aiohttp import web

import config
from database import settings as cfg
from database.db import tokens
from helpers.verify import claim, finish

_TEMPLATE = open(os.path.join(os.path.dirname(__file__), "templates", "ads.html"), encoding="utf-8").read()


def telegram_user(init_data):
    """Validate Telegram WebApp initData (HMAC) and return the user dict, else None."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        got = pairs.pop("hash", "")
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > 86400:
            return None
        return json.loads(pairs["user"])
    except Exception:
        return None


async def _read(request):
    try:
        body = await request.json()
    except Exception:
        return None, None, None
    user = telegram_user(body.get("initData", ""))
    doc = await tokens.find_one({"_id": str(body.get("t", ""))})
    return body, user, doc


def _valid(user, doc):
    return bool(user and doc and doc["uid"] == user["id"] and not doc["used"]
                and cfg.get(f"v{doc['step']}_type") == "monetag")


async def index(request):
    return web.Response(text="OK")


async def ads_page(request):
    zone = re.sub(r"[^A-Za-z0-9_]", "", str(cfg.get("monetag_zone") or ""))
    return web.Response(text=_TEMPLATE.replace("{{ZONE}}", zone), content_type="text/html")


async def ad_start(request):
    _, user, doc = await _read(request)
    if not _valid(user, doc):
        return web.json_response({"ok": False, "err": "Invalid or expired link. Request the file again."})
    await tokens.update_one({"_id": doc["_id"]}, {"$set": {"started": time.time()}})
    return web.json_response({"ok": True})


async def ad_done(request):
    _, user, doc = await _read(request)
    if not _valid(user, doc):
        return web.json_response({"ok": False, "err": "Invalid or expired link."})
    started = doc.get("started")
    if not started or time.time() - started < cfg.get("monetag_min_sec"):
        return web.json_response({"ok": False, "err": "Ad was skipped. Watch it fully and try again."})
    claimed = await claim(doc["_id"], user["id"])
    if not claimed:
        return web.json_response({"ok": False, "err": "Already used."})
    await finish(request.app["bot"], claimed)
    return web.json_response({"ok": True})


def make_app(bot):
    app = web.Application()
    app["bot"] = bot
    app.add_routes([
        web.get("/", index),
        web.get("/health", index),
        web.get("/ads", ads_page),
        web.post("/api/start", ad_start),
        web.post("/api/done", ad_done),
    ])
    return app
