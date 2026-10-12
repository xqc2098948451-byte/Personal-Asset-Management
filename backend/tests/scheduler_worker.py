"""Subprocess-only dummy fixture. Never registered in the application runtime."""

import os
from pathlib import Path
import sys
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pam.config.settings")
import django
django.setup()

from pam.jobs.models import JobDefinition, SystemSetting
from pam.jobs.scheduler import BatchResult, JobOutcome, SchedulerRuntime, commit_batch


def main():
    mode, ready, logfile = sys.argv[1:]
    marker = Path(ready)
    def fixture(context):
        def publish_one():
            _, created = SystemSetting.objects.get_or_create(key="fixture.one", defaults={"value": {}})
            return BatchResult(accepted=int(created))
        commit_batch(context, "one", {"cursor": 1}, publish_one)
        marker.write_text("CHECKPOINT_COMMITTED", encoding="utf-8")
        if mode == "crash":
            while True:
                time.sleep(0.1)
        def publish_two():
            _, created = SystemSetting.objects.get_or_create(key="fixture.two", defaults={"value": {}})
            return BatchResult(accepted=int(created))
        commit_batch(context, "two", {"cursor": 2}, publish_two)
        return JobOutcome(complete=True)
    runtime = SchedulerRuntime(handlers={"fixture": fixture}, ttl_seconds=4, heartbeat_seconds=1, log_path=logfile)
    if mode == "crash":
        runtime.run()
    else:
        runtime.prepare()
        try:
            for definition_id in JobDefinition.objects.values_list("id", flat=True):
                runtime._execute_pending(definition_id)
        finally:
            runtime.close()


if __name__ == "__main__":
    main()
