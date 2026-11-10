import random
import threading
import unittest

from sekretarkabot.irc_client import (PINK, IRCClient, WhoisResult, _chunk,
                                      ctcp_to_text, strip_irc_codes)

BOT = "Sekretarka"
WAIT = 5  # seconds; upper bound, tests continue as soon as the state is reached

POLISH_ALPHABET = "aąbcćdeęfghijklłmnńoóprsśtuwyzźż ABCĄĘŁŃÓŚŹŻ0123456789.,!?"


class ChunkTest(unittest.TestCase):
    def test_polish_text_is_split_by_bytes_not_characters(self):
        text = "ż" * 300  # 300 characters, 600 bytes

        chunks = _chunk(text, 400)

        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(len(c.encode("utf-8")) <= 400 for c in chunks))

    def test_any_text_fits_the_limit_and_keeps_its_words(self):
        rng = random.Random(1234)  # fixed seed keeps the test repeatable
        for _ in range(300):
            text = "".join(rng.choice(POLISH_ALPHABET) for _ in range(rng.randint(0, 1500)))
            with self.subTest(text=text[:40]):
                chunks = _chunk(text, 400)

                self.assertTrue(all(len(c.encode("utf-8")) <= 400 for c in chunks))
                self.assertEqual("".join(chunks).replace(" ", ""), text.replace(" ", ""))

    def test_splits_on_spaces(self):
        chunks = _chunk("słowo " * 100, 400)

        self.assertTrue(all(set(c.split()) == {"słowo"} for c in chunks))


class CtcpTest(unittest.TestCase):
    def test_action_becomes_text(self):
        self.assertEqual(ctcp_to_text("\x01ACTION macha\x01"), "* macha")

    def test_other_ctcp_is_dropped(self):
        self.assertEqual(ctcp_to_text("\x01VERSION\x01"), "")

    def test_plain_text_is_unchanged(self):
        self.assertEqual(ctcp_to_text("cześć"), "cześć")


class StripIrcCodesTest(unittest.TestCase):
    def test_removes_colors_and_formatting(self):
        self.assertEqual(strip_irc_codes("\x0304,01czer\x02wony\x0f \x1edone\x1e"),
                         "czerwony done")


class RecordingSocket:
    """Stands in for the server connection; remembers what the client sent."""

    def __init__(self):
        self.lines = []
        self.has_sent = threading.Event()

    def sendall(self, data):
        self.lines.append(data.decode("utf-8").rstrip("\r\n"))
        self.has_sent.set()


def connected_client():
    client = IRCClient("irc.example", 6697, BOT)
    client.sock = RecordingSocket()
    return client


def whois_with_replies(client, nick, *server_lines, timeout=WAIT):
    """Run client.whois(nick) while the server answers with server_lines."""
    outcome = {}

    def ask():
        try:
            outcome["result"] = client.whois(nick, timeout=timeout)
        except TimeoutError as error:
            outcome["error"] = error

    asker = threading.Thread(target=ask)
    asker.start()
    client.sock.has_sent.wait(WAIT)
    for line in server_lines:
        client._handle_line(line)
    asker.join(WAIT)
    return outcome


class PinkMessagesTest(unittest.TestCase):
    def test_privmsg_is_pink(self):
        client = connected_client()

        client.privmsg("#kanal", "cześć")

        self.assertEqual(client.sock.lines, [f"PRIVMSG #kanal :{PINK}cześć"])

    def test_notice_is_pink(self):
        client = connected_client()

        client.notice("ala", "pełno")

        self.assertEqual(client.sock.lines, [f"NOTICE ala :{PINK}pełno"])

    def test_every_chunk_of_a_long_message_is_pink(self):
        client = connected_client()

        client.privmsg("#kanal", "słowo " * 100)

        self.assertGreater(len(client.sock.lines), 1)
        self.assertTrue(all(f":{PINK}słowo" in line for line in client.sock.lines))

    def test_leading_comma_and_digit_keep_the_text(self):
        client = connected_client()

        client.privmsg("#kanal", ",5 bramek")

        self.assertEqual(strip_irc_codes(client.sock.lines[0].split(" :", 1)[1]), ",5 bramek")

    def test_channel_in_no_colors_mode_gets_plain_text(self):
        client = connected_client()
        client._handle_line(f":srv 324 {BOT} #Religie +cnrt")

        client.privmsg("#religie", "cześć")

        self.assertEqual(client.sock.lines, ["PRIVMSG #religie :cześć"])

    def test_colors_return_when_no_colors_mode_is_removed(self):
        client = connected_client()
        client._handle_line(f":srv 324 {BOT} #religie +cn")
        client._handle_line(":Op!o@host MODE #religie -c+m")

        client.privmsg("#religie", "cześć")

        self.assertEqual(client.sock.lines, [f"PRIVMSG #religie :{PINK}cześć"])

    def test_no_colors_mode_set_later_makes_text_plain(self):
        client = connected_client()
        client._handle_line(":Op!o@host MODE #religie +c")

        client.privmsg("#religie", "cześć")

        self.assertEqual(client.sock.lines, ["PRIVMSG #religie :cześć"])

    def test_refusal_for_colors_makes_later_text_plain(self):
        client = connected_client()
        client._handle_line(f":srv 404 {BOT} #religie :You cannot use colors on this channel.")

        client.privmsg("#religie", "cześć")

        self.assertEqual(client.sock.lines, ["PRIVMSG #religie :cześć"])

    def test_refusal_for_other_reasons_keeps_colors(self):
        client = connected_client()
        client._handle_line(f":srv 404 {BOT} #religie :Cannot send to channel (+m)")

        client.privmsg("#religie", "cześć")

        self.assertEqual(client.sock.lines, [f"PRIVMSG #religie :{PINK}cześć"])

    def test_join_asks_for_channel_modes(self):
        client = connected_client()

        client.join("#religie")

        self.assertEqual(client.sock.lines, ["JOIN #religie", "MODE #religie"])

    def test_nickserv_identify_stays_plain(self):
        client = IRCClient("irc.example", 6697, BOT, nickserv_password="tajne")
        client.sock = RecordingSocket()

        client._handle_line(f":irc.example 001 {BOT} :Welcome")

        self.assertIn("PRIVMSG NickServ :IDENTIFY tajne", client.sock.lines)


