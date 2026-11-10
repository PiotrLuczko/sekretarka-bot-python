import dataclasses
import logging
import re
import socket
import ssl
import threading
import time
from typing import Optional

log = logging.getLogger("sekretarkabot.irc")

RECV_TIMEOUT = 60        # seconds; recv wakes up this often to check liveness
IDLE_PING_AFTER = 120    # no traffic for this long -> send keepalive PING
DEAD_AFTER = 240         # no traffic for this long -> declare connection dead
# IRC lines are limited to 512 bytes including the server-added prefix and
# command, so the payload is capped in bytes (Polish letters take 2 in UTF-8).
MAX_MESSAGE_BYTES = 400
CTCP_DELIMITER = "\x01"
# Every message the bot sends is pink (mIRC colour 13). The few bytes of the
# colour code fit in the margin MAX_MESSAGE_BYTES leaves below the 512 limit.
PINK = "\x0313"
# An empty bold toggle ends the colour code, so a message starting with a comma
# and a digit is not read as a background colour.
COLOR_CODE_END = "\x02\x02"
WHOIS_TIMEOUT = 5        # seconds to wait for the end of a WHOIS reply
RPL_AWAY = "301"
RPL_WHOISIDLE = "317"
RPL_ENDOFWHOIS = "318"
ERR_NOSUCHNICK = "401"
RPL_NAMREPLY = "353"
RPL_CHANNELMODEIS = "324"
ERR_CANNOTSENDTOCHAN = "404"
ERR_NOCOLORSONCHAN = "408"
# Channel mode +c makes the server reject (not strip) coloured messages
NO_COLORS_MODE = "c"
# JOIN refused: no such channel, too many channels, full, invite-only, banned, wrong key
JOIN_ERRORS = {"403", "405", "471", "473", "474", "475"}
NAMES_PREFIXES = "~&@%+"
CHANNEL_TYPES = ("#", "&")  # channel status prefixes in front of nicks


@dataclasses.dataclass(frozen=True)
class WhoisResult:
    is_online: bool
    is_away: bool = False
    # None when the server does not report idle time (some hide it)
    idle_seconds: Optional[int] = None


class _PendingWhois:
    """Collects the numerics of one WHOIS reply until it ends."""

    def __init__(self):
        self.finished = threading.Event()
        self.is_online = True
        self.is_away = False
        self.idle_seconds = None

    def result(self):
        return WhoisResult(self.is_online, self.is_away, self.idle_seconds)


