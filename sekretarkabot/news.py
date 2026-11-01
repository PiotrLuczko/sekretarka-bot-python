"""Current Polish headlines (politics, sport) and match results from RSS feeds,
so the bot can mention real news instead of the model's stale or invented idea
of what is going on."""
import dataclasses
import datetime
import email.utils
import json
import logging
import os
import random
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ElementTree

from .safety import is_injection_attempt
from .text import normalize_for_matching

log = logging.getLogger("sekretarkabot.news")

REFRESH_INTERVAL = 2 * 3600     # seconds; a feed is fetched again only after this long
FETCH_TIMEOUT = 10              # seconds
MAX_HEADLINE_AGE = 6 * 3600     # seconds; older news is no longer "what's going on"
MAX_HEADLINE_CHARS = 200
MAX_SUMMARY_CHARS = 400
MAX_RESULT_AGE = 3 * 24 * 3600  # seconds; "what was the score" means a recent match
MAX_RESULTS = 8                 # newest first; enough for a matchday, short enough for a prompt
MAX_TODAYS_MATCHES = 10         # a full matchday across the feeds, short enough for a prompt
USER_AGENT = "Mozilla/5.0 (compatible; SekretarkaBot)"

# A flirty, joking bot must not quip about deaths, violence or disasters, so
# such headlines are never offered to it. Word starts are anchored and stems
# kept narrow so sport ("piłka nożna", "strzelił gola", "atakujący") and
# politics ("zabierze głos") get through.
SENSITIVE_RE = re.compile(
    r"\b(nie\s+zyj\w*|zgin(al|ela|eli|ely|ac|ie)\b|zmarl\w*|smierc\w*|smierte\w*"
    r"|zabil\w*|zabic|zabij\w*|zabojst\w*|morderst\w*|ofiar(a|y|\b)|tragedi\w*|tragiczn\w*"
    r"|katastrof\w*|wypadek|wypadk\w*|pozar\w*|powodz\w*|zamach\w*|terror\w*|wojn\w*"
    r"|bomb(a|y|ie|ardowa)\w*|strzelanin\w*|postrzel\w*|noz(a|em)?\b|nozownik\w*|rann\w*"
    r"|gwalt\w*|pedofil\w*|molest\w*|samoboj\w*|porwan\w*|zaginion\w*|pogrzeb\w*|zalob\w*)"
)

# Sport sites announce a match on its day as "League: Team A - Team B.
# Transmisja TV i stream online" (or "Gdzie oglądać?"); the part before the
# broadcast note is the match itself. A digit after the dash means a date or
# round ("Cafe Futbol - 1.11."), not an opponent.
MATCH_RE = re.compile(r"^(?P<match>.*\S\s+-\s+[^\W\d].*?)\.\s+(transmisj|gdzie\s+ogl[aą]da)",
                      re.IGNORECASE)

# Sport leads give the score: "Skra Bełchatów przegrała z Wartą Zawiercie 0:3."
# A clock time ("o godzinie 19:00") is not one: hours up to 23, two-digit minutes.
SCORE_RE = re.compile(r"(?<![\d:])(\d{1,3}):(\d{1,3})(?![\d:])")
SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")
_TAG_RE = re.compile(r"<[^>]+>")


@dataclasses.dataclass(frozen=True)
class FeedItem:
    title: str
    published: datetime.datetime | None = None
    summary: str = ""           # the article's lead, where sport feeds give the score


@dataclasses.dataclass(frozen=True)
class Feed:
    refreshed_at: float
    items: tuple


