"""Load local configuration for Django and standalone pipeline commands."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_local_env(path: Path = BASE_DIR / ".env") -> None:
    """Existing process environment takes precedence over the local file."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
