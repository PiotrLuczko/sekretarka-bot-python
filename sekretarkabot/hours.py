"""Daily hour ranges from channels.conf, e.g. engage_active 8-23 or 22-6 (overnight)."""
import datetime
import re
import zoneinfo

HOUR_RANGE_RE = re.compile(r"^(\d{1,2})-(\d{1,2})$")
HOURS_PER_DAY = 24
# the channels are Polish; the bot's host may be set to another zone (rpi-irc
# runs on Europe/London, which started the "evening" an hour late)
CHANNEL_TIMEZONE = zoneinfo.ZoneInfo("Europe/Warsaw")


def hour_at(timestamp):
    """The hour of the day on the channels' clock at timestamp."""
    return datetime.datetime.fromtimestamp(timestamp, CHANNEL_TIMEZONE).hour


def parse_hours(text):
    """(start, end) for "START-END", or None for anything else."""
    found = HOUR_RANGE_RE.match(text.strip())
    if not found:
        return None
    start, end = int(found.group(1)), int(found.group(2))
    if start >= HOURS_PER_DAY or end >= HOURS_PER_DAY:
        return None
    return start, end


def is_within(hour, hours):
    """True when hour falls in hours = (start, end), end exclusive; a start
    after the end wraps past midnight."""
    start, end = hours
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end
