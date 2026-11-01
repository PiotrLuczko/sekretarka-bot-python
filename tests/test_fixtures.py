import datetime
import json
import unittest

from sekretarkabot.fixtures import (LEAGUE_TIMEZONE, MATCH_DURATION, MAX_RESULT_AGE, REFRESH_INTERVAL,
                                    SCHEDULE_DAYS,
                                    Fixture, Fixtures, FixtureSource, Status, parse_ekstraklasa,
                                    parse_ninety_minutes, parse_pls_games, result_lines,
                                    schedule_lines)
from tests.fakes import FakeClock

NOW = datetime.datetime(2026, 11, 1, 12, 0, tzinfo=LEAGUE_TIMEZONE)
PLS_URL = "https://www.tauronliga.pl/games.html"


def pls_box(home, away, date, status="planned", sets=("···", "···")):
    """One game box as PLS sites render it (trimmed to the parts that are read)."""
    score = "".join(f'<span class="win" data-synced-games-content="sets{team}" '
                    f'data-synced-games-content-default="···">{value}</span>'
                    for team, value in zip(("TeamA", "TeamB"), sets))
    return (f'<div class="gamesbox-content gamesbox-content-spcup {status}" '
            f'data-synced-games-class="status" data-synced-games-class-list="planned,live,complete">'
            f'<div class="team"><div class="name notranslate">{home}</div></div>'
            f'<div class="score notranslate">{score}</div>'
            f'<div class="team"><div class="name notranslate">{away}</div></div>'
            f'<div class="gamesbox-panel"><div class="date"><div class="date-a">\n  {date}\n</div></div></div>'
            f'</div>')


def ekstraklasa_page(*matches):
    """The page embeds match objects as escaped JSON inside a script string."""
    escaped = json.dumps({"enrichedMatches": list(matches)}, ensure_ascii=False).replace('"', '\\"')
    return f'<script>self.__next_f.push([1,"{escaped}"])</script>'


def ekstraklasa_match(home, away, kickoff, status="fixture", home_score=0, away_score=0, match_id=None):
    return {"matchId": match_id or f"{home}-{away}", "status": status,
            "homeTeam": {"name": home, "code": home[:3].upper()},
            "awayTeam": {"name": away, "code": away[:3].upper()},
            "homeScore": home_score, "awayScore": away_score,
            "matchDatetime": kickoff, "postponed": False}


def at(day, hour, minute=0, month=11, year=2026):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=LEAGUE_TIMEZONE)


def fixture(home="Legia Warszawa", away="Lech Poznań", kickoff=NOW, status=Status.PLANNED, score=""):
    return Fixture("Ekstraklasa", home, away, kickoff, status, score)


class FixedPage:
    """The network boundary: serves a prepared page, or fails like a dead server."""

    def __init__(self, body):
        self.body = body
        self.requested = []

    def __call__(self, url):
        self.requested.append(url)
        if self.body is None:
            raise OSError("connection refused")
        return self.body


def create_fixtures(page, fixtures, clock):
    source = FixtureSource("Ekstraklasa", PLS_URL, lambda text, competition, now: fixtures)
    return Fixtures([source], fetch=page, clock=clock)


def clock_at(moment=NOW):
    clock = FakeClock()
    clock.now = moment.timestamp()
    return clock


class PlsParseTest(unittest.TestCase):
    def test_reads_teams_kickoff_and_status(self):
        page = pls_box("Jastrzębie Barkom", "Podziemia Kredowe ChKS Chełm", "Niedziela, 1 lis, 15:00")

        self.assertEqual(parse_pls_games(page, "Tauron Liga", NOW), [
            Fixture("Tauron Liga", "Jastrzębie Barkom", "Podziemia Kredowe ChKS Chełm",
                    at(1, 15), Status.PLANNED)])

    def test_finished_game_has_the_sets_as_score(self):
        page = pls_box("PGE GiEK SKRA Bełchatów", "Aluron CMC Warta Zawiercie",
                       "Sobota, 31 paź, 18:00", status="complete", sets=("0", "3"))

        [game] = parse_pls_games(page, "Tauron Liga", NOW)

        self.assertEqual((game.status, game.score, game.kickoff), (Status.FINISHED, "0:3", at(31, 18, month=10)))

    def test_date_without_a_year_is_the_nearest_one(self):
        page = pls_box("Stilon Gorzów", "ZAKSA Kędzierzyn-Koźle", "Sobota, 9 sty, 15:00")

        [game] = parse_pls_games(page, "Tauron Liga", NOW)

        self.assertEqual(game.kickoff, at(9, 15, month=1, year=2027))

    def test_box_without_a_date_is_skipped(self):
        page = pls_box("Stilon Gorzów", "ZAKSA Kędzierzyn-Koźle", "Termin do ustalenia")

        self.assertEqual(parse_pls_games(page, "Tauron Liga", NOW), [])


