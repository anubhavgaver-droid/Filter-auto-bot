"""Every bot setting lives here, is editable from /settings and cached in RAM."""
import copy

from .db import cfg_col

DEFAULTS = {
    # verification
    "verify_on": False,
    "verify_min_gap": 15,          # seconds between link creation and finishing (anti-bypass)
    "monetag_zone": "",
    "monetag_min_sec": 8,          # seconds between ad start and reward (anti-bypass)
    "log_channel": 0,
    # premium
    "premium_on": False,
    "premium_msg": "💎 <b>Premium Plan</b>\n\nNo verification, direct files.\nContact the owner to buy premium.",
    # free usage limit
    "limit_count": 0,
    "limit_period": "day",
    # refer & earn
    "refer_on": False,
    "refer_days": 1,
    # force subscribe
    "fsub_on": False,
    "fsub": [],
    "fsub_msg": "📢 <b>Join our channel(s) first</b>, then tap <b>Try Again</b>.",
    # file message
    "caption": "{file_name}\n\n💾 {file_size}",
    "protect": False,
    "buttons": [],
    # auto delete
    "autodel_on": False,
    "autodel_min": 30,
    "autodel_msg": "🗑 Your file was deleted to avoid copyright issues.",
    "again_btn": True,
    # search
    "imdb_on": True,
    "filters_on": True,          # quality / language / season filter buttons
    "getall_on": True,           # "Get All Files" button
    "getall_max": 30,            # max files sent by one Get All
    "results_per_page": 8,
    "fuzzy_cutoff": 70,
    "index_channels": [],
}

for _i, _mins in ((1, 60), (2, 180), (3, 1440)):
    DEFAULTS.update({
        f"v{_i}_on": True,
        f"v{_i}_type": "shortener",   # shortener | monetag
        f"v{_i}_api": "",
        f"v{_i}_key": "",
        f"v{_i}_time": _mins,          # free access (minutes) after finishing this step
        f"v{_i}_tut": "",
    })

_cache = {}


async def load():
    doc = await cfg_col.find_one({"_id": "cfg"}) or {}
    doc.pop("_id", None)
    _cache.clear()
    _cache.update(doc)


def get(key):
    if key in _cache:
        return _cache[key]
    return copy.deepcopy(DEFAULTS[key])


async def put(key, value):
    _cache[key] = value
    await cfg_col.update_one({"_id": "cfg"}, {"$set": {key: value}}, upsert=True)
