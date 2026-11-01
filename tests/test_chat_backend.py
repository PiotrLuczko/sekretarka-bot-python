import json
import unittest
from unittest import mock

from sekretarkabot.ai.openrouter import REASONING_OFF, REASONING_ON, OpenRouterBackend

MESSAGES = [{"role": "user", "content": "ala: hej"}]
FULL_REPLY = "Hej! Co słychać?"
CUT_REPLY = "Hej! U mnie kawa, a jak Twój dzień, coś planuj"


def completion(content, finish_reason="stop"):
    return json.dumps({"choices": [{"message": {"content": content},
                                    "finish_reason": finish_reason}]})


class ChatServer:
    """The network boundary: answers every chat request with one prepared completion."""

    def __init__(self, body):
        self.body = body
        self.requests = []

    def __call__(self, url, *, body=None, headers=None, timeout=60, method="POST"):
        self.requests.append(body)
        return 200, self.body


def generate_with(server, backend=None):
    backend = backend or OpenRouterBackend(api_key="key")
    with mock.patch("sekretarkabot.ai.base.http_json", server):
        return backend.generate(MESSAGES)


class TokenLimitTest(unittest.TestCase):
    def test_finished_reply_is_kept_whole(self):
        self.assertEqual(generate_with(ChatServer(completion(FULL_REPLY))), FULL_REPLY)

    def test_reply_cut_by_token_limit_keeps_only_full_sentences(self):
        server = ChatServer(completion(CUT_REPLY, finish_reason="length"))

        self.assertEqual(generate_with(server), "Hej!")

    def test_reply_cut_before_its_first_sentence_ends_counts_as_empty(self):
        server = ChatServer(completion("Hej, a może byśmy tak", finish_reason="length"))

        self.assertEqual(generate_with(server), "")


class ReasoningTest(unittest.TestCase):
    def reasoning_sent(self, reasoning):
        server = ChatServer(completion(FULL_REPLY))
        generate_with(server, OpenRouterBackend(api_key="key", reasoning=reasoning))
        return server.requests[0]["reasoning"]

    def test_reasoning_is_switched_off(self):
        self.assertEqual(self.reasoning_sent(REASONING_OFF), {"enabled": False})

    def test_switched_on_reasoning_is_kept_short(self):
        self.assertEqual(self.reasoning_sent(REASONING_ON), {"enabled": True, "effort": "low"})


if __name__ == "__main__":
    unittest.main()
