"""The HTTP layer: same paths and shapes as before, with a fake model so no API call is made."""
import json
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from server import app as appmod
from server.access import public_event

from .fakes import fake_runtime

SESSION = 'http-test-0001'


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(appmod, 'run_worker', fake_runtime())
    appmod.state['hits'].clear()
    appmod.state['budget'] = {'day': '', 'used': 0}


@pytest.fixture
def client():
    return TestClient(appmod.app, base_url='http://localhost', client=('127.0.0.1', 50000))


def events_of(res):
    return [json.loads(p[6:]) for p in res.text.split('\n\n') if p.startswith('data:')]


def test_accounts_and_home_and_history(client):
    accounts = client.get('/api/accounts').json()
    assert len(accounts) == 5 and set(accounts[0]) == {'id', 'name', 'summary'}
    home = client.get(f'/api/users/mikyung/home?sessionId={SESSION}').json()
    assert {'user', 'today', 'items', 'holding', 'priceNotices', 'upcoming', 'similar', 'choices'} <= set(home)
    assert client.get('/api/users/nobody/home?sessionId=' + SESSION).status_code == 404
    assert client.get('/api/users/mikyung/home?sessionId=bad').status_code == 404
    purchases = client.get('/api/users/mikyung/history').json()['purchases']
    assert purchases == sorted(purchases, key=lambda p: p['purchasedAt'], reverse=True)


def test_chat_streams_events_and_ends_with_done(client):
    res = client.post('/api/chat', json={'sessionId': SESSION, 'userId': 'mikyung', 'message': '장보기 준비해 줘'})
    assert res.status_code == 200 and res.headers['content-type'].startswith('text/event-stream')
    events = events_of(res)
    assert events[-1]['type'] == 'done' and len(events[-1]['result']['items']) > 0
    conv = client.get(f'/api/users/mikyung/conversations?sessionId={SESSION}').json()
    mine = [t for t in conv['turns'] if not t['example']]
    assert mine and mine[-1]['question'] == '장보기 준비해 줘' and mine[-1]['status'] == 'done'


def test_a_visitor_gets_step_names_only_but_an_admin_sees_everything(client):
    body = {'sessionId': 'http-vis-0001', 'userId': 'mikyung', 'message': '장보기 준비해 줘'}
    local = events_of(client.post('/api/chat', json=body))
    assert any('input' in e or 'output' in e for e in local)  # a direct local request is an admin
    proxied = events_of(client.post('/api/chat', json={**body, 'sessionId': 'http-vis-0002'}, headers={'x-forwarded-for': '9.9.9.9'}))
    assert not any('input' in e or 'output' in e for e in proxied)
    assert proxied[-1]['type'] == 'done'


def test_a_resent_request_returns_the_answer_without_running_again(client):
    key = str(uuid.uuid4())
    body = {'sessionId': 'http-idem-0001', 'userId': 'mikyung', 'message': '장보기 준비해 줘'}
    first = events_of(client.post('/api/chat', json=body, headers={'idempotency-key': key}))
    again = events_of(client.post('/api/chat', json=body, headers={'idempotency-key': key}))
    assert len(again) == 1 and again[0]['type'] == 'done'
    assert again[0]['result']['answer'] == first[-1]['result']['answer']


@pytest.mark.parametrize('body', [
    {'sessionId': 'bad', 'userId': 'mikyung', 'message': 'x'},
    {'sessionId': SESSION, 'userId': 'nobody', 'message': 'x'},
    {'sessionId': SESSION, 'userId': 'mikyung', 'message': ''},
    {'sessionId': SESSION, 'userId': 'mikyung', 'message': 'x' * 301},
    {'sessionId': SESSION, 'userId': 'mikyung', 'message': 'x', 'overrides': {'budget': 5}},
    {'sessionId': SESSION, 'userId': 'mikyung', 'message': 'x', 'overrides': {'evil': 1}},
    {'sessionId': SESSION, 'userId': 'mikyung', 'message': 'x', 'cart': [{'productId': 'a', 'quantity': 99}]},
])
def test_bad_chat_requests_are_refused_with_a_short_message(client, body):
    res = client.post('/api/chat', json=body)
    assert res.status_code == 400 and 'error' in res.json()


