"""Bounded retry for explicitly read-only startup checks."""
from time import sleep

from pam.jobs.collection_diagnostics import error_code


def retry_read_probe(probe, *, phase):
    for attempt in range(3):
        try:
            result = probe()
        except Exception as exc:
            if error_code(exc) != 'DB_LOCKED':
                raise
            state = 'RETRY' if attempt < 2 else 'FAILED'
            print(f'PAM startup phase={phase} state={state} code=DB_LOCKED attempt={attempt + 1}', flush=True)
            if attempt == 2:
                raise
            sleep(0.25 * (attempt + 1))
        else:
            if attempt:
                print(f'PAM startup phase={phase} state=RECOVERED attempt={attempt + 1}', flush=True)
            return result
