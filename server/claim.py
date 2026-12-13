"""One event, one server: a file made exclusively, which only one can create (port of claim.js)."""
import os
import time


def claim(directory, id_, stale_ms=10 * 60_000):
    os.makedirs(directory, exist_ok=True)
    done = os.path.join(directory, f'{id_}.done')
    lock = os.path.join(directory, f'{id_}.lock')
    if os.path.exists(done):
        return {'done': True}
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        try:
            age = time.time() * 1000 - os.stat(lock).st_mtime * 1000
        except OSError:
            return None
        if age < stale_ms:
            return None
        try:
            os.remove(lock)
        except OSError:
            pass
        return claim(directory, id_, stale_ms)

    def finish():
        open(done, 'w').close()
        try:
            os.remove(lock)
        except OSError:
            pass

    def release():
        try:
            os.remove(lock)
        except OSError:
            pass
    return {'done': False, 'finish': finish, 'release': release}
