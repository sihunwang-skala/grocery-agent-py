"""Own temp folders, set before anything from `server` is imported, so tests never touch saved data."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='py-tests-')
os.environ['FEEDBACK_DIR'] = str(Path(_tmp) / 'feedback')
os.environ['RUNS_FILE'] = str(Path(_tmp) / 'runs.jsonl')
os.environ['CONTROL_FILE'] = str(Path(_tmp) / 'control.json')
os.environ['INBOX_FILE'] = str(Path(_tmp) / 'inbox.jsonl')
os.environ['RETRY_BASE_MS'] = '1'
os.environ.pop('ADMIN_TOKEN', None)
os.environ['I18N_FILE'] = str(Path(_tmp) / 'i18n.json')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
