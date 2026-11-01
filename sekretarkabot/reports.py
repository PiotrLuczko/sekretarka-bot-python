"""Refused DM requests remembered for channel owners, who hear about them in
private once they show up on their channel."""
import dataclasses
import itertools
import threading

MAX_REPORTS = 50                # oldest are forgotten first; memory only, gone after a restart
MAX_EXCERPT_CHARS = 80
REPORT_INTRO = "Psst, mały donos z priv:"


@dataclasses.dataclass(frozen=True)
class Report:
    number: int
    nick: str
    offence: object             # safety.Offence; its value describes it in Polish
    excerpt: str


class MisbehaviourReports:
    def __init__(self, limit=MAX_REPORTS):
        self.limit = limit
        self.reports = []
        self.delivered = {}             # lower-case owner -> report numbers already told
        self.numbers = itertools.count()
        self.lock = threading.Lock()

    def record(self, nick, offence, text):
        excerpt = text if len(text) <= MAX_EXCERPT_CHARS else text[:MAX_EXCERPT_CHARS] + "…"
        with self.lock:
            self.reports.append(Report(next(self.numbers), nick, offence, excerpt))
            del self.reports[:-self.limit]

    def pending_for(self, owner):
        """Reports the owner has not heard yet, leaving out their own."""
        with self.lock:
            told = self.delivered.get(owner.lower(), set())
            return [report for report in self.reports
                    if report.number not in told and report.nick.lower() != owner.lower()]

    def mark_delivered(self, owner, reports):
        with self.lock:
            told = self.delivered.setdefault(owner.lower(), set())
            told.update(report.number for report in reports)


def report_message(reports):
    """One message for the owner: who, what kind of request, and the latest words."""
    by_nick = {}
    for report in reports:
        by_nick.setdefault(report.nick.lower(), []).append(report)
    summaries = []
    for nick_reports in by_nick.values():
        latest = nick_reports[-1]
        offences = dict.fromkeys(report.offence.value for report in nick_reports)
        summaries.append(f'{latest.nick}: {", ".join(offences)} (ostatnio: "{latest.excerpt}")')
    return f"{REPORT_INTRO} {'; '.join(summaries)}."
