"""Turns the IRC message buffer into an OpenAI-style chat message list."""
import re

USER = "user"
ASSISTANT = "assistant"

# Reasoning models (e.g. Qwen) may emit their thinking; an unclosed block
# (cut by max_tokens) is dropped to the end
_THINKING_RE = re.compile(r"<think>.*?(</think>|$)", re.DOTALL | re.IGNORECASE)
_MARKDOWN_RE = re.compile(r"(\*\*|__|`{1,3}|^#{1,6}\s+|^\s*[-*]\s+)", re.MULTILINE)
_WRAPPING_QUOTES = "\"„”“'«»"
# Models join clauses with a typographic dash in nearly every line (85% on
# #religie), which nobody types on IRC and which gives the bot away.
_TYPOGRAPHIC_DASH_RE = re.compile(r"\s*[—–]\s*")
# a sentence ends with . ! ? or … (maybe several, maybe closed by a quote or
# bracket) followed by a space or the end of the text
_SENTENCE_END_RE = re.compile(r"[.!?…]+[\"”»)]*(?=\s|$)")
# Where one sentence of a full reply ends and the next begins: what follows is
# not lower case or a dash ("malują... choć", "\"przystojniak?\" - pod" go on),
# and emoji right after the end ("kawę. ☕ Poza tym") stay with that sentence.
_SENTENCE_BOUNDARY_RE = re.compile(
    r"[.!?…]+[\"”»)]*(?:\s+[^\w\s\"„«(\-–—,;:]+)*"
    r"(?=\s+(?![a-ząćęłńóśźż\-–—,;:])\S|\s*$)")


def build_chat(system_prompt, history, bot_nick, closing_instruction=""):
    """history: list of (nick, text), oldest first.

    The bot's own lines become assistant turns, everyone else's are merged
    into user turns, so roles strictly alternate user/assistant: chat
    templates such as Gemma's reject two consecutive turns of the same role.
    """
    turns = []
    for nick, text in history:
        if nick.lower() == bot_nick.lower():
            _append_turn(turns, ASSISTANT, text)
        else:
            _append_turn(turns, USER, f"{nick}: {text}")
    # templates require the first turn after the system prompt to be the user's
    while turns and turns[0]["role"] == ASSISTANT:
        turns.pop(0)
    messages = [{"role": "system", "content": system_prompt}] + turns
    if closing_instruction:
        messages = with_user_note(messages, closing_instruction)
    return messages


def with_user_note(messages, note):
    """Return a copy of messages ending with a user turn that carries note."""
    turns = [dict(m) for m in messages]
    _append_turn(turns, USER, note)
    return turns


def tidy_reply(text, bot_nick):
    """Clean model output into a plain IRC line: no thinking, no markdown, no
    quotes around the whole reply, no "Sekretarka:" prefix copied from the
    transcript, and the hyphen people type instead of typographic dashes."""
    text = _THINKING_RE.sub("", text)
    text = _MARKDOWN_RE.sub("", text)
    text = _TYPOGRAPHIC_DASH_RE.sub(" - ", text)
    text = strip_speaker_prefix(text.strip(), bot_nick)
    return _strip_wrapping_quotes(text)


def drop_unfinished_sentence(text):
    """A reply cut off by the token limit, kept up to its last full sentence
    ("" when there is none), so IRC never sees half a sentence."""
    ends = list(_SENTENCE_END_RE.finditer(text))
    return text[:ends[-1].end()].rstrip() if ends else ""


def first_sentences(text, count):
    """At most count sentences of text; text without a sentence end counts as one."""
    ends = list(_SENTENCE_BOUNDARY_RE.finditer(text))
    return text[:ends[count - 1].end()].rstrip() if len(ends) > count else text


def without_closing_question(text):
    """text without its last sentence when that one is a question and something
    comes before it; otherwise text as it is."""
    ends = list(_SENTENCE_BOUNDARY_RE.finditer(text.rstrip()))
    if len(ends) < 2 or "?" not in ends[-1].group():
        return text
    return text[:ends[-2].end()].rstrip()


def strip_speaker_prefix(text, bot_nick):
    """Models mimicking the "nick: text" transcript often prefix their own nick."""
    return re.sub(r"^\s*" + re.escape(bot_nick) + r"\s*:\s*", "", text,
                  flags=re.IGNORECASE)


def _strip_wrapping_quotes(text):
    if len(text) >= 2 and text[0] in _WRAPPING_QUOTES and text[-1] in _WRAPPING_QUOTES:
        return text[1:-1].strip()
    return text


def _append_turn(turns, role, content):
    if turns and turns[-1]["role"] == role:
        turns[-1]["content"] += "\n" + content
    else:
        turns.append({"role": role, "content": content})
