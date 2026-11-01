import os
import tempfile
import unittest

from sekretarkabot.config import load_ai_conf, load_api_keys, load_bot_conf, load_channel_config


def write_conf(content):
    handle, path = tempfile.mkstemp(suffix=".conf")
    with os.fdopen(handle, "w", encoding="utf-8") as f:
        f.write(content)
    return path


class ConfigTest(unittest.TestCase):
    def load(self, loader, content):
        path = write_conf(content)
        self.addCleanup(os.remove, path)
        return loader(path)

    def test_secrets_are_read_from_api_keys(self):
        keys = self.load(load_api_keys, 'openrouter_api_key = "sk-or-1"\nnickserv_password = "tajne"\n')

        self.assertEqual(keys, {"openrouter_api_key": "sk-or-1", "nickserv_password": "tajne"})

    def test_ignore_list_is_parsed_lower_case(self):
        conf = self.load(load_bot_conf, "ignore = InnyBot, Drugi ,\n")

        self.assertEqual(conf["ignore"], ["innybot", "drugi"])

    def test_nick_aliases_keep_their_spelling(self):
        conf = self.load(load_bot_conf, "nick_aliases = sekretark*, Sekretareńk* ,\n")

        self.assertEqual(conf["nick_aliases"], ["sekretark*", "Sekretareńk*"])

    def test_limits_are_parsed_and_kept_positive(self):
        conf = self.load(load_ai_conf, "max_calls_per_minute = 5\nmax_replies_per_nick_per_hour = 0\n")

        self.assertEqual(conf["max_calls_per_minute"], 5)
        self.assertEqual(conf["max_replies_per_nick_per_hour"], 1)

    def test_openrouter_reasoning_accepts_only_on_or_off(self):
        self.assertEqual(self.load(load_ai_conf, "openrouter_reasoning = on\n")["openrouter_reasoning"], "on")
        self.assertEqual(self.load(load_ai_conf, "openrouter_reasoning = maybe\n")["openrouter_reasoning"], "off")

    def test_news_feeds_and_chance_are_parsed(self):
        conf = self.load(load_ai_conf, "news_feeds = https://a/rss, https://b/rss\nnews_chance = 150\n")

        self.assertEqual(conf["news_feeds"], ["https://a/rss", "https://b/rss"])
        self.assertEqual(conf["news_chance"], 100)

    def test_empty_news_feeds_switch_news_off(self):
        conf = self.load(load_ai_conf, "news_feeds =\n")

        self.assertEqual(conf["news_feeds"], [])

    def test_channel_topic_and_its_chance_are_parsed(self):
        conf = self.load(load_channel_config,
                         'channel "#Wiara" {\n    topic religia, wiara i Pismo Święte\n'
                         '    topic_chance 40\n}\n')

        self.assertEqual(conf["#wiara"]["topic"], "religia, wiara i Pismo Święte")
        self.assertEqual(conf["#wiara"]["topic_chance"], 40)

    def test_owner_match_buddy_and_its_chance_are_parsed(self):
        conf = self.load(load_channel_config,
                         'channel "#religie" {\n    owner PEPSISEXIBOMBA\n'
                         '    match_buddy PEPSISEXIBOMBA\n    match_buddy_chance 50\n}\n')

        self.assertEqual(conf["#religie"]["owner"], "PEPSISEXIBOMBA")

        self.assertEqual(conf["#religie"]["match_buddy"], "PEPSISEXIBOMBA")
        self.assertEqual(conf["#religie"]["match_buddy_chance"], 50)

    def test_cheeky_and_joke_chances_are_parsed_and_kept_within_percent(self):
        conf = self.load(load_channel_config,
                         'channel "#kawiarnia" {\n    cheeky_chance 150\n    joke_chance 5\n}\n')

        self.assertEqual(conf["#kawiarnia"]["cheeky_chance"], 100)
        self.assertEqual(conf["#kawiarnia"]["joke_chance"], 5)

    def test_cheeky_night_hours_and_chance_are_parsed(self):
        conf = self.load(load_channel_config, 'channel "#kawiarnia" {\n    cheeky_night_hours 22-5\n'
                                              '    cheeky_night_chance 70\n}\n')

        self.assertEqual(conf["#kawiarnia"]["cheeky_night_hours"], (22, 5))
        self.assertEqual(conf["#kawiarnia"]["cheeky_night_chance"], 70)

    def test_invalid_hours_keep_the_default(self):
        conf = self.load(load_channel_config, 'channel "#kawiarnia" {\n    engage_active 8-25\n}\n')

        self.assertEqual(conf["#kawiarnia"]["engage_active"], (8, 23))


if __name__ == "__main__":
    unittest.main()
