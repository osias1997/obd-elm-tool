# core/utils.py

import logging
from typing import Optional

LOG_FILE = "obd_elm_log.txt"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def log_line(line: str) -> None:
    """Append a line to a log file."""
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")
    except Exception:
        # Logging failures should never crash the tool
        pass


def hex_clean(s: str) -> str:
    """Remove spaces and uppercase."""
    return "".join(s.split()).upper()


def is_hex(s: str) -> bool:
    """Check if string is valid even-length HEX."""
    s = hex_clean(s)
    if len(s) == 0 or len(s) % 2 != 0:
        return False
    try:
        bytes.fromhex(s)
        return True
    except Exception:
        return False


def decode_ascii_from_hex(h: Optional[str]) -> str:
    """Decode hex string to ASCII, best-effort."""
    if not h:
        return "(n/a)"
    try:
        return bytes.fromhex(h).decode("utf-8", errors="ignore").strip("\x00 ")
    except Exception:
        return h