def ninety_row(home, result, away, date):
    """One match row as 90minut.pl renders it; a played match has a linked, bold score."""
    if result != "-":
        result, home, away = (f'<a href="/mecz.php?id_mecz=1" class="main"><b>{result}</b></a>',
                              f"<b> {home} </b>", f"<b> {away} </b>")
    return (f'<tr align="left"><td nowrap valign="top" width="180">  {home}  </td>'
            f'<td nowrap valign="top" align="center" width="50">{result}</td>'
            f'<td nowrap valign="top" width="180">  {away}  </td>'
            f'<td valign="top" nowrap align="left" width="190">{date}</td></tr>')


class NinetyMinutesParseTest(unittest.TestCase):
    def test_reads_planned_and_played_matches(self):
        page = (ninety_row("Lechia Gdańsk", "3-2", "Unia Skierniewice", "31 października, 15:30 (2253)")
                + '<tr><td colspan="4">Vladislav Blănu&#539;ă 24, 69 - Bartosz Bida 4</td></tr>'
                + ninety_row("ŁKS Łódź", "-", "Polonia Warszawa", "2 listopada, 20:30"))

        self.assertEqual(parse_ninety_minutes(page, "Betclic 1. Liga", NOW), [
            Fixture("Betclic 1. Liga", "Lechia Gdańsk", "Unia Skierniewice", at(31, 15, 30, month=10),
                    Status.FINISHED, "3:2"),
            Fixture("Betclic 1. Liga", "ŁKS Łódź", "Polonia Warszawa", at(2, 20, 30), Status.PLANNED)])

    def test_match_without_a_kickoff_time_is_skipped(self):
        page = ninety_row("Arka Gdynia", "-", "Podbeskidzie Bielsko-Biała", "termin do ustalenia")

        self.assertEqual(parse_ninety_minutes(page, "Betclic 1. Liga", NOW), [])


class EkstraklasaParseTest(unittest.TestCase):
    def test_reads_planned_and_played_matches(self):
        page = ekstraklasa_page(
            ekstraklasa_match("Lech Poznań", "Wisła Kraków", "2026-10-31T17:30:00+01:00",
                              status="played", home_score=3, away_score=1),
            ekstraklasa_match("Zagłębie Lubin", "Korona Kielce", "2026-11-02T18:00:00+01:00"))

        self.assertEqual(parse_ekstraklasa(page, "Ekstraklasa", NOW), [
            Fixture("Ekstraklasa", "Lech Poznań", "Wisła Kraków", at(31, 17, 30, month=10),
                    Status.FINISHED, "3:1"),
            Fixture("Ekstraklasa", "Zagłębie Lubin", "Korona Kielce", at(2, 18), Status.PLANNED)])

    def test_match_embedded_twice_is_read_once(self):
        match = ekstraklasa_match("Zagłębie Lubin", "Korona Kielce", "2026-11-02T18:00:00+01:00")

        self.assertEqual(len(parse_ekstraklasa(ekstraklasa_page(match, match), "Ekstraklasa", NOW)), 1)

    def test_postponed_and_unknown_status_matches_are_skipped(self):
        postponed = {**ekstraklasa_match("Radomiak Radom", "Śląsk Wrocław", "2026-11-02T18:00:00+01:00"),
                     "postponed": True}
        cancelled = ekstraklasa_match("Raków Częstochowa", "Pogoń Szczecin", "2026-11-02T20:30:00+01:00",
                                      status="cancelled")

        self.assertEqual(parse_ekstraklasa(ekstraklasa_page(postponed, cancelled), "Ekstraklasa", NOW), [])


