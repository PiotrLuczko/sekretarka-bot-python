"""League schedules and scores from the leagues' own sites, so the bot can say
which matches are on and how they ended instead of the model guessing.

The sport RSS feeds (news.py) only announce a match on its day, without the
kick-off, and give a score only in some leads; the league sites list the whole
round with dates, times and results."""
import dataclasses
import datetime
import enum
import html
import json
import logging
import re
import threading
import time
import urllib.request
import zoneinfo

from .text import normalize_for_matching

log = logging.getLogger("sekretarkabot.fixtures")

REFRESH_INTERVAL = 3600             # seconds; scores of a finished match show up within an hour
FETCH_TIMEOUT = 15                  # seconds
SCHEDULE_DAYS = 7                   # "kiedy gra Legia?" looks a week ahead
# A match is taken as being played for this long after kick-off: a football
# match with half-time takes about 2 h, five sets of volleyball up to 2.5 h.
MATCH_DURATION = datetime.timedelta(hours=2, minutes=30)
MAX_RESULT_AGE = 3 * 24 * 3600      # seconds; "what was the score" means a recent match
MAX_SCHEDULE_LINES = 12             # short enough for a prompt
MAX_RESULT_LINES = 8
LEAGUE_TIMEZONE = zoneinfo.ZoneInfo("Europe/Warsaw")
USER_AGENT = "Mozilla/5.0 (compatible; SekretarkaBot)"
HALF_YEAR_DAYS = 183

WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
MONTHS = {"sty": 1, "lut": 2, "mar": 3, "kwi": 4, "maj": 5, "cze": 6,
          "lip": 7, "sie": 8, "wrz": 9, "paz": 10, "lis": 11, "gru": 12}


class Status(enum.Enum):
    PLANNED = "planned"
    LIVE = "live"
    FINISHED = "finished"


@dataclasses.dataclass(frozen=True)
class Fixture:
    competition: str
    home: str
    away: str
    kickoff: datetime.datetime      # timezone-aware
    status: Status
    score: str = ""                 # "3:1", sets in volleyball; "" before kick-off

    @property
    def pairing(self):
        return f"{self.home} - {self.away}"

    def describe_planned(self):
        """"Tauron Liga, niedziela 1.11, 15:00: Jastrzębie Barkom - ChKS Chełm (trwa)"."""
        kickoff = self.kickoff.astimezone(LEAGUE_TIMEZONE)
        line = f"{self.competition}, {_day_of(kickoff)}, {kickoff:%H:%M}: {self.pairing}"
        # no live score: fetched up to REFRESH_INTERVAL ago, it would be stale
        return f"{line} (trwa)" if self.status is Status.LIVE else line

    def describe_result(self):
        """"Ekstraklasa, sobota 31.10: Lech Poznań - Wisła Kraków 3:1"."""
        kickoff = self.kickoff.astimezone(LEAGUE_TIMEZONE)
        return f"{self.competition}, {_day_of(kickoff)}: {self.pairing} {self.score}"


@dataclasses.dataclass(frozen=True)
class FixtureSource:
    """A league page and the parser that reads its fixtures: parse(page, competition, now)."""
    competition: str
    url: str
    parse: object


class Fixtures:
    def __init__(self, sources, fetch=None, clock=time.time):
        self.sources = list(sources)
        self.fetch = fetch or _fetch_text
        self.clock = clock
        self.lock = threading.Lock()
        self.by_source = {}             # url -> (refreshed_at, fixtures)

    def refresh(self):
        """Fetch the pages not fetched for REFRESH_INTERVAL; a page that fails
        keeps its fixtures until the next successful fetch."""
        for source in self.sources:
            if self._is_due(source):
                self._refresh_source(source)

    def schedule(self):
        """Matches being played and those to come within SCHEDULE_DAYS, live ones
        first, then by kick-off."""
        now = self.now()
        until = now + datetime.timedelta(days=SCHEDULE_DAYS)
        upcoming = [seen for seen in (_as_seen_at(fixture, now) for fixture in self._all())
                    if seen.status is Status.LIVE
                    or (seen.status is Status.PLANNED and seen.kickoff <= until)]
        upcoming.sort(key=lambda fixture: (fixture.status is not Status.LIVE, fixture.kickoff))
        return upcoming

    def results(self):
        """Matches finished within MAX_RESULT_AGE, newest first."""
        oldest = self.now() - datetime.timedelta(seconds=MAX_RESULT_AGE)
        finished = [fixture for fixture in self._all()
                    if fixture.status is Status.FINISHED and fixture.kickoff >= oldest]
        finished.sort(key=lambda fixture: fixture.kickoff, reverse=True)
        return finished

    def now(self):
        return datetime.datetime.fromtimestamp(self.clock(), LEAGUE_TIMEZONE)

    def _all(self):
        with self.lock:
            return [fixture for _, fixtures in self.by_source.values() for fixture in fixtures]

    def _is_due(self, source):
        with self.lock:
            refreshed_at, _ = self.by_source.get(source.url, (None, ()))
        return refreshed_at is None or self.clock() - refreshed_at >= REFRESH_INTERVAL

    def _refresh_source(self, source):
        try:
            fixtures = source.parse(self.fetch(source.url), source.competition, self.now())
        except (OSError, ValueError) as error:
            log.warning("fixtures %s unavailable: %s", source.url, error)
            return
        with self.lock:
            self.by_source[source.url] = (self.clock(), tuple(fixtures))
        log.debug("fixtures %s refreshed: %d matches", source.url, len(fixtures))


