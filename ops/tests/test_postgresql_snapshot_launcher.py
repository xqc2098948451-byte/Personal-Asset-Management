import ast
import unittest

from ops.server import postgresql_observer_adapters


class SnapshotWriteGuardTests(unittest.TestCase):
    def test_guard_forwards_transaction_options_and_rechecks_at_execution(self):
        source = b"""
    write=display_snapshots.run_short_write
    def guarded_write(operation):
        def checked_operation():
            guard(runtime)
            return operation()
        return write(checked_operation)
    display_snapshots.run_short_write=guarded_write
"""
        # Execute the actual transformed launcher block, including its guard.
        fixed = postgresql_observer_adapters.snapshot_write_guard_source(source)
        tree = ast.parse(b"def install(display_snapshots, guard, runtime):\n" + fixed)
        namespace = {}
        exec(compile(tree, "snapshot_runtime.py", "exec"), namespace)
        events = []

        def write(mutation, *, operation):
            events.append(operation)
            return mutation()

        class SnapshotModule:
            run_short_write = staticmethod(write)

        module = SnapshotModule()
        namespace["install"](module, lambda runtime: events.append(runtime), "guard")
        self.assertEqual(module.run_short_write(lambda: "published", operation="display_publish"), "published")
        self.assertEqual(events, ["display_publish", "guard"])

        def stopped(runtime):
            raise SystemExit(0)

        module.run_short_write = write
        namespace["install"](module, stopped, None)
        with self.assertRaises(SystemExit):
            module.run_short_write(lambda: self.fail("write reached after STOP"), operation="display_reserve")
