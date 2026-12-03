"""Tiny .env reader (no extra dependency). Real environment variables always win."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env(path=None) -> list:
    """Load KEY=value lines from .env into os.environ. Returns the names that were set."""
    path = path or os.path.join(PROJECT_ROOT, ".env")
    loaded = []
    if not os.path.isfile(path):
        return loaded
    with open(path, encoding="utf-8-sig") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            elif " #" in value:
                value = value.split(" #", 1)[0].strip()
            if key and value and key not in os.environ:      # empty values are ignored on purpose
                os.environ[key] = value
                loaded.append(key)
    return loaded
