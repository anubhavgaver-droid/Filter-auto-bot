"""Single place that builds every button. If your Kurigram build supports coloured
(styled) buttons they are used automatically; otherwise plain buttons are sent."""
import inspect

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from database import settings as cfg

try:
    from pyrogram import enums as _enums
    _STYLE = getattr(_enums, "ButtonStyle", None)
except Exception:  # pragma: no cover
    _STYLE = None

_SUPPORTED = _STYLE is not None and "style" in inspect.signature(InlineKeyboardButton.__init__).parameters
_MAP = {}
if _SUPPORTED:
    for _name, _attr in (("red", "DANGER"), ("green", "SUCCESS"), ("blue", "PRIMARY")):
        _val = getattr(_STYLE, _attr, None)
        if _val is not None:
            _MAP[_name] = _val


def btn(text, cb=None, url=None, web=None, color=None):
    kw = {"style": _MAP[color]} if color in _MAP else {}
    if url:
        return InlineKeyboardButton(text, url=url, **kw)
    if web:
        return InlineKeyboardButton(text, web_app=WebAppInfo(url=web), **kw)
    return InlineKeyboardButton(text, callback_data=cb or "noop", **kw)


def kb(rows):
    return InlineKeyboardMarkup(rows)


def custom_markup():
    """The owner's 'Message Button' rows, attached under every delivered file."""
    rows = [[btn(b["t"], url=b["u"], color=b.get("c") or None) for b in row] for row in cfg.get("buttons")]
    return kb(rows) if rows else None