class News:
    def __init__(self, feed_urls, mention_chance, cache=None, fetch=None, clock=time.time):
        """mention_chance: 0-100, the percentage of replies offered a headline;
        cache: NewsCache keeping the feeds across restarts (None = memory only)."""
        self.feed_urls = list(feed_urls)
        self.mention_chance = mention_chance
        self.cache = cache
        self.fetch = fetch or _fetch_text
        self.clock = clock
        self.lock = threading.Lock()
        loaded = cache.load() if cache else {}
        self.feeds = {url: feed for url, feed in loaded.items() if url in self.feed_urls}

    def refresh(self):
        """Fetch the feeds not fetched for REFRESH_INTERVAL; a feed that fails
        keeps its items until they age out."""
        due = [url for url in self.feed_urls if self._is_due(url)]
        for url in due:
            self._refresh_feed(url)
        if due and self.cache:
            with self.lock:
                self.cache.save(dict(self.feeds))

    def headline_to_mention(self):
        """A random current headline for this reply, or "" (most of the time).

        The feed is drawn first, so a busy politics feed does not crowd out sport."""
        current = [items for items in map(self._current, self._fresh_items()) if items]
        if not current or random.randint(0, 99) >= self.mention_chance:
            return ""
        return random.choice(random.choice(current)).title

    def _current(self, items):
        # a feed lists days-old items too: yesterday's "siatkarska sobota" is
        # not news on Sunday; an item without a date is taken at its word
        now = self.clock()
        return [item for item in items
                if not item.published or now - item.published.timestamp() < MAX_HEADLINE_AGE]

    def todays_match(self):
        """A random match announced for today, e.g. "Tauron Liga: Skra - Warta", or ""."""
        matches = self.todays_matches()
        return random.choice(matches) if matches else ""

    def todays_matches(self):
        """Every match announced for today, each once, at most MAX_TODAYS_MATCHES."""
        today = datetime.datetime.fromtimestamp(self.clock()).date()
        matches = (match_in(item.title) for items in self._fresh_items() for item in items
                   if item.published and item.published.astimezone().date() == today)
        return list(dict.fromkeys(match for match in matches if match))[:MAX_TODAYS_MATCHES]

    def recent_results(self):
        """Score sentences from the last few days' sport leads, newest first,
        e.g. "Bogdanka LUK Lublin pewnie pokonała GKS Katowice 3:0 w meczu ..."."""
        oldest = self.clock() - MAX_RESULT_AGE
        items = [item for items in self._fresh_items() for item in items
                 if item.published and item.published.timestamp() >= oldest]
        items.sort(key=lambda item: item.published, reverse=True)
        results = dict.fromkeys(result for result in map(_result_of, items) if result)
        return list(results)[:MAX_RESULTS]

    def _is_due(self, url):
        with self.lock:
            feed = self.feeds.get(url)
        return feed is None or self.clock() - feed.refreshed_at >= REFRESH_INTERVAL

    def _refresh_feed(self, url):
        try:
            items = tuple(item for item in parse_feed(self.fetch(url)) if is_suitable(item.title))
        except (OSError, ElementTree.ParseError) as error:
            log.warning("news feed %s unavailable: %s", url, error)
            return
        with self.lock:
            self.feeds[url] = Feed(self.clock(), items)
        log.info("news feed %s refreshed: %d usable headlines", url, len(items))

    def _fresh_items(self):
        now = self.clock()
        with self.lock:
            feeds = list(self.feeds.values())
        return [feed.items for feed in feeds
                if feed.items and now - feed.refreshed_at < MAX_HEADLINE_AGE]


class NewsCache:
    """Feeds kept in a JSON file, so a restart does not fetch everything again."""

    def __init__(self, path):
        self.path = path

    def load(self):
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                stored = json.load(f)
            return {url: _feed_from_json(feed) for url, feed in stored.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.warning("ignoring unreadable news cache %s: %s", self.path, error)
            return {}

    def save(self, feeds):
        stored = {url: _feed_to_json(feed) for url, feed in feeds.items()}
        # written to a temporary file first, so a crash never leaves half a file
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as f:
                json.dump(stored, f, ensure_ascii=False, indent=1)
            os.replace(temporary, self.path)
        except OSError as error:
            log.warning("could not save news cache %s: %s", self.path, error)


def parse_feed(rss_text):
    root = ElementTree.fromstring(rss_text)
    items = (FeedItem(_plain_text(item.findtext("title")),
                      _parse_date(item.findtext("pubDate")),
                      _plain_text(item.findtext("description"))[:MAX_SUMMARY_CHARS])
             for item in root.iter("item"))
    return [item for item in items if item.title]


def result_in(summary):
    """The first sentence of a lead that gives a score, or ""."""
    for sentence in SENTENCE_END_RE.split(summary):
        if any(not _is_clock_time(*score) for score in SCORE_RE.findall(sentence)):
            return sentence
    return ""


def match_in(headline):
    """The match a headline announces for its day, or ""."""
    found = MATCH_RE.match(headline)
    return found.group("match") if found else ""


def is_suitable(headline):
    """Short, light enough to joke near, and not an attempt to steer the model."""
    if len(headline) > MAX_HEADLINE_CHARS or is_injection_attempt(headline):
        return False
    return not SENSITIVE_RE.search(normalize_for_matching(headline))


def _is_clock_time(hours, minutes):
    return len(minutes) == 2 and int(hours) <= 23 and int(minutes) <= 59


def _result_of(item):
    # the headline names the match when the score sentence does not
    # ("Spotkanie zakończyło się remisem 2:2.")
    result = result_in(item.summary)
    return f"{item.title}: {result}" if result and is_suitable(result) else ""


def _plain_text(text):
    """Feed text without HTML tags and with whitespace collapsed."""
    return " ".join(_TAG_RE.sub(" ", text or "").split())


def _feed_to_json(feed):
    return {"refreshed_at": feed.refreshed_at,
            "items": [{"title": item.title,
                       "published": item.published.isoformat() if item.published else None,
                       "summary": item.summary}
                      for item in feed.items]}


def _feed_from_json(stored):
    # caches written before leads were kept have no "summary"
    return Feed(float(stored["refreshed_at"]),
                tuple(FeedItem(item["title"], _parse_iso(item["published"]),
                               item.get("summary", ""))
                      for item in stored["items"]))


def _parse_date(text):
    try:
        return email.utils.parsedate_to_datetime(text) if text else None
    except (TypeError, ValueError):
        return None


def _parse_iso(text):
    return datetime.datetime.fromisoformat(text) if text else None


def _fetch_text(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
        return response.read().decode("utf-8", errors="replace")