class ScheduleTest(unittest.TestCase):
    def test_lists_live_matches_first_then_upcoming_by_kickoff(self):
        later = fixture(home="Raków Częstochowa", kickoff=NOW + datetime.timedelta(days=2))
        sooner = fixture(home="Zagłębie Lubin", kickoff=NOW + datetime.timedelta(hours=3))
        live = fixture(home="Jastrzębie Barkom", kickoff=NOW - datetime.timedelta(hours=1), status=Status.LIVE)
        fixtures = create_fixtures(FixedPage(""), [later, sooner, live], clock_at())

        fixtures.refresh()

        self.assertEqual(fixtures.schedule(), [live, sooner, later])

    def test_started_match_without_a_score_is_being_played(self):
        started = fixture(kickoff=NOW - datetime.timedelta(minutes=40))
        fixtures = create_fixtures(FixedPage(""), [started], clock_at())

        fixtures.refresh()

        self.assertEqual([seen.status for seen in fixtures.schedule()], [Status.LIVE])

    def test_live_match_from_a_stale_page_ends_after_its_duration(self):
        stuck = fixture(kickoff=NOW - MATCH_DURATION - datetime.timedelta(minutes=1), status=Status.LIVE)
        fixtures = create_fixtures(FixedPage(""), [stuck], clock_at())

        fixtures.refresh()

        self.assertEqual(fixtures.schedule(), [])

    def test_leaves_out_past_and_far_away_matches(self):
        past = fixture(kickoff=NOW - datetime.timedelta(hours=3))
        far = fixture(kickoff=NOW + datetime.timedelta(days=SCHEDULE_DAYS + 1))
        fixtures = create_fixtures(FixedPage(""), [past, far], clock_at())

        fixtures.refresh()

        self.assertEqual(fixtures.schedule(), [])

    def test_announcements_add_matches_from_other_leagues_once(self):
        legia = fixture()
        announced = ["Ekstraklasa: LEGIA Warszawa - Lech Poznań", "Tauron 1. Liga: Sparta - Fort"]

        self.assertEqual(schedule_lines([legia], announced),
                         [legia.describe_planned(), "Tauron 1. Liga: Sparta - Fort"])

    def test_matches_of_the_team_asked_about_come_first(self):
        others = [fixture(home=f"Drużyna {number}", away="Rywal") for number in range(15)]
        wisla = fixture(home="Arka Gdynia", away="Wisła Kraków")

        lines = schedule_lines(others + [wisla], [], question="o której gra Wisła?")

        self.assertEqual(lines[0], wisla.describe_planned())

    def test_team_with_a_short_name_is_found_too(self):
        others = [fixture(home=f"Drużyna {number}", away="Rywal") for number in range(15)]
        lks = fixture(home="ŁKS Łódź", away="Polonia Warszawa")

        lines = schedule_lines(others + [lks], [], question="kiedy gra ŁKS?")

        self.assertEqual(lines[0], lks.describe_planned())

    def test_live_match_is_described_without_its_stale_score(self):
        live = fixture(kickoff=at(1, 15), status=Status.LIVE, score="1:0")

        self.assertEqual(live.describe_planned(),
                         "Ekstraklasa, niedziela 1.11, 15:00: Legia Warszawa - Lech Poznań (trwa)")


class ResultsTest(unittest.TestCase):
    def test_lists_recent_results_newest_first(self):
        older = fixture(home="Cracovia", kickoff=NOW - datetime.timedelta(days=2),
                        status=Status.FINISHED, score="1:2")
        newer = fixture(kickoff=NOW - datetime.timedelta(hours=3), status=Status.FINISHED, score="3:1")
        fixtures = create_fixtures(FixedPage(""), [older, newer], clock_at())

        fixtures.refresh()

        self.assertEqual(fixtures.results(), [newer, older])

    def test_leaves_out_old_results(self):
        old = fixture(kickoff=NOW - datetime.timedelta(seconds=MAX_RESULT_AGE + 1),
                      status=Status.FINISHED, score="0:0")
        fixtures = create_fixtures(FixedPage(""), [old], clock_at())

        fixtures.refresh()

        self.assertEqual(fixtures.results(), [])

    def test_results_of_the_team_asked_about_come_first_in_any_case(self):
        lech = fixture(home="Lech Poznań", away="Wisła Kraków", status=Status.FINISHED, score="3:1")
        other = fixture(home="Cracovia", away="Motor Lublin", status=Status.FINISHED, score="1:2")

        lines = result_lines([other, lech], [], question="jaki był wynik Wisły?")

        self.assertEqual(lines, [lech.describe_result(), other.describe_result()])

    def test_result_names_the_day_and_score(self):
        played = fixture(home="Lech Poznań", away="Wisła Kraków", kickoff=at(31, 17, 30, month=10),
                         status=Status.FINISHED, score="3:1")

        self.assertEqual(played.describe_result(), "Ekstraklasa, sobota 31.10: Lech Poznań - Wisła Kraków 3:1")


class RefreshTest(unittest.TestCase):
    def test_page_is_not_fetched_again_before_the_interval(self):
        page = FixedPage("")
        clock = clock_at()
        fixtures = create_fixtures(page, [], clock)
        fixtures.refresh()
        clock.advance(REFRESH_INTERVAL - 1)

        fixtures.refresh()

        self.assertEqual(page.requested, [PLS_URL])

    def test_failed_fetch_keeps_previous_fixtures(self):
        page = FixedPage("")
        clock = clock_at()
        upcoming = fixture(kickoff=NOW + datetime.timedelta(hours=5))
        fixtures = create_fixtures(page, [upcoming], clock)
        fixtures.refresh()
        page.body = None
        clock.advance(REFRESH_INTERVAL)

        fixtures.refresh()

        self.assertEqual(fixtures.schedule(), [upcoming])


if __name__ == "__main__":
    unittest.main()
