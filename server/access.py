"""Who may see admin data and full traces, and what an ordinary visitor receives (port of access.js)."""
import os

LOOPBACK = {'127.0.0.1', '::1', '::ffff:127.0.0.1'}


def is_admin(request, token=None):
    token = token if token is not None else os.environ.get('ADMIN_TOKEN')
    if token:
        return request.headers.get('x-admin-token') == token
    host = request.client.host if request.client else None
    return host in LOOPBACK and not request.headers.get('x-forwarded-for')


PUBLIC_KEYS = ['type', 'runId', 'step', 'at', 'workerId', 'label', 'attempt', 'latencyMs', 'intent', 'tool', 'taskId', 'status', 'stage', 'accepted', 'dropped', 'model', 'provider', 'mode', 'shape', 'changed', 'skipped']


def public_event(event):
    if event.get('type') == 'done':
        return {'type': 'done', 'runId': event.get('runId'), 'at': event.get('at'), 'result': event.get('result')}
    if event.get('type') == 'failed':
        return {'type': 'failed', 'status': event.get('status') or 'failed', 'code': event.get('code') or 'run_error', 'next': event.get('next') or 'retry', 'at': event.get('at'), 'error': '잠시 문제가 생겼어요. 다시 시도해 주세요.'}
    return {k: event[k] for k in PUBLIC_KEYS if k in event}
