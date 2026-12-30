"""Where the program keeps its files, and the list of finished uploads.

Everything personal is kept in the user's own app data folder, never next to the
program or the source code, so it can't be published by accident.
"""
import json
import os
import shutil
import sys
import threading
from pathlib import Path

from . import APP_NAME

FROZEN = getattr(sys, "frozen", False)
PROGRAM_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent.parent
ASSETS = Path(getattr(sys, "_MEIPASS", PROGRAM_DIR)) / "assets"

DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / APP_NAME
SECRET_FILE = DATA_DIR / "client_secret.json"
TOKEN_FILE = DATA_DIR / "token.json"
LOG_FILE = DATA_DIR / "uploaded.json"
SETTINGS_FILE = DATA_DIR / "settings.ini"

log_lock = threading.Lock()  # uploading and deleting can both change the list


def prepare():
    """Create the data folder, and take over the upload list of an older version."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    older = PROGRAM_DIR / "uploaded.json"
    if older.exists() and not LOG_FILE.exists():
        shutil.copyfile(older, LOG_FILE)


def load_log():
    """Return {video path: {"id": YouTube id, "size": bytes}} for finished uploads.

    Versions before 1.1 stored only the YouTube id, as plain text.
    """
    if not LOG_FILE.exists():
        return {}
    return json.loads(LOG_FILE.read_text(encoding="utf-8"))


def uploaded_id(log, path, size):
    """Return the YouTube id of a video, or None if this file wasn't uploaded.

    A different size means that another video now has the same name.
    """
    entry = log.get(str(path))
    if isinstance(entry, dict):
        return entry["id"] if entry["size"] == size else None
    return entry


def add_to_log(path, video_id, size):
    with log_lock:
        log = load_log()
        log[str(path)] = {"id": video_id, "size": size}
        temp = LOG_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(LOG_FILE)


def is_sign_in_file(path):
    try:
        return "installed" in json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
