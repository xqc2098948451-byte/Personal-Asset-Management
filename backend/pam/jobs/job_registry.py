"""Declarative binding of reviewed job keys to handler factories."""

from dataclasses import dataclass
from functools import partial
from collections.abc import Callable, Iterable


@dataclass(frozen=True)
class JobSpec:
    key: str
    factory: Callable
    interval_seconds: int | None = None


class JobRegistry:
    def __init__(self, specs: Iterable[JobSpec]):
        self.specs = tuple(specs)
        self.keys = frozenset(spec.key for spec in self.specs)
        if len(self.keys) != len(self.specs):
            raise ValueError('Duplicate job key.')

    def bind(self, *args, wrap=None, **kwargs):
        handlers = {}
        for spec in self.specs:
            handler = spec.factory(*args, **kwargs)
            if not callable(handler):
                raise ValueError(f'Job handler is not callable: {spec.key}')
            handlers[spec.key] = wrap(handler) if wrap is not None else handler
        return handlers

    @staticmethod
    def require_exact(handlers, keys, error):
        if set(handlers) != set(keys):
            raise ValueError(error)
        return handlers


def bound_job(key, handler):
    return JobSpec(key, partial(_identity, handler))


def _identity(handler):
    return handler


def register_disabled(specs, *, start_at, version_bindings, config_version, mismatch):
    from pam.core.transactions import run_short_write
    from .models import JobDefinition
    from .scheduler import _versions

    def save():
        _versions(version_bindings)
        definitions = {}
        for key, interval, config in specs():
            values = dict(handler_key=key, enabled=False, config_version=config_version,
                          config=config, version_bindings=dict(version_bindings), start_at=start_at,
                          interval_seconds=interval, missed_policy='LATEST', misfire_grace_seconds=120,
                          max_attempts=3)
            definition = JobDefinition.objects.filter(job_key=key).first()
            if definition is None:
                definition = JobDefinition.objects.create(job_key=key, **values)
            elif any(getattr(definition, name) != value for name, value in values.items()):
                raise ValueError(mismatch)
            definitions[key] = definition
        return definitions

    return run_short_write(save)
