import logging
import random
import re
import threading
import time

from .activity import ChannelActivity
from .ai import ALL_PROMPTS, LlamaCppBackend, OpenRouterBackend
from .config import (INVITED_CHANNELS_FILE, NEWS_CACHE_FILE, default_channel, default_stores,
                     load_ai_conf, load_api_keys, load_bot_conf, load_channel_config)
from .fixtures import DEFAULT_SOURCES, Fixtures
from .genders import Gender, GenderBook, declared_gender
from .match_reminders import MatchReminders
from .memory import ConversationMemory
from .minors import KnownMinors
from .follow_ups import FOLLOW_UP_WINDOW, OpenConversations, addressee_of
from .hours import hour_at, is_within
from .intents import is_bare_reaction, speaks_of_the_bot
from .invites import InvitedChannels
from .irc_client import (MAX_MESSAGE_BYTES, IRCClient, split_multiline,
                         strip_irc_codes)
from .mentions import MentionDetector
from .news import News, NewsCache
from .responder import NO_TOPIC, ChannelTopic, Prompting, ReplyChances, Responder, unanswered_lines
from .reports import MisbehaviourReports, report_message
from .touchy_topics import TouchyTopic, touchy_topics_in_lines
from .safety import (SELFHARM_REPLY, ReplyGuard, SlidingWindowLimiter,
                     declares_minor_age, mentions_self_harm, offences_in,
                     refusal_for)

log = logging.getLogger("sekretarkabot")
# a separate logger, so the conversation transcript can be filtered or routed on its own
transcript = logging.getLogger("sekretarkabot.transcript")

# Behavior tuning
# Flood guard: a burst cap rather than a fixed gap, because in a lively back-and-forth
# people answer the bot within seconds of its reply and must not be ignored for it
REPLY_BURST_LIMIT = 4           # model answers to the same person in a conv...
REPLY_BURST_WINDOW = 30         # ...within this many seconds
CANNED_REPLY_GAP_SECONDS = 15   # min time between canned answers (refusals) to the same person
# a name opening a reply, "Kato, " or "Pepsi - "; three letters at least, so
# "No, " or "Ok, " are not taken for one
VOCATIVE_RE = re.compile(r"^\s*(\w{3,})\s*(?:,|\s-)\s+")
LINES_ANSWERED_LOGGED = 5      # of the lines a reply follows, how many the log quotes
# min time between unsolicited channel messages (butting in): at 3 minutes the
# bot butted in four times in 22 minutes on one evening
CHAN_COOLDOWN_SECONDS = 15 * 60
# the lines checked for a tragedy before butting in: a thread often ends on a
# neutral "no" or "straszne" after the line that names it
BUTT_IN_LOOKBACK = 4
# the model cannot open a link, so it made up what a YouTube one was about
BARE_LINK_RE = re.compile(r"^\s*\S*https?://\S+\s*$")
DEFAULT_CONTEXT_MSGS = 50       # overridden by ai.conf context_messages
MAX_BUFFERED_CHARS = 450
MAX_LINES = 4
HEALTH_INTERVAL = 60            # seconds
NEWS_CHECK_INTERVAL = 300       # seconds; News and Fixtures decide which sources are due
TICK_INTERVAL = 60              # seconds between engage checks
MINUTE = 60
HOUR = 3600
TIMER_RESOLUTION = 5            # seconds
# openers revive a quiet channel; one sent while people talk cuts in on them
# (kato_starszy asked about cycling in the middle of a talk about a crowbar)
ENGAGE_QUIET_SECONDS = 10 * 60
MAX_WHOIS_PER_ENGAGE = 5        # candidates checked before giving up on an opener
RECONNECT_DELAY = 140           # seconds; lets the server drop our old session first
SERVICES_RE = re.compile(r"(nickserv|chanserv|memoserv|hostserv|botserv)", re.I)
AWAY_MESSAGE = "Ten bot został stworzony przez Merovingian"  # shown in /whois and to anyone messaging the bot
DM_PREFIX = "dm:"
# The inviter's nick opens the line: "na zaproszenie Merovingian" left a
# foreign nick undeclined where Polish needs a genitive.
INVITE_GREETING = ("{inviter}: dzięki za zaproszenie! Dzień dobry wszystkim - "
                   "wołajcie mnie po imieniu, gdy będę potrzebna.")