def _as_seen_at(fixture, now):
    """The fixture as it most likely stands now. A page can lag behind: 90minut.pl
    shows a match being played like one not started, and a page that stopped
    answering keeps a match "live" for good. Within MATCH_DURATION of kick-off
    an unfinished match is being played; after it, it is over (FINISHED, no score)."""
    if fixture.status is Status.FINISHED or fixture.kickoff > now:
        return fixture
    status = Status.LIVE if now - fixture.kickoff <= MATCH_DURATION else Status.FINISHED
    return dataclasses.replace(fixture, status=status)


def schedule_lines(fixtures, announced_matches, question=""):
    """Lines for the prompt: the league schedule (matches of a team the question
    names first), then RSS announcements of today's matches in leagues it does
    not cover (a match is listed once)."""
    fixtures = about_first(fixtures, question)
    lines = [fixture.describe_planned() for fixture in fixtures]
    pairings = [normalize_for_matching(fixture.pairing) for fixture in fixtures]
    lines += [match for match in announced_matches
              if not any(pairing in normalize_for_matching(match) for pairing in pairings)]
    return lines[:MAX_SCHEDULE_LINES]


def result_lines(fixtures, reported_results, question=""):
    """Lines for the prompt: league results (of a team the question names first),
    then scores from news leads."""
    lines = [fixture.describe_result() for fixture in about_first(fixtures, question)]
    return (lines + list(reported_results))[:MAX_RESULT_LINES]


def about_first(fixtures, question):
    """The fixtures of a team the question names, then the rest, each group in
    its order. Polish declines team names ("gra Wisła", "wynik Wisły"), so words
    are compared by their first TEAM_STEM_LENGTH letters."""
    asked = _stems(question)
    named = [fixture for fixture in fixtures if asked & _stems(fixture.pairing)]
    return named + [fixture for fixture in fixtures if fixture not in named]


TEAM_STEM_LENGTH = 4    # "wisl" for Wisła/Wisły/Wiśle
MIN_TEAM_WORD = 3       # keeps "ŁKS", "GKS"; leaves out "na", "w", "KS" alone


def _stems(text):
    return {word[:TEAM_STEM_LENGTH] for word in re.findall(r"\w+", normalize_for_matching(text))
            if len(word) >= MIN_TEAM_WORD}


# ---------- PLS sites (Tauron Liga): server-rendered game boxes ----------

_PLS_BOX_RE = re.compile(r'<div class="gamesbox-content [^"]*?\b(planned|live|complete)\b')
_PLS_TEAM_RE = re.compile(r'<div class="name notranslate">\s*([^<]+?)\s*</div>')
_PLS_DATE_RE = re.compile(r'class="date-a">\s*[^,<]+,\s*(\d{1,2})\s+(\w+),\s*(\d{1,2}):(\d{2})')
_PLS_SETS_RE = re.compile(r'data-synced-games-content="sets(?:TeamA|TeamB)"[^>]*>\s*(\d+)\s*<')
_PLS_STATUSES = {"planned": Status.PLANNED, "live": Status.LIVE, "complete": Status.FINISHED}


def parse_pls_games(page, competition, now):
    """Game boxes of a PLS games page (plusliga.pl, tauronliga.pl). The page
    gives "Niedziela, 1 lis, 15:00" without a year: the nearest one to now is meant."""
    starts = [found.start() for found in _PLS_BOX_RE.finditer(page)] + [len(page)]
    fixtures = []
    for start, end in zip(starts, starts[1:]):
        fixture = _pls_fixture(page[start:end], competition, now)
        if fixture:
            fixtures.append(fixture)
    return fixtures


def _pls_fixture(box, competition, now):
    teams = _PLS_TEAM_RE.findall(box)[:2]
    date = _PLS_DATE_RE.search(box)
    month = MONTHS.get(normalize_for_matching(date.group(2))[:3]) if date else None
    if len(teams) < 2 or not month:
        return None
    status = _PLS_STATUSES[_PLS_BOX_RE.match(box).group(1)]
    day, hour, minute = int(date.group(1)), int(date.group(3)), int(date.group(4))
    sets = _PLS_SETS_RE.findall(box)[:2]
    score = ":".join(sets) if status is not Status.PLANNED and len(sets) == 2 else ""
    return Fixture(competition, html.unescape(teams[0]), html.unescape(teams[1]),
                   _nearest_kickoff(now, month, day, hour, minute), status, score)