class IRCClient:
    def __init__(self, server, port, nick, realname="bot", username=None,
                 use_ssl=True, server_password="", nickserv_password=""):
        self.server = server
        self.port = port
        self.config_nick = nick  # nick from the config file; we must run as this
        self.nick = nick
        self.realname = realname
        self.username = username or nick
        self.use_ssl = use_ssl
        self.server_password = server_password
        self.nickserv_password = nickserv_password

        self.sock = None
        self.send_lock = threading.Lock()
        self.channels = set()
        self.colorless_channels = set()  # lower-case names of channels in mode +c
        self.on_message = None   # callback(nick, chan, text)
        self.on_ready = None     # callback() after welcome
        self.on_join = None      # callback(nick, chan)
        self.on_part = None      # callback(nick, chan)
        self.on_quit = None      # callback(nick)
        self.on_nick = None      # callback(old_nick, new_nick) for other users
        self.on_names = None     # callback(chan, nicks) from the NAMES list after joining
        self.on_invite = None    # callback(inviter, chan) when someone invites us
        self.on_kick = None      # callback(chan, kicked_nick, kicker)
        self.on_join_failed = None  # callback(chan, reason) when the server refuses our JOIN
        self.pending_whois = {}  # lower-case nick -> _PendingWhois
        self.whois_lock = threading.Lock()
        self.running = False
        self.registered = False  # welcomed under the configured nick
        self.reconnect_requested = False

    def connect(self):
        self.reconnect_requested = False
        self.registered = False
        self.colorless_channels.clear()
        self.nick = self.config_nick
        raw = socket.create_connection((self.server, self.port), timeout=30)
        raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "TCP_KEEPIDLE"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
        if hasattr(socket, "TCP_KEEPINTVL"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 20)
        if hasattr(socket, "TCP_KEEPCNT"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 5)
        if self.use_ssl:
            ctx = ssl.create_default_context()
            self.sock = ctx.wrap_socket(raw, server_hostname=self.server)
        else:
            self.sock = raw
        self.sock.settimeout(RECV_TIMEOUT)

        if self.server_password:
            self._raw(f"PASS {self.server_password}")
        self._raw(f"NICK {self.nick}")
        self._raw(f"USER {self.username} 0 * :{self.realname}")
        log.info("Connected to %s:%s as %s", self.server, self.port, self.nick)

    def _raw(self, line):
        with self.send_lock:
            data = (line + "\r\n").encode("utf-8", errors="replace")
            try:
                self.sock.sendall(data)
            except OSError as e:
                log.error("send failed: %s", e)

    def send_raw(self, line):
        self._raw(line)

    def privmsg(self, target, text):
        self._send_colored("PRIVMSG", target, text)

    def notice(self, target, text):
        self._send_colored("NOTICE", target, text)

    def _send_colored(self, command, target, text):
        for chunk in _chunk(text, MAX_MESSAGE_BYTES):
            self._raw(f"{command} {target} :{self._colored_for(target, chunk)}")

    def _colored_for(self, target, text):
        if target.lower() in self.colorless_channels:
            return text
        return colored_pink(text)

    def whois(self, nick, timeout=WHOIS_TIMEOUT):
        """Ask the server about nick and wait for the answer.

        Blocks the calling thread (never the receive loop); raises TimeoutError
        when the server does not answer in time.
        """
        key = nick.lower()
        pending = _PendingWhois()
        with self.whois_lock:
            self.pending_whois[key] = pending
        try:
            # naming the nick twice sends the query to the user's own server,
            # the only one that knows their idle time on a multi-server network
            self._raw(f"WHOIS {nick} {nick}")
            if not pending.finished.wait(timeout):
                raise TimeoutError(f"no WHOIS reply for {nick} within {timeout}s")
            return pending.result()
        finally:
            with self.whois_lock:
                if self.pending_whois.get(key) is pending:
                    del self.pending_whois[key]

    def join(self, channel):
        self._raw(f"JOIN {channel}")
        # the answer (RPL_CHANNELMODEIS) tells whether colours are allowed there
        self._raw(f"MODE {channel}")
        self.channels.add(channel)

    def run_forever(self):
        self.running = True
        try:
            self._receive_loop()
        finally:
            self.running = False
            self.registered = False
            self._close_socket()

    def _receive_loop(self):
        buf = b""
        last_recv = time.time()
        ping_sent = False
        while self.running:
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                idle = time.time() - last_recv
                if idle >= DEAD_AFTER:
                    log.warning("no data for %ds, assuming dead connection", int(idle))
                    break
                if idle >= IDLE_PING_AFTER and not ping_sent:
                    log.info("idle %ds, sending keepalive PING", int(idle))
                    self._raw(f"PING :{self.server}")
                    ping_sent = True
                continue
            except OSError as e:
                log.error("recv failed: %s", e)
                break
            if not data:
                log.warning("server closed connection")
                break
            last_recv = time.time()
            ping_sent = False
            buf += data
            # RFC 1459 says CRLF, but some servers end lines with a bare LF
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.rstrip(b"\r")
                try:
                    text = line.decode("utf-8")
                except UnicodeDecodeError:
                    text = line.decode("latin-1", errors="replace")
                self._handle_line(text)
                if self.reconnect_requested:
                    break
            if self.reconnect_requested:
                break

    def _close_socket(self):
        try:
            self.sock.close()
        except OSError as e:
            log.debug("closing socket failed: %s", e)

    def _handle_line(self, line):
        if not line:
            return
        # IRCv3 message tags: "@key=value;key2=value2 ..."
        line = _strip_tags(line)
        if not line:
            return
        if line.startswith("PING "):
            self._raw("PONG " + line[5:])
            return

        prefix = ""
        if line.startswith(":"):
            prefix, _, line = line[1:].partition(" ")
        parts = line.split(" ", 2)
        if not parts:
            return
        cmd = parts[0]
        nick = prefix.split("!", 1)[0] if prefix else ""

        if cmd == "001":
            if len(parts) >= 2:
                self.nick = parts[1]
            if self.nick.lower() != self.config_nick.lower():
                # e.g. 433 forced "Nick_" because the old session still holds it
                log.warning("registered as %s instead of %s; requesting reconnect",
                            self.nick, self.config_nick)
                self.reconnect_requested = True
                return
            # welcome
            if self.nickserv_password and self.nickserv_password != "YOUR_NICKSERV_PASSWORD_HERE":
                # plain, not via privmsg: NickServ would not parse a coloured command
                self._raw(f"PRIVMSG NickServ :IDENTIFY {self.nickserv_password}")
            self.registered = True
            self._dispatch(self.on_ready)
        elif cmd == "PRIVMSG":
            if len(parts) < 3:
                return
            target = parts[1]
            msg = parts[2]
            if msg.startswith(":"):
                msg = msg[1:]
            msg = ctcp_to_text(msg)
            if not msg:
                return
            self._dispatch(self.on_message, nick, target, msg)
        elif cmd == "JOIN":
            if len(parts) < 2:
                return
            chan = parts[1].lstrip(":")
            self._dispatch(self.on_join, nick, chan)
        elif cmd == "PART":
            if len(parts) < 2:
                return
            chan = parts[1].lstrip(":")
            self._dispatch(self.on_part, nick, chan)
        elif cmd == "INVITE":
            if len(parts) < 3:
                return
            self._dispatch(self.on_invite, nick, parts[2].lstrip(":"))
        elif cmd == "KICK":
            fields = parts[2].split(" ", 1) if len(parts) > 2 else []
            if len(parts) < 3 or not fields:
                return
            self.channels.discard(parts[1])
            self._dispatch(self.on_kick, parts[1], fields[0], nick)
        elif cmd in JOIN_ERRORS:
            fields = parts[2].split(" :", 1) if len(parts) > 2 else []
            if not fields:
                return
            chan = fields[0]
            self.channels.discard(chan)
            self._dispatch(self.on_join_failed, chan, fields[1] if len(fields) > 1 else cmd)
        elif cmd == "QUIT":
            self._dispatch(self.on_quit, nick)
        elif cmd == "NICK":
            if len(parts) < 2:
                return
            new_nick = parts[1].lstrip(":")
            old_nick = nick
            if old_nick.lower() == self.nick.lower():
                log.warning("own nick changed: %s -> %s", self.nick, new_nick)
                self.nick = new_nick
                if new_nick.lower() != self.config_nick.lower():
                    log.warning("nick differs from configured %s; requesting reconnect",
                                self.config_nick)
                    self.reconnect_requested = True
            else:
                self._dispatch(self.on_nick, old_nick, new_nick)
        elif cmd in (RPL_AWAY, RPL_WHOISIDLE, RPL_ENDOFWHOIS, ERR_NOSUCHNICK):
            self._handle_whois_reply(cmd, parts[2] if len(parts) > 2 else "")
        elif cmd == RPL_NAMREPLY:
            self._handle_names_reply(parts[2] if len(parts) > 2 else "")
        elif cmd == RPL_CHANNELMODEIS:
            fields = parts[2].split(" ") if len(parts) > 2 else []
            if len(fields) >= 2:
                self._apply_channel_modes(fields[0], fields[1])
        elif cmd == "MODE":
            if len(parts) >= 3 and parts[1].startswith(CHANNEL_TYPES):
                self._apply_channel_modes(parts[1], parts[2].split(" ", 1)[0].lstrip(":"))
        elif cmd in (ERR_CANNOTSENDTOCHAN, ERR_NOCOLORSONCHAN):
            self._handle_message_refused(cmd, parts[2] if len(parts) > 2 else "")
        elif cmd == "433":
            # nick in use
            self.nick = self.nick + "_"
            self._raw(f"NICK {self.nick}")

    def _dispatch(self, callback, *args):
        """Call an event callback; a failing handler must not kill the receive loop."""
        if not callback:
            return
        try:
            callback(*args)
        except Exception:
            log.exception("%s handler failed", getattr(callback, "__name__", "event"))

    def _handle_whois_reply(self, cmd, params):
        """params: what follows our own nick, e.g. "Ala 42 1700000000 :seconds idle"."""
        fields = params.split(" ")
        with self.whois_lock:
            pending = self.pending_whois.get(fields[0].lower())
        if not pending:
            return  # e.g. RPL_AWAY sent because we messaged someone who is away
        if cmd == RPL_AWAY:
            pending.is_away = True
        elif cmd == RPL_WHOISIDLE and len(fields) > 1 and fields[1].isdigit():
            pending.idle_seconds = int(fields[1])
        elif cmd == ERR_NOSUCHNICK:
            pending.is_online = False
            pending.finished.set()
        elif cmd == RPL_ENDOFWHOIS:
            pending.finished.set()

    def _apply_channel_modes(self, chan, modes):
        """modes: a mode change such as "+cn-t" (a 324 reply is all "+")."""
        is_adding = True
        for mode in modes:
            if mode in "+-":
                is_adding = mode == "+"
            elif mode == NO_COLORS_MODE:
                self._set_colors_allowed(chan, not is_adding)

    def _set_colors_allowed(self, chan, is_allowed):
        if is_allowed:
            self.colorless_channels.discard(chan.lower())
        else:
            self.colorless_channels.add(chan.lower())
        log.info("colours %s on %s", "allowed" if is_allowed else "blocked", chan)

    def _handle_message_refused(self, cmd, params):
        """params: "#chan :reason"; logged so a silent bot is never a mystery."""
        chan, _, reason = params.partition(" :")
        log.warning("message to %s refused by the server: %s", chan, reason or cmd)
        if cmd == ERR_NOCOLORSONCHAN or "colo" in reason.lower():
            self._set_colors_allowed(chan, False)

    def _handle_names_reply(self, params):
        """params: "= #chan :@Ala +Ola Ela"."""
        fields = params.split(" ", 2)
        if len(fields) < 3:
            return
        nicks = [n.lstrip(NAMES_PREFIXES) for n in fields[2].lstrip(":").split() if n]
        self._dispatch(self.on_names, fields[1], nicks)

    def close(self):
        self.running = False
        self._raw("QUIT :bye")
        self._close_socket()


