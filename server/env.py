"""Values written in .env win over stale shell variables. Empty values are ignored (port of env.js)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_file = ROOT / '.env'
if _file.exists():
    for line in _file.read_text(encoding='utf8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ[key.strip()] = value
