# Filter Bot (Kurigram + MongoDB + Render)

```
bot.py            start: Telegram client + web server + background tasks
config.py         environment variables
database/         db.py (collections), settings.py (all options), files.py (index+search), users.py
helpers/          verify.py (1/3-3/3 + limit + premium), delivery.py, fsub.py, shortener.py, imdb.py, ui.py, utils.py
plugins/          start.py, search.py, index.py, settings.py, fsub.py, admin.py
web/              server.py (/health, /ads, /api/*), templates/ads.html (Monetag Mini App)
```

## Render (free)
- Build: `pip install -r requirements.txt`   Start: `python bot.py`
- Env: API_ID, API_HASH, BOT_TOKEN, MONGO_URI, OWNER_IDS, PYTHON_VERSION=3.11.9, BASE_URL (https URL of the service)
- Add an UptimeRobot HTTP monitor on `BASE_URL/health` (5 min).

## Telegram
- BotFather: /setprivacy -> Disable (so the bot can read group messages) or make the bot admin in the group.
- Bot must be admin in every index channel and force-sub channel.

## Monetag
- In Monetag create a Telegram Mini App zone (rewarded interstitial), add this bot as the Mini App.
- /settings -> Verification -> set Monetag Zone ID, then Step N -> switch Type to Monetag.

## Commands (owner)
/settings  /index CHANNEL_ID LAST_MSG_ID  /stats  /ban  /unban  /broadcast (reply)