class WhoisTest(unittest.TestCase):
    def test_asks_the_users_own_server(self):
        client = connected_client()

        whois_with_replies(client, "Ala", f":srv 318 {BOT} Ala :End of /WHOIS list.")

        self.assertEqual(client.sock.lines, ["WHOIS Ala Ala"])

    def test_reports_idle_time(self):
        outcome = whois_with_replies(
            connected_client(), "Ala",
            f":srv 311 {BOT} Ala ala host * :Ala",
            f":srv 317 {BOT} Ala 120 1700000000 :seconds idle, signon time",
            f":srv 318 {BOT} Ala :End of /WHOIS list.",
        )

        self.assertEqual(outcome["result"], WhoisResult(is_online=True, idle_seconds=120))

    def test_reports_away(self):
        outcome = whois_with_replies(
            connected_client(), "Ala",
            f":srv 301 {BOT} Ala :na obiedzie",
            f":srv 318 {BOT} Ala :End of /WHOIS list.",
        )

        self.assertTrue(outcome["result"].is_away)

    def test_reports_offline(self):
        outcome = whois_with_replies(connected_client(), "Ala",
                                     f":srv 401 {BOT} Ala :No such nick/channel")

        self.assertFalse(outcome["result"].is_online)

    def test_unknown_idle_when_server_hides_it(self):
        outcome = whois_with_replies(connected_client(), "Ala",
                                     f":srv 318 {BOT} Ala :End of /WHOIS list.")

        self.assertIsNone(outcome["result"].idle_seconds)

    def test_no_reply_raises_timeout(self):
        outcome = whois_with_replies(connected_client(), "Ala", timeout=0.05)

        self.assertIsInstance(outcome["error"], TimeoutError)


class ChannelEventsTest(unittest.TestCase):
    def received(self, event, line):
        client = connected_client()
        calls = []
        setattr(client, event, lambda *args: calls.append(args))
        client._handle_line(line)
        return calls

    def test_invite(self):
        calls = self.received("on_invite", f":Ala!a@host INVITE {BOT} :#kawiarnia")

        self.assertEqual(calls, [("Ala", "#kawiarnia")])

    def test_kick(self):
        calls = self.received("on_kick", f":Op!o@host KICK #kawiarnia {BOT} :papa")

        self.assertEqual(calls, [("#kawiarnia", BOT, "Op")])

    def test_refused_join(self):
        calls = self.received("on_join_failed",
                              f":srv 474 {BOT} #kawiarnia :Cannot join channel (+b)")

        self.assertEqual(calls, [("#kawiarnia", "Cannot join channel (+b)")])

    def test_failing_handler_does_not_break_the_client(self):
        client = connected_client()
        client.on_invite = lambda *args: 1 / 0

        client._handle_line(f":Ala!a@host INVITE {BOT} :#kawiarnia")
        client._handle_line(f":Ala!a@host INVITE {BOT} :#kawiarnia")


class NamesTest(unittest.TestCase):
    def test_names_list_without_status_prefixes(self):
        client = connected_client()
        received = []
        client.on_names = lambda chan, nicks: received.append((chan, nicks))

        client._handle_line(f":srv 353 {BOT} = #test :@Ala +Ola ~Ela Kasia")

        self.assertEqual(received, [("#test", ["Ala", "Ola", "Ela", "Kasia"])])


if __name__ == "__main__":
    unittest.main()
