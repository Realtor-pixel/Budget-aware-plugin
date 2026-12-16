"""Settings, read from the environment."""
import os

DEFAULT_PATH = "notes.json"
DEFAULT_PAGE_SIZE = 20


def notes_path():
    return os.environ.get("NOTESHELF_PATH", DEFAULT_PATH)


def page_size():
    raw = os.environ.get("NOTESHELF_PAGE_SIZE", "")
    return int(raw) if raw.isdigit() and int(raw) > 0 else DEFAULT_PAGE_SIZE
