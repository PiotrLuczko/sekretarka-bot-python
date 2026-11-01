import logging
import os
import re

from .ai.openrouter import REASONING_OFF, REASONING_ON
from .storage import JsonFile, Stores
from .hours import parse_hours

log = logging.getLogger("sekretarkabot.config")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT_CONF = os.path.join(ROOT, "bot.conf")
CHANNELS_CONF = os.path.join(ROOT, "channels.conf")
AI_CONF = os.path.join(ROOT, "ai.conf")
API_KEYS_CONF = os.path.join(ROOT, "api_keys.conf")
INVITED_CHANNELS_FILE = os.path.join(ROOT, "invited_channels.txt")
GENDERS_FILE = os.path.join(ROOT, "genders.json")
MINORS_FILE = os.path.join(ROOT, "minors.json")
CONVERSATIONS_FILE = os.path.join(ROOT, "conversations.json")
NEWS_CACHE_FILE = os.path.join(ROOT, "news_cache.json")

VALID_BACKENDS = {"openrouter", "llamacpp"}
VALID_REASONING = {REASONING_ON, REASONING_OFF}
DEFAULT_ENGAGE_INTERVAL = 45    # minutes
DEFAULT_ENGAGE_ACTIVE = (8, 23)
DEFAULT_REPLY_CHANCE = 8        # percent
DEFAULT_ENGAGE_RECENT = 60      # minutes since the target last spoke on the channel
DEFAULT_ENGAGE_MAX_IDLE = 15    # minutes of WHOIS idle time above which nobody is at the keyboard
DEFAULT_TOPIC_CHANCE = 10       # percent of lines asking about the channel topic
DEFAULT_MATCH_BUDDY_CHANCE = 30 # percent of lines to the match buddy reminding of today's match
DEFAULT_CHEEKY_CHANCE = 20      # percent of replies allowed a bolder, naughtier remark
DEFAULT_CHEEKY_NIGHT_HOURS = (21, 6)
DEFAULT_CHEEKY_NIGHT_CHANCE = 40  # cheeky_chance in the evening and at night
DEFAULT_JOKE_CHANCE = 10        # percent of replies with an unasked joke
MINUTES_PER_DAY = 1440

# Integer channel settings: name -> (lowest, highest) allowed value
_INT_SETTINGS = {
    "engage_interval": (1, MINUTES_PER_DAY),
    "engage_recent": (1, MINUTES_PER_DAY),
    "engage_max_idle": (1, MINUTES_PER_DAY),
    "reply_chance": (0, 100),
    "topic_chance": (0, 100),
    "match_buddy_chance": (0, 100),
    "cheeky_chance": (0, 100),
    "cheeky_night_chance": (0, 100),
    "joke_chance": (0, 100),
}
# Hour range channel settings, "START-END"
_HOURS_SETTINGS = {"engage_active", "cheeky_night_hours"}


def default_channel(name):
    return {
        "name": name,
        "backend": "",               # empty = use ai.conf default
        "engage": True,
        "engage_interval": DEFAULT_ENGAGE_INTERVAL,
        "engage_active": DEFAULT_ENGAGE_ACTIVE,
        "reply_chance": DEFAULT_REPLY_CHANCE,
        "engage_recent": DEFAULT_ENGAGE_RECENT,
        "engage_max_idle": DEFAULT_ENGAGE_MAX_IDLE,
        "topic": "",                 # empty = no channel topic to ask about
        "topic_chance": DEFAULT_TOPIC_CHANCE,
        "owner": "",                 # nick told in private about refused DM requests
        "match_buddy": "",           # nick reminded now and then of today's match
        "match_buddy_chance": DEFAULT_MATCH_BUDDY_CHANCE,
        "cheeky_chance": DEFAULT_CHEEKY_CHANCE,
        "cheeky_night_hours": DEFAULT_CHEEKY_NIGHT_HOURS,
        "cheeky_night_chance": DEFAULT_CHEEKY_NIGHT_CHANCE,
        "joke_chance": DEFAULT_JOKE_CHANCE,
    }


_CHAN_RE = re.compile(r'^channel\s+"([^"]+)"\s+\{')


def load_channel_config(path=CHANNELS_CONF):
    cfg = {}
    if not os.path.exists(path):
        log.warning("No channels.conf at %s", path)
        return cfg

    with open(path, encoding="utf-8") as f:
        content = f.read()

    chan = None
    cur = None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        if cur is None:
            m = _CHAN_RE.match(line)
            if m:
                chan = m.group(1)
                cur = default_channel(chan)
            else:
                log.warning("Ignoring line outside a channel block: %r", line)
            continue

        if line == "}":
            cfg[chan.lower()] = cur
            chan = None
            cur = None
            continue

        if line.startswith("backend "):
            val = line.split(None, 1)[1].strip()
            if val in VALID_BACKENDS:
                cur["backend"] = val
            else:
                log.warning("Unknown backend '%s' for %s", val, chan)
        elif line.startswith("engage "):
            val = line.split(None, 1)[1].strip()
            cur["engage"] = val in ("on", "1", "true", "yes")
        elif line.split(None, 1)[0] in _INT_SETTINGS:
            _apply_int_setting(cur, line)
        elif line.split(None, 1)[0] in _HOURS_SETTINGS:
            _apply_hours_setting(cur, line)
        elif line.startswith("topic "):
            cur["topic"] = line.split(None, 1)[1].strip()
        elif line.startswith("owner "):
            cur["owner"] = line.split(None, 1)[1].strip()
        elif line.startswith("match_buddy "):
            cur["match_buddy"] = line.split(None, 1)[1].strip()
        else:
            log.warning("Unknown setting %r for %s", line, chan)

    if cur is not None:
        log.warning("Channel block for %s is not closed with '}' - ignored", chan)

    log.info("Loaded %d channel(s) from %s", len(cfg), path)
    for _, c in cfg.items():
        log.info(
            "  %s -> backend=%s, engage=%s, interval=%dmin, active=%d-%d, reply_chance=%d%%, "
            "recent=%dmin, max_idle=%dmin, topic=%s (%d%%), owner=%s, match_buddy=%s (%d%%), "
            "cheeky=%d%% (%d%% at %d-%d), joke=%d%%",
            c["name"], c["backend"] or "(default)", c["engage"],
            c["engage_interval"], c["engage_active"][0], c["engage_active"][1],
            c["reply_chance"], c["engage_recent"], c["engage_max_idle"],
            c["topic"] or "(none)", c["topic_chance"],
            c["owner"] or "(none)", c["match_buddy"] or "(none)", c["match_buddy_chance"],
            c["cheeky_chance"], c["cheeky_night_chance"], *c["cheeky_night_hours"],
            c["joke_chance"],
        )
    return cfg


