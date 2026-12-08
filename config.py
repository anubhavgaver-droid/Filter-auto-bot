import os

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
MONGO_URI = os.environ["MONGO_URI"]
DB_NAME = os.environ.get("DB_NAME", "filterbot1")

# space separated Telegram user IDs that can use /settings, /index, /broadcast ...
OWNER_IDS = [int(x) for x in os.environ.get("OWNER_IDS", "").split()]

PORT = int(os.environ.get("PORT", "8080"))
# public https URL of this service (Render sets RENDER_EXTERNAL_URL automatically)
BASE_URL = (os.environ.get("BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")

BOT_USERNAME = ""  # filled in bot.py after start
