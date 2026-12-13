"""Identifies what a scenario run was made with. Anything that can change an answer is in; a new file is in by default."""
import hashlib
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent.parent
# Serving, logging and screens only: they cannot change what a run answers.
NOT_BEHAVIOR = {'server/app.py', 'server/access.py', 'server/runs.py', 'server/scenarios.py', 'server/data_report.py', 'server/analytics.py',
                'server/persona_admin.py', 'server/orchestrator/fingerprint.py', 'server/orchestrator/slim.py'}
FIXTURES = ['scripts/golden.py', 'data/eval/golden.json', 'data/demo/personas.json', 'data/snapshots/products.json', 'data/market/signals.json',
            'data/prices/history.json', 'data/official/chamgageok-prices.csv.gz', 'data/official/chamgageok-monthly.csv.gz']


def behavior_files(root=_REPO):
    code = [p.relative_to(root).as_posix() for p in (root / 'server').rglob('*.py')]
    return sorted(f for f in [*code, *FIXTURES] if f not in NOT_BEHAVIOR and (root / f).exists())


def fingerprint(root=_REPO):
    digest = hashlib.sha256()
    for f in behavior_files(root):
        digest.update(f.encode('utf8') + b'\0' + (root / f).read_bytes() + b'\0')
    return digest.hexdigest()[:12]