def _apply_int_setting(channel, line):
    name, _, value = line.partition(" ")
    value = value.strip()
    if not value.isdigit():
        log.warning("%s for %s must be a whole number, got %r", name, channel["name"], value)
        return
    lowest, highest = _INT_SETTINGS[name]
    channel[name] = max(lowest, min(highest, int(value)))


def _apply_hours_setting(channel, line):
    name, _, value = line.partition(" ")
    hours = parse_hours(value)
    if hours is None:
        log.warning("%s for %s must be START-END hours (0-23), got %r",
                    name, channel["name"], value.strip())
        return
    channel[name] = hours


def load_bot_conf(path=BOT_CONF):
    conf = {
        "server": "irc.pirc.pl",
        "port": 6697,
        "ssl": True,
        "nick": "Sekretarka",
        "realname": "Sekretarka",
        "username": "Sekretarka",
        "server_password": "",
        "nickserv_password": "",
        "ignore": [],
        "nick_aliases": [],
        "accept_invites": True,
        "max_invited_channels": 10,
    }
    if not os.path.exists(path):
        log.warning("No bot.conf at %s — using defaults", path)
        return conf
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k in ("port",):
                conf[k] = int(v)
            elif k == "max_invited_channels":
                conf[k] = max(0, int(v))
            elif k in ("ssl", "accept_invites"):
                conf[k] = v.lower() in ("1", "true", "yes", "on")
            elif k == "ignore":
                conf[k] = [nick.lower() for nick in _comma_list(v)]
            elif k == "nick_aliases":
                conf[k] = _comma_list(v)
            else:
                conf[k] = v
    return conf


def _comma_list(value):
    return [item.strip() for item in value.split(",") if item.strip()]


DEFAULT_NEWS_FEEDS = (
    "https://www.polsatnews.pl/rss/polska.xml",
    "https://www.polsatsport.pl/rss/pilkanozna.xml",
    "https://www.polsatsport.pl/rss/siatkowka.xml",
)


def load_ai_conf(path=AI_CONF):
    conf = default_ai_conf()
    if not os.path.exists(path):
        log.warning("No ai.conf at %s — using defaults", path)
        return conf
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "backend" and v in VALID_BACKENDS:
                conf[k] = v
            elif k == "openrouter_reasoning":
                if v in VALID_REASONING:
                    conf[k] = v
            elif k == "context_messages" and k in conf:
                conf[k] = max(1, int(v))
            elif k == "temperature" and k in conf:
                conf[k] = max(0.0, min(2.0, float(v)))
            elif k == "max_tokens" and k in conf:
                conf[k] = max(16, int(v))
            elif k in ("max_calls_per_minute", "max_replies_per_nick_per_hour"):
                conf[k] = max(1, int(v))
            elif k == "news_feeds":
                conf[k] = _comma_list(v)
            elif k == "news_chance":
                conf[k] = max(0, min(100, int(v)))
            elif k in conf:
                conf[k] = v
    return conf


def default_ai_conf():
    return {
        "backend": "openrouter",
        "openrouter_model": "google/gemma-4-e4b",
        "openrouter_url": "https://openrouter.ai/api/v1",
        "openrouter_reasoning": REASONING_OFF,
        "llamacpp_url": "http://127.0.0.1:8080/v1",
        "llamacpp_model": "gemma-4-e4b",
        "context_messages": 50,
        "temperature": 0.7,
        "max_tokens": 200,
        "max_calls_per_minute": 20,
        "max_replies_per_nick_per_hour": 40,
        "news_feeds": list(DEFAULT_NEWS_FEEDS),
        "news_chance": 15,
    }


def default_stores():
    return Stores(genders=JsonFile(GENDERS_FILE), minors=JsonFile(MINORS_FILE),
                  conversations=JsonFile(CONVERSATIONS_FILE))


def load_api_keys(path=API_KEYS_CONF):
    keys = {"openrouter_api_key": ""}
    if not os.path.exists(path):
        log.warning("No api_keys.conf at %s", path)
        return keys
    # every secret lives here, gitignored, rather than in bot.conf next to the settings
    pat = re.compile(r'^\s*(\w+_api_key|nickserv_password)\s*=\s*"([^"]*)"\s*$')
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = pat.match(line)
            if m:
                keys[m.group(1)] = m.group(2)
    return keys