def test_bad_json_and_large_bodies_get_a_short_message_without_a_stack_trace(client):
    res = client.post('/api/chat', content='{not json', headers={'content-type': 'application/json'})
    assert res.status_code == 400 and res.json() == {'error': '요청 형식이 올바르지 않아요.'}
    assert client.post('/api/chat', content='x' * 20_000, headers={'content-type': 'application/json'}).status_code == 413


def test_the_rate_limit_answers_429(client):
    body = {'sessionId': SESSION, 'userId': 'mikyung', 'message': '안녕'}
    codes = [client.post('/api/chat', json=body).status_code for _ in range(appmod.PER_MINUTE + 1)]
    assert codes[-1] == 429 and codes[0] == 200


def test_feedback_can_be_saved_and_undone(client):
    pid = client.get(f'/api/users/mikyung/home?sessionId={SESSION}').json()['items'][0]['original']['productId']
    saved = client.post('/api/feedback', json={'sessionId': SESSION, 'userId': 'mikyung', 'type': 'exclude_product', 'productId': pid})
    assert saved.status_code == 200 and saved.json()['saved']
    assert client.post('/api/feedback', json={'sessionId': SESSION, 'userId': 'mikyung', 'type': 'nonsense'}).status_code == 400
    undone = client.post('/api/feedback/undo', json={'sessionId': SESSION, 'userId': 'mikyung', 'type': 'exclude_product', 'productId': pid})
    assert undone.status_code == 200
    assert client.post('/api/feedback/undo', json={'sessionId': SESSION, 'userId': 'mikyung', 'type': 'exclude_product', 'productId': pid}).status_code == 404


def test_admin_routes_need_the_admin_but_the_reading_screens_are_public_by_default(client):
    proxied = {'x-forwarded-for': '9.9.9.9'}
    assert client.post('/api/admin/tools/revoke', json={'tool': 'x'}, headers=proxied).status_code == 401
    assert client.post('/api/admin/events/price', json={}, headers=proxied).status_code == 401
    assert client.get('/api/admin/stats', headers=proxied).status_code == 200
    r = client.post('/api/admin/tools/revoke', json={'tool': 'x', 'revoked': True})
    assert r.status_code == 200 and 'x' in r.json()['revoked']
    assert 'x' not in client.post('/api/admin/tools/revoke', json={'tool': 'x', 'revoked': False}).json()['revoked']


def test_the_price_event_runs_through_the_same_stream(client):
    events = events_of(client.post('/api/admin/events/price', json={'sessionId': 'http-price-0001', 'userId': 'mikyung'}))
    assert any(e['type'] == 'event_detected' and e['simulated'] for e in events)
    assert events[-1]['type'] == 'done'


def test_the_inbox_accepts_an_event_once(client):
    payload = {'id': 'ev-http-1', 'sessionId': 'http-inbox-0001', 'userId': 'mikyung', 'productId': 'cj-40202711', 'newPrice': 12345}
    first = client.post('/api/admin/events/inbox', json=payload)
    again = client.post('/api/admin/events/inbox', json=payload)
    assert first.status_code == 202 and first.json() == {'accepted': True} and again.json() == {'accepted': False}
    assert client.post('/api/admin/events/inbox', json={**payload, 'id': 'bad id!'}).status_code == 400


def test_health_and_runs_and_security_headers(client):
    res = client.get('/api/health')
    assert res.status_code == 200 and res.json()['ok'] is True
    assert res.headers['x-content-type-options'] == 'nosniff' and res.headers['x-frame-options'] == 'SAMEORIGIN'
    runs = client.get(f'/api/runs?sessionId={SESSION}').json()
    assert runs['full'] is True and isinstance(runs['runs'], list)
    assert all('sessionId' not in r for r in runs['runs'])


def test_the_choices_the_screen_sends_back_are_accepted_by_the_api(client):
    """Buttons carry 'cutBase' and 'guests'; the API used to answer 400 to both."""
    for overrides in ({'budgetCut': 20, 'cutBase': 'cart'}, {'budget': 45000, 'guests': {'household': 4, 'adults': 2, 'children': 1}}):
        res = client.post('/api/chat', json={'sessionId': SESSION, 'userId': 'mikyung', 'message': '장보기 준비해 줘', 'overrides': overrides})
        assert res.status_code == 200
    bad = client.post('/api/chat', json={'sessionId': SESSION, 'userId': 'mikyung', 'message': '장보기 준비해 줘', 'overrides': {'cutBase': 'other'}})
    assert bad.status_code == 400