def _nearest_kickoff(now, month, day, hour, minute):
    candidates = (datetime.datetime(now.year + shift, month, day, hour, minute, tzinfo=LEAGUE_TIMEZONE)
                  for shift in (-1, 0, 1))
    return min(candidates, key=lambda kickoff: abs(kickoff - now))


# ---------- 90minut.pl: one table row per match, the whole season on one page ----------

_NINETY_ROW_RE = re.compile(r'<tr align="left">(.*?)</tr>', re.DOTALL)
_NINETY_CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
_NINETY_SCORE_RE = re.compile(r"(\d+)-(\d+)")
_NINETY_DATE_RE = re.compile(r"(\d{1,2})\s+(\w+),\s*(\d{1,2}):(\d{2})")
_NINETY_TEAMS_CELLS = 4                 # home, score or "-", away, date


def parse_ninety_minutes(page, competition, now):
    """Matches of a 90minut.pl league page: "Lechia Gdańsk | 3-2 | Unia Skierniewice |
    31 października, 15:30". A score means the match is over; a match being
    played shows "-" like one not yet started, so it is never LIVE."""
    fixtures = (_ninety_fixture(row, competition, now) for row in _NINETY_ROW_RE.findall(page))
    return [fixture for fixture in fixtures if fixture]


def _ninety_fixture(row, competition, now):
    cells = [_plain(cell) for cell in _NINETY_CELL_RE.findall(row)]
    if len(cells) != _NINETY_TEAMS_CELLS:
        return None
    home, result, away, date = cells
    found = _NINETY_DATE_RE.search(date)
    month = MONTHS.get(normalize_for_matching(found.group(2))[:3]) if found else None
    if not (home and away and month):
        return None
    kickoff = _nearest_kickoff(now, month, int(found.group(1)), int(found.group(3)), int(found.group(4)))
    score = _NINETY_SCORE_RE.fullmatch(result)
    if score:
        return Fixture(competition, home, away, kickoff, Status.FINISHED, f"{score.group(1)}:{score.group(2)}")
    return Fixture(competition, home, away, kickoff, Status.PLANNED)


def _plain(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


# ---------- ekstraklasa.org: match objects in the page's embedded data ----------

_EKSTRAKLASA_MATCH_START = '{"matchId":'
_EKSTRAKLASA_STATUSES = {"fixture": Status.PLANNED, "live": Status.LIVE, "played": Status.FINISHED}


def parse_ekstraklasa(page, competition, now):
    """Matches of ekstraklasa.org/terminarz; the page embeds them as escaped
    JSON objects, some of them more than once. Dates there are full, so now is unused."""
    data = page.replace('\\"', '"')
    decoder = json.JSONDecoder()
    matches = {}
    start = data.find(_EKSTRAKLASA_MATCH_START)
    while start != -1:
        try:
            match, end = decoder.raw_decode(data, start)
        except ValueError:
            end = start + len(_EKSTRAKLASA_MATCH_START)
        else:
            matches.setdefault(match.get("matchId"), match)
        start = data.find(_EKSTRAKLASA_MATCH_START, end)
    fixtures = (_ekstraklasa_fixture(match, competition) for match in matches.values())
    return [fixture for fixture in fixtures if fixture]


def _ekstraklasa_fixture(match, competition):
    status = _EKSTRAKLASA_STATUSES.get(match.get("status"))
    try:
        home, away = match["homeTeam"]["name"], match["awayTeam"]["name"]
        kickoff = datetime.datetime.fromisoformat(match["matchDatetime"])
    except (KeyError, TypeError, ValueError):
        return None
    if not status or match.get("postponed") or kickoff.tzinfo is None:
        return None
    score = f"{match.get('homeScore')}:{match.get('awayScore')}" if status is not Status.PLANNED else ""
    return Fixture(competition, home, away, kickoff, status, score)


DEFAULT_SOURCES = (
    FixtureSource("Tauron Liga", "https://www.tauronliga.pl/games.html", parse_pls_games),
    FixtureSource("Tauron Liga kobiet", "https://www.tauronligakobiet.pl/games.html", parse_pls_games),
    FixtureSource("Ekstraklasa", "https://www.ekstraklasa.org/terminarz", parse_ekstraklasa),
    # 90minut.pl numbers its league pages per season: this one is I liga 2026/2027
    FixtureSource("Betclic 1. Liga", "http://www.90minut.pl/liga/1/liga14676.html", parse_ninety_minutes),
)


def today_in_words(now):
    """"niedziela 1.11", so the model does not mistake which day it is."""
    return _day_of(now.astimezone(LEAGUE_TIMEZONE))


def _day_of(moment):
    return f"{WEEKDAYS[moment.weekday()]} {moment.day}.{moment.month:02d}"


def _fetch_text(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
        # 90minut.pl is ISO-8859-2; read as UTF-8 its Polish letters would be lost
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")
