"""A JSON file holding what the bot must remember across restarts."""
import dataclasses
import json
import logging
import os

log = logging.getLogger("sekretarkabot.storage")


class JsonFile:
    """Reads and writes one JSON document. A missing or unreadable file reads
    as `empty`, and a failed write is logged: losing the memory must never stop the bot."""

    def __init__(self, path):
        self.path = path

    def load(self, empty):
        if not os.path.exists(self.path):
            return empty
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError) as error:
            log.warning("ignoring unreadable %s: %s", self.path, error)
            return empty

    def save(self, document):
        # written to a temporary file first, so a crash never leaves half a file
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as f:
                json.dump(document, f, ensure_ascii=False, indent=1)
            os.replace(temporary, self.path)
        except OSError as error:
            log.warning("could not save %s: %s", self.path, error)


@dataclasses.dataclass(frozen=True)
class Stores:
    """Where the bot keeps what it remembers about people and conversations
    (None = memory only, as in tests)."""
    genders: JsonFile | None = None
    minors: JsonFile | None = None
    conversations: JsonFile | None = None


IN_MEMORY = Stores()
