"""The plan controls execution: a task runs only when the scheduler finds its dependencies finished (port of scheduler.js)."""
import asyncio

from .policy import PolicyError

SATISFIED = ['succeeded', 'reused', 'skipped']
TERMINAL = [*SATISFIED, 'failed', 'blocked']


def validate_plan(tasks, handlers=None):
    ids = set()
    for t in tasks:
        if not t.get('taskId') or t['taskId'] in ids:
            raise PolicyError('invalid_plan', f"작업 ID 중복 또는 없음: {t.get('taskId')}")
        ids.add(t['taskId'])
        if handlers is not None and t['status'] == 'pending' and t['taskId'] not in handlers:
            raise PolicyError('invalid_plan', f"실행할 수 없는 작업: {t['taskId']}")
    for t in tasks:
        for d in t['dependsOn']:
            if d not in ids:
                raise PolicyError('invalid_plan', f"{t['taskId']}의 선행 작업이 없음: {d}")
    by_id = {t['taskId']: t for t in tasks}
    done, open_ = set(), set()

    def visit(i):
        if i in done:
            return
        if i in open_:
            raise PolicyError('invalid_plan', f'순환 의존: {i}')
        open_.add(i)
        for d in by_id[i]['dependsOn']:
            visit(d)
        open_.discard(i)
        done.add(i)
    for t in tasks:
        visit(t['taskId'])


async def schedule(tasks, handlers, set_status, on_revision, max_tasks=10):
    """`tasks` is the run's live dict of task id to task."""
    validate_plan(list(tasks.values()), handlers)

    def revise(added, reason=None):
        nxt = [*tasks.values(), *added]
        if len(nxt) > max_tasks:
            raise PolicyError('budget', f'계획의 작업 상한 {max_tasks}개')
        validate_plan(nxt, handlers)
        for t in added:
            tasks[t['taskId']] = t
        on_revision(added, reason)

    while True:
        pending = [t for t in tasks.values() if t['status'] == 'pending']
        if not pending:
            return

        def finished(i):
            return tasks[i]['status'] in TERMINAL

        def usable(t, i):
            return tasks[i]['status'] in SATISFIED or i in (t.get('tolerates') or [])
        blocked = [t for t in pending if all(finished(d) for d in t['dependsOn']) and not all(usable(t, d) for d in t['dependsOn'])]
        for t in blocked:
            set_status(t['taskId'], 'blocked', {'reason': '선행 작업 실패: ' + ', '.join(d for d in t['dependsOn'] if not usable(t, d))})
        if blocked:
            continue
        ready = [t for t in pending if all(finished(d) and usable(t, d) for d in t['dependsOn'])]
        if not ready:
            raise PolicyError('invalid_plan', '실행 가능한 작업이 없음: ' + ', '.join(t['taskId'] for t in pending))

        async def run_one(t):
            try:
                await handlers[t['taskId']](revise)
                status = tasks[t['taskId']]['status']
                if status in ('pending', 'running'):
                    set_status(t['taskId'], 'succeeded')
            except BaseException as error:
                if tasks[t['taskId']]['status'] not in TERMINAL:
                    set_status(t['taskId'], 'failed', {'errorType': getattr(error, 'errorType', 'error')})
                raise
        results = await asyncio.gather(*(run_one(t) for t in ready), return_exceptions=True)
        failure = next((r for r in results if isinstance(r, BaseException)), None)
        if failure:
            for t in tasks.values():
                if t['status'] == 'pending':
                    set_status(t['taskId'], 'blocked', {'reason': '앞 단계가 실패해 실행을 멈춤'})
            raise failure