def _strip_tags(line):
    """Drop IRCv3 message tags ("@key=value;...") from a raw line.

    Tagged and untagged (plain IRC / non-IRCv3) lines both parse the same
    way once tags are removed.
    """
    if line.startswith("@"):
        _, _, rest = line.partition(" ")
        return rest
    return line


def ctcp_to_text(message):
    """Turn a CTCP ACTION (/me) into plain text; drop other CTCP requests.

    Without this, a CTCP VERSION or PING sent in a DM would be answered by the AI.
    """
    if not message.startswith(CTCP_DELIMITER):
        return message
    command, _, argument = message.strip(CTCP_DELIMITER).partition(" ")
    if command.upper() == "ACTION" and argument.strip():
        return f"* {argument.strip()}"
    return ""


def colored_pink(text):
    if text.startswith(","):
        return PINK + COLOR_CODE_END + text
    return PINK + text


def _chunk(text, max_bytes):
    """Split text into pieces of at most max_bytes UTF-8 bytes, on spaces where possible."""
    out = []
    text = text.replace("\\r\\n", "\n").replace("\r", "").replace("\n", " ")
    while _utf8_len(text) > max_bytes:
        limit = _chars_fitting(text, max_bytes)
        pos = text.rfind(" ", 0, limit + 1)
        if pos < limit // 2:
            pos = limit
        out.append(text[:pos].strip())
        text = text[pos:].strip()
    if text:
        out.append(text)
    return out


def _utf8_len(text):
    return len(text.encode("utf-8"))


def _chars_fitting(text, max_bytes):
    """Number of leading characters of text that fit in max_bytes UTF-8 bytes."""
    return len(text.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore"))


def split_multiline(text, max_len, max_lines, prefix=""):
    text = text.replace("\\r\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")
    out = []
    first = True
    for raw in text.split("\n"):
        raw = raw.strip()
        if not raw:
            continue
        if first and prefix:
            raw = prefix + raw
            first = False
        out.extend(_chunk(raw, max_len))
    if len(out) > max_lines:
        out = out[:max_lines]
    return out


def strip_irc_codes(text):
    text = re.sub(r"\x03(\d{1,2}(,\d{1,2})?)?", "", text)
    text = re.sub(r"\x04([0-9a-fA-F]{6}(,[0-9a-fA-F]{6})?)?", "", text)
    text = re.sub(r"[\x02\x0f\x11\x16\x1d\x1e\x1f]", "", text)
    return text