INVITES_FULL_NOTICE = "Wybacz, mam już pełen kalendarz kanałów - więcej nie przyjmę."
CHANNEL_PREFIXES = ("#", "&")


class Bot:
    def __init__(self, channels=None, ai_conf=None, api_keys=None,
                 bot_conf=None, backends=None, invited=None, news=None, fixtures=None,
                 stores=None):
        self.channels = channels if channels is not None else load_channel_config()
        self.ai_conf = ai_conf if ai_conf is not None else load_ai_conf()
        keys = api_keys if api_keys is not None else load_api_keys()
        self.bot_conf = bot_conf if bot_conf is not None else load_bot_conf()
        self.backends = backends if backends is not None else self._create_backends(keys)
        self.ignored_nicks = set(self.bot_conf.get("ignore", []))
        self.invited = invited if invited is not None else InvitedChannels(
            INVITED_CHANNELS_FILE, self.bot_conf.get("max_invited_channels", 10))
        self.pending_greetings = {}         # invited chan -> nick who invited us
        self.reports = MisbehaviourReports()
        self.news = news if news is not None else News(
            self.ai_conf["news_feeds"], self.ai_conf["news_chance"], NewsCache(NEWS_CACHE_FILE))
        self.fixtures = fixtures if fixtures is not None else Fixtures(DEFAULT_SOURCES)
        stores = stores if stores is not None else default_stores()
        self.genders = GenderBook(stores.genders)
        self.minors = KnownMinors(stores.minors)  # people who said they are under 18
        self.responder = Responder(
            ReplyGuard(protected_texts=ALL_PROMPTS, secrets=self._secrets(keys)),
            SlidingWindowLimiter(self.ai_conf["max_calls_per_minute"], MINUTE),
            self.news,
            self.fixtures,
            self.genders,
        )
        self.match_reminders = MatchReminders()
        self.replies_per_nick = SlidingWindowLimiter(
            self.ai_conf["max_replies_per_nick_per_hour"], HOUR)

        self.mentions = MentionDetector(self.bot_conf["nick"],
                                        self.bot_conf.get("nick_aliases", []))

        context_msgs = self.ai_conf.get("context_messages", DEFAULT_CONTEXT_MSGS)
        self.memory = ConversationMemory(context_msgs, self.is_channel, stores.conversations)
        self.activity = ChannelActivity()
        self.conversations = OpenConversations()
        self.reply_bursts = SlidingWindowLimiter(REPLY_BURST_LIMIT, REPLY_BURST_WINDOW)
        self.last_canned_reply_to = {}      # (conv, nick) -> ts
        self.last_chan_reply = {}           # chan -> ts
        self.last_engage = {}               # chan key -> ts
        self.pending = set()                # conv keys with an AI request in flight
        self.owed = {}                      # conv -> (target, cfg, nick) who wrote while it was
        self.lock = threading.RLock()
        for chan in self.invited.names():
            self._add_channel(chan)

        self.irc = IRCClient(
            server=self.bot_conf["server"],
            port=self.bot_conf["port"],
            nick=self.bot_conf["nick"],
            realname=self.bot_conf["realname"],
            username=self.bot_conf["username"],
            use_ssl=self.bot_conf["ssl"],
            server_password=self.bot_conf.get("server_password", ""),
            nickserv_password=self._nickserv_password(keys),
        )
        self.irc.on_message = self.on_message
        self.irc.on_ready = self.on_ready
        self.irc.on_join = self.on_join
        self.irc.on_part = self.on_part
        self.irc.on_quit = self.on_quit
        self.irc.on_nick = self.on_nick
        self.irc.on_names = self.on_names
        self.irc.on_invite = self.on_invite
        self.irc.on_kick = self.on_kick
        self.irc.on_join_failed = self.on_join_failed

    def _nickserv_password(self, keys):
        if keys.get("nickserv_password"):
            return keys["nickserv_password"]
        legacy = self.bot_conf.get("nickserv_password", "")
        if legacy:
            log.warning("nickserv_password belongs in api_keys.conf (gitignored), not in bot.conf")
        return legacy

    def _secrets(self, keys):
        """Values that must never appear on IRC, even if the model saw them somewhere."""
        return [value for value in [self.bot_conf.get("nickserv_password", ""),
                                    self.bot_conf.get("server_password", ""),
                                    *keys.values()] if value]

    def _create_backends(self, keys):
        # DMs always use the ai.conf default, so it is needed even when every
        # channel overrides it
        needed = {self.ai_conf["backend"]}
        needed |= {c["backend"] for c in self.channels.values() if c["backend"]}
        settings = {
            "temperature": self.ai_conf["temperature"],
            "max_tokens": self.ai_conf["max_tokens"],
        }
        backends = {}
        if "openrouter" in needed:
            backends["openrouter"] = OpenRouterBackend(
                api_key=keys.get("openrouter_api_key", ""),
                model=self.ai_conf["openrouter_model"],
                base_url=self.ai_conf["openrouter_url"],
                reasoning=self.ai_conf["openrouter_reasoning"],
                **settings,
            )
        if "llamacpp" in needed:
            backends["llamacpp"] = LlamaCppBackend(
                model=self.ai_conf["llamacpp_model"],
                base_url=self.ai_conf["llamacpp_url"],
                **settings,
            )
        return backends

    # ---------- helpers ----------

    def backend_for(self, cfg):
        name = cfg["backend"] or self.ai_conf["backend"]
        return self.backends.get(name)

    def send_lines(self, target, text):
        text = re.sub(r"\s+", " ", strip_irc_codes(text)).strip()
        if not text:
            return
        transcript.info("%s -> %s: %s", self.irc.nick, target, text)
        for line in split_multiline(text, MAX_MESSAGE_BYTES, MAX_LINES):
            self.irc.privmsg(target, line)

    def buffer_message(self, conv, nick, text):
        self.memory.add(conv, nick, strip_irc_codes(text)[:MAX_BUFFERED_CHARS])

    def buffer_reply(self, conv, text, history):
        """The bot's reply to history (the lines it was written for)."""
        answered = history[-1] if history else None
        self.memory.add_reply(conv, self.irc.nick, strip_irc_codes(text)[:MAX_BUFFERED_CHARS], answered)

    def get_context(self, conv):
        return self.memory.history(conv)

    def is_own_nick(self, nick):
        return nick.lower() == self.irc.nick.lower()

    @staticmethod
    def is_channel(conv):
        return conv.startswith(CHANNEL_PREFIXES)

    def _is_flooding(self, conv, nick):
        return not self.reply_bursts.allows((conv, nick.lower()))

    def _was_just_given_canned_reply(self, conv, nick):
        with self.lock:
            last = self.last_canned_reply_to.get((conv, nick.lower()), 0)
        return time.time() - last < CANNED_REPLY_GAP_SECONDS

    def _mark_replied(self, conv, nick):
        if nick:
            self.reply_bursts.record((conv, nick.lower()))
        if self.is_channel(conv):
            with self.lock:
                self.last_chan_reply[conv] = time.time()

    def _mark_canned_replied(self, conv, nick):
        with self.lock:
            self.last_canned_reply_to[(conv, nick.lower())] = time.time()
        self._mark_replied(conv, nick)

    def _talked_with(self, conv, nick):
        if self.is_channel(conv):
            self.conversations.talked_with(conv, nick)

    # ---------- event handlers ----------

    def on_ready(self):
        self.activity.forget_members()
        self.irc.send_raw(f"MODE {self.irc.nick} +B")
        self.irc.send_raw(f"AWAY :{AWAY_MESSAGE}")
        for _, cfg in self.channel_configs():
            self.irc.join(cfg["name"])
            log.info("Joined %s", cfg["name"])

    def on_join(self, nick, chan):
        if self.is_own_nick(nick):
            self._greet_inviter(chan)
        else:
            self.activity.joined(chan, nick)

    def on_names(self, chan, nicks):
        self.activity.listed(chan, [n for n in nicks if not self.is_own_nick(n)])

    # ---------- invitations ----------

    def on_invite(self, inviter, chan):
        if not self.bot_conf.get("accept_invites", True) or self._is_ignored(inviter):
            log.info("ignoring invite from %s to %s", inviter, chan)
            return
        if not self.is_channel(chan):
            return
        if chan.lower() not in self.channels:
            if not self.invited.has_room():
                log.warning("invite from %s to %s refused: invited channel limit reached",
                            inviter, chan)
                self.irc.notice(inviter, INVITES_FULL_NOTICE)
                return
            self.invited.add(chan)
            self._add_channel(chan)
            with self.lock:
                self.pending_greetings[chan.lower()] = inviter
        log.info("invited by %s to %s, joining", inviter, chan)
        self.irc.join(chan)

    def on_kick(self, chan, kicked, kicker):
        if not self.is_own_nick(kicked):
            self.activity.left(chan, kicked)
            return
        log.warning("kicked from %s by %s", chan, kicker)
        # an invited channel's operators have spoken; configured ones stay in
        # channels.conf and are rejoined on the next reconnect
        if self.invited.contains(chan):
            self._forget_channel(chan)

    def on_join_failed(self, chan, reason):
        log.warning("could not join %s: %s", chan, reason)
        if self.invited.contains(chan):
            self._forget_channel(chan)

    def _greet_inviter(self, chan):
        with self.lock:
            inviter = self.pending_greetings.pop(chan.lower(), "")
        if not inviter:
            return
        greeting = INVITE_GREETING.format(inviter=inviter)
        self.buffer_message(chan.lower(), self.irc.nick, greeting)
        self.send_lines(chan, greeting)

    def _add_channel(self, chan):
        with self.lock:
            self.channels[chan.lower()] = default_channel(chan)
            # like after a restart: no opener right after arriving
            self.last_engage[chan.lower()] = time.time()

    def _forget_channel(self, chan):
        log.info("forgetting invited channel %s", chan)
        self.invited.remove(chan)
        with self.lock:
            self.channels.pop(chan.lower(), None)
            self.pending_greetings.pop(chan.lower(), None)

    def channel_configs(self):
        """Snapshot of (key, config) pairs; invites change the channels from the IRC thread."""
        with self.lock:
            return list(self.channels.items())

    def on_part(self, nick, chan):
        self.activity.left(chan, nick)

    def on_quit(self, nick):
        self.activity.quit(nick)

    def on_nick(self, old_nick, new_nick):
        self.activity.renamed(old_nick, new_nick)
        self.conversations.renamed(old_nick, new_nick)
        self.genders.renamed(old_nick, new_nick)
        self.minors.renamed(old_nick, new_nick)

    def on_message(self, nick, target, text):
        if self.is_own_nick(nick) or self._is_ignored(nick):
            return
        self._note_minor(nick, text)
        self._note_gender(nick, text)

        if self.is_channel(target):
            self._handle_channel_message(nick, target, text)
        else:
            self._answer(f"{DM_PREFIX}{nick.lower()}", nick, self._dm_pseudo_cfg(), nick, text)

    def _is_ignored(self, nick):
        return bool(SERVICES_RE.fullmatch(nick)) or nick.lower() in self.ignored_nicks

    def _note_minor(self, nick, text):
        if not declares_minor_age(strip_irc_codes(text)):
            return
        log.info("%s said they are under 18; flirting disabled around them", nick)
        self.minors.add(nick)

    def _note_gender(self, nick, text):
        gender = declared_gender(strip_irc_codes(text))
        if gender is Gender.UNKNOWN or self.genders.of(nick) is gender:
            return
        log.info("%s said they are %s", nick, gender.name.lower())
        self.genders.remember(nick, gender)

    def is_toned_down(self, conv):
        """True when anyone in the current conversation window is a known minor."""
        return self.minors.includes_any(nick for nick, _ in self.memory.history(conv))

    def _dm_pseudo_cfg(self):
        # DMs always use the default backend and channel defaults otherwise;
        # engage settings are irrelevant
        return {**default_channel(""), "engage": False, "reply_chance": 0}

    # ---------- channel messages ----------

    def _handle_channel_message(self, nick, chan, text):
        cfg = self.channels.get(chan.lower())
        if not cfg:
            return
        conv = chan.lower()
        self.activity.spoke(conv, nick)
        self._report_to_owner(cfg, nick)

        if self.mentions.is_mentioned(text) or self._continues_conversation(conv, nick, text):
            self._answer(conv, chan, cfg, nick, text)
            return
        self.buffer_message(conv, nick, text)
        self._maybe_butt_in(conv, chan, cfg, nick, text)

    def _continues_conversation(self, conv, nick, text):
        """A line meant for the bot without its name: the bot was just talking
        with nick, nobody else is talking on the channel, and the line is not
        addressed to another member ("ola: ...") nor a mere reaction or remark
        about the bot (answering ":)" and "ten bot to dramat jest" read as pushy)."""
        if not self.conversations.is_talking_with(conv, nick):
            return False
        if is_bare_reaction(text) or speaks_of_the_bot(text):
            return False
        others = [speaker for speaker in self.activity.recent_speakers(conv, FOLLOW_UP_WINDOW)
                  if speaker.lower() != nick.lower()]
        if others:
            return False
        addressee = addressee_of(strip_irc_codes(text)).lower()
        return not any(addressee == member.lower() for member in self.activity.members_of(conv))

    def _report_to_owner(self, cfg, nick):
        """Tell the channel owner in private about refused DM requests, once
        they show up on their channel, so they are surely at the keyboard."""
        if not cfg["owner"] or nick.lower() != cfg["owner"].lower():
            return
        reports = self.reports.pending_for(nick)
        if not reports:
            return
        self.reports.mark_delivered(nick, reports)
        log.info("reporting %d refused DM request(s) to %s", len(reports), nick)
        self.send_lines(nick, report_message(reports))

    def _maybe_butt_in(self, conv, chan, cfg, nick, text):
        if not cfg["engage"] or cfg["reply_chance"] <= 0:
            return
        with self.lock:
            if time.time() - self.last_chan_reply.get(conv, 0) < CHAN_COOLDOWN_SECONDS:
                return
        if random.randint(0, 99) >= cfg["reply_chance"]:
            return
        reason = self._reason_to_stay_out(conv, text)
        if reason:
            log.info("not butting into conversation on %s after %s (%s): %s", chan, nick, reason, text)
            return
        # the line was not meant for the bot, so the transcript does not show it
        log.info("butting into conversation on %s after %s: %s", chan, nick, text)
        self._reply(conv, chan, cfg, addressed="")

    def _reason_to_stay_out(self, conv, text):
        """Why the bot keeps out of the running thread, or "" when it may join
        in: it joked about hair gel after a girl was nearly shot. Politics and
        religion are fine to follow others into."""
        if BARE_LINK_RE.match(strip_irc_codes(text)):
            return "a bare link"
        recent = unanswered_lines(self.get_context(conv), self.irc.nick)[-BUTT_IN_LOOKBACK:]
        if TouchyTopic.TRAGEDY in touchy_topics_in_lines(line for _, line in recent):
            return TouchyTopic.TRAGEDY.value
        return ""

    # ---------- messages addressed to the bot (nick mention or DM) ----------

    def _answer(self, conv, target, cfg, nick, text):
        clean = strip_irc_codes(text)
        self._log_incoming(conv, target, nick, clean)
        offences = offences_in(clean)
        if offences:
            self._refuse(conv, target, nick, clean, offences[0])
            return
        self.buffer_message(conv, nick, clean)
        if mentions_self_harm(clean):
            log.warning("self-harm mention from %s on %s", nick, conv)
            self._send_canned(conv, target, nick, SELFHARM_REPLY)
            return
        if self._is_flooding(conv, nick):
            log.info("message from %s on %s skipped (flood guard)", nick, conv)
            return
        self._reply(conv, target, cfg, addressed=nick)

    def _refuse(self, conv, target, nick, text, offence):
        log.warning("refused %s from %s on %s: %r", offence.name, nick, conv, text[:120])
        if not self.is_channel(conv):
            # what people try in private reaches the channel owners (reports.py)
            self.reports.record(nick, offence, text)
        # not buffered, so the request never reaches the model's context later
        self._send_canned(conv, target, nick, refusal_for(offence))

    def _log_incoming(self, conv, target, nick, text):
        # in a DM the reply target is the sender, but the message went to the bot
        recipient = target if self.is_channel(conv) else self.irc.nick
        transcript.info("%s -> %s: %s", nick, recipient, text)

    def _send_canned(self, conv, target, nick, reply):
        """Answer without the model, still rate-limited so it can't be used to flood."""
        if self._is_flooding(conv, nick) or self._was_just_given_canned_reply(conv, nick):
            return
        self._mark_canned_replied(conv, nick)
        self._talked_with(conv, nick)
        self.buffer_message(conv, self.irc.nick, reply)
        self.send_lines(target, f"{nick}: {reply}" if self.is_channel(conv) else reply)

    # ---------- AI reply ----------

    def _reply(self, conv, target, cfg, addressed):
        if addressed and not self.replies_per_nick.allows(addressed.lower()):
            log.warning("hourly reply limit reached for %s, not answering", addressed)
            return
        if not self.responder.has_budget():
            log.warning("model call budget exhausted, not answering on %s", conv)
            return
        backend = self._ready_backend(cfg, conv)
        if not backend:
            return
        if not self._claim(conv):
            if addressed:
                # answered once the reply being written is out, so a quick
                # second line is not lost; a later one replaces it
                log.info("%s wrote on %s while a reply was being written, answering next", addressed, conv)
                with self.lock:
                    self.owed[conv] = (target, cfg, addressed)
            return
        threading.Thread(
            target=self._run_ai_reply,
            args=(conv, target, backend, addressed, self._topic_of(cfg),
                  self._draw_match_reminder(conv, cfg, addressed),
                  ReplyChances(cheeky_chance_at(cfg, hour_at(time.time())),
                               cfg["joke_chance"])),
            daemon=True,
        ).start()

    def _addressed_line(self, conv, history, addressed, text):
        """text, prefixed with "nick: " on a channel where someone else spoke
        since the bot's last line: otherwise nobody can tell whom it answers.
        Only what is sent gets the prefix, the conversation memory does not."""
        if not addressed or not self.is_channel(conv) or text.lower().startswith(addressed.lower()):
            return text
        others = {nick.lower() for nick, _ in unanswered_lines(history, self.irc.nick)}
        if others - {addressed.lower()}:
            return f"{addressed}: {without_vocative(text, addressed)}"
        return text

    def _ready_backend(self, cfg, conv):
        backend = self.backend_for(cfg)
        if not backend:
            log.warning("no backend for conv %s", conv)
            return None
        if not backend.available:
            log.info("backend %s unavailable, skipping %s", backend.name, conv)
            return None
        return backend

    def _claim(self, conv):
        """Reserve conv for one in-flight AI request; False if one is running."""
        with self.lock:
            if conv in self.pending:
                return False
            self.pending.add(conv)
            return True

    def _release(self, conv):
        with self.lock:
            self.pending.discard(conv)
            owed = self.owed.pop(conv, None)
        if owed:
            target, cfg, nick = owed
            self._reply(conv, target, cfg, addressed=nick)

    @staticmethod
    def _topic_of(cfg):
        if not cfg["topic"]:
            return NO_TOPIC
        return ChannelTopic(cfg["topic"], cfg["topic_chance"])

    def _draw_match_reminder(self, conv, cfg, nick):
        """Today's match to ask the channel's match buddy about, now and then,
        counted as reminded of; else ""."""
        if not nick or nick.lower() != cfg["match_buddy"].lower():
            return ""
        if random.randint(0, 99) >= cfg["match_buddy_chance"]:
            return ""
        due = self.match_reminders.due_matches(conv, self.news.todays_matches())
        if not due:
            return ""
        match = random.choice(due)
        self.match_reminders.reminded_of(conv, match)
        return match

    def _run_ai_reply(self, conv, target, backend, addressed, topic, match, chances):
        try:
            history = self.get_context(conv)
            draft = self.responder.reply(backend, history, self.irc.nick,
                                         is_toned_down=self.is_toned_down(conv), topic=topic,
                                         match=match, chances=chances,
                                         prompting=Prompting.ADDRESSED if addressed else Prompting.UNPROMPTED)
            text = draft.text
            if not text and addressed:
                # someone is waiting for an answer: silence reads as being
                # ignored (they kept calling "Sekretarka!!!!!" on 31.10)
                log.warning("no usable %s reply for %s on %s, answering with a fallback line",
                            backend.name, addressed, conv)
                text = self.responder.fallback_line(history, self.irc.nick)
            if not text:
                log.info("empty AI response from %s for %s", backend.name, conv)
                return
            log.info("replying on %s after %s; asked: %s", conv,
                     lines_answered(history, self.irc.nick), draft.hints or "-")
            # own replies go into the conversation memory too, so the model
            # sees the whole exchange and can carry the thread on consistently
            self.buffer_reply(conv, text, history)
            self.send_lines(target, self._addressed_line(conv, history, addressed, text))
            self._mark_replied(conv, addressed)
            if addressed:
                self._talked_with(conv, addressed)
                self.replies_per_nick.record(addressed.lower())
            log.info("replied on %s via %s (addressed=%s)", conv, backend.name, addressed)
        except Exception:
            log.exception("AI reply failed for %s", conv)
        finally:
            self._release(conv)

    # ---------- proactive engage (always neutral, never flirtatious) ----------

    def _find_active_target(self, conv, cfg):
        """Someone who spoke on this channel recently and is at the keyboard
        right now. Activity elsewhere (a short WHOIS idle time) is not enough:
        the opener belongs to this channel's conversation."""
        recent = self._engageable(self.activity.recent_speakers(conv, cfg["engage_recent"] * 60))
        random.shuffle(recent)
        for nick in recent[:MAX_WHOIS_PER_ENGAGE]:
            if self._is_at_keyboard(nick, cfg["engage_max_idle"]):
                return nick
        return ""

    def _engageable(self, nicks):
        return [nick for nick in nicks if not self.is_own_nick(nick) and not self._is_ignored(nick)]

    def _is_at_keyboard(self, nick, max_idle_minutes):
        """WHOIS rules out the away, offline and idle; when the server does not
        answer or hides idle time, having spoken on the channel is the evidence."""
        try:
            whois = self.irc.whois(nick)
        except TimeoutError:
            log.info("no WHOIS reply for %s, judging by channel activity", nick)
            return True
        if not whois.is_online or whois.is_away:
            log.info("engage: %s is %s", nick, "away" if whois.is_online else "offline")
            return False
        if whois.idle_seconds is not None and whois.idle_seconds > max_idle_minutes * 60:
            log.info("engage: %s idle for %d min", nick, whois.idle_seconds // 60)
            return False
        return True

    def _spoke_last(self, conv):
        last = self.memory.last_speaker(conv)
        return bool(last) and self.is_own_nick(last)

    def engage_tick(self):
        now = time.time()
        now_h = hour_at(now)
        for key, cfg in self.channel_configs():
            if not cfg["engage"]:
                continue
            if not is_within(now_h, cfg["engage_active"]):
                continue
            last = self.last_engage.get(key)
            if last is not None and now - last < cfg["engage_interval"] * 60:
                continue
            self.last_engage[key] = now
            self._send_engage(cfg, key)

    def _send_engage(self, cfg, conv):
        if self._spoke_last(conv):
            # nobody answered the previous message; don't talk to an empty room
            log.info("engage skipped on %s (no one spoke since our last message)", conv)
            return
        if not self.activity.is_quiet(conv, ENGAGE_QUIET_SECONDS):
            log.info("engage skipped on %s (a conversation is going on)", conv)
            return
        backend = self._ready_backend(cfg, conv)
        if not backend:
            return
        if not self.responder.has_budget() or not self._claim(conv):
            return
        # WHOIS waits for the server, so the target is chosen off the timer thread
        threading.Thread(
            target=self._run_engage,
            args=(conv, cfg, backend),
            daemon=True,
        ).start()

    def _run_engage(self, conv, cfg, backend):
        try:
            target = self._find_active_target(conv, cfg)
            if not target:
                log.info("engage skipped on %s (nobody active right now)", conv)
                return
            # cold openers are always neutral, with an explicit no-flirt rule;
            # a rejected one is simply not sent - nobody is waiting for it
            history = self.get_context(conv)
            draft = self.responder.opener(backend, history, self.irc.nick, target,
                                          topic=self._topic_of(cfg),
                                          match=self._draw_match_reminder(conv, cfg, target))
            # "Alisha: Alisha, jak tam..." when the model names the target itself
            text = without_vocative(draft.text, target)
            if not text:
                log.info("no engage line from %s for %s", backend.name, conv)
                return
            log.info("engaging %s on %s after %s; asked: %s", target, conv,
                     lines_answered(history, self.irc.nick), draft.hints or "-")
            self.buffer_message(conv, self.irc.nick, text)
            self.send_lines(cfg["name"], f"{target}: {text}")
            self._mark_replied(conv, "")
            self._talked_with(conv, target)
            log.info("engaged %s on %s via %s", target, conv, backend.name)
        except Exception:
            log.exception("engage failed for %s", conv)
        finally:
            self._release(conv)

    # ---------- timers ----------

    def _timer_loop(self):
        """Runs for the bot's whole life, across reconnects."""
        last_health = 0
        last_news = 0
        last_tick = 0
        while True:
            now = time.time()
            if now - last_health >= HEALTH_INTERVAL:
                last_health = now
                self._check_backends()
            if now - last_news >= NEWS_CHECK_INTERVAL:
                last_news = now
                self._refresh_news()
                self._refresh_fixtures()
            if now - last_tick >= TICK_INTERVAL and self.irc.registered:
                last_tick = now
                try:
                    self.engage_tick()
                except Exception:
                    log.exception("engage tick failed")
            time.sleep(TIMER_RESOLUTION)

    def _refresh_news(self):
        try:
            self.news.refresh()
        except Exception:
            log.exception("news refresh failed")

    def _refresh_fixtures(self):
        try:
            self.fixtures.refresh()
        except Exception:
            log.exception("fixtures refresh failed")

    def _check_backends(self):
        for b in self.backends.values():
            try:
                b.check()
            except Exception:
                log.exception("health check failed: %s", b.name)

    # ---------- run ----------

    def run(self):
        self._check_backends()
        for b in self.backends.values():
            log.info("Backend %s: available=%s model=%s", b.name, b.available, b.model)

        # baseline so proactive engage doesn't fire immediately after start
        now = time.time()
        for key, cfg in self.channel_configs():
            if cfg["engage"]:
                self.last_engage[key] = now

        threading.Thread(target=self._timer_loop, daemon=True).start()
        while True:
            try:
                self.irc.connect()
                self.irc.run_forever()
            except OSError as e:
                log.error("connection error: %s", e)
            log.info("reconnecting in %ds", RECONNECT_DELAY)
            time.sleep(RECONNECT_DELAY)


def lines_answered(history, bot_nick):
    """The last lines written since the bot spoke, "nick: text | nick: text",
    or "(nothing new)"; a reply that butts in follows lines nobody sent to it,
    so the transcript alone does not show what it reacted to."""
    lines = unanswered_lines(history, bot_nick)[-LINES_ANSWERED_LOGGED:]
    return " | ".join(f"{nick}: {text}" for nick, text in lines) or "(nothing new)"


def without_vocative(text, nick):
    """text without the "Kato, " it opens with when that names nick
    (kato_starszy): after the "kato_starszy: " prefix it is said twice."""
    found = VOCATIVE_RE.match(text)
    if not found or not nick.lower().startswith(found.group(1).lower()):
        return text
    rest = text[found.end():]
    return rest[:1].upper() + rest[1:]


def cheeky_chance_at(cfg, hour):
    """The channel's cheeky_chance, raised to cheeky_night_chance in the
    evening and at night (cheeky_night_hours)."""
    if is_within(hour, cfg["cheeky_night_hours"]):
        return cfg["cheeky_night_chance"]
    return cfg["cheeky_chance"]
