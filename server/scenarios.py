"""Latest full scenario run per provider, marked stale when code or prompts changed since (port of scenarios.js)."""
import json

from .env import ROOT
from .models import models_of
from .orchestrator.fingerprint import fingerprint

_dir = ROOT / 'data' / 'eval' / 'golden'


def latest_scenarios():
    if not _dir.exists():
        return []
    gold = ROOT / 'data' / 'eval' / 'golden.json'
    expect = {s['id']: s['expect'] for s in json.loads(gold.read_text('utf8'))['scenarios']} if gold.exists() else {}
    latest = {}
    for f in sorted(p for p in _dir.iterdir() if p.name.endswith('.json')):
        run = json.loads(f.read_text('utf8'))
        if not run.get('partial'):
            latest[run['provider']] = {'provider': run['provider'], 'at': run['at'], 'passed': run['passed'], 'total': run['total'],
                                       'current': run.get('code') == fingerprint() and run.get('models') in (None, models_of(run['provider'])), 'code': str(run.get('code') or '')[:10], 'usage': run.get('usage'),
                                       'failed': [{**r, 'expect': expect.get(r['id'])} for r in run['rows'] if r['failures']]}
    return list(latest.values())
