"""Regression coverage for the sealed 2026-11-22 role baselines. Runs offline."""
import json
import tempfile
import unittest
from pathlib import Path

from ops.server import role_baseline as rb


BEFORE = "e14a999a76062b1c28f7d9058c2c21ff53588326"
AFTER = "82644997e5e6d9da9b0afe455210d02776f871b3"


class RoleBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = rb.Baseline()

    def plan(self):
        role = "scheduler"
        members = ("api/system_health.py", "api/collection_lane_health.py")
        b = self.baseline
        return dict(role=role, manifest_sha256=b.index["roles"][role]["manifest_sha256"], before=BEFORE, after=AFTER,
                    changes={member: dict(source="backend/pam/" + member, old_sha256=rb.fingerprint(b.manifest(role)["files"][member]))
                             for member in members})

    def test_independent_member_counts_and_external_boundaries(self):
        baseline = self.baseline
        self.assertEqual(baseline.report()["role_members"], {
            "web": 353, "scheduler": 351, "display_snapshots": 353, "intraday_reference": 339,
            "backup": 3, "backup_dependency": 351, "backup_finish": 328, "monitor": 328,
        })
        common = baseline.index["base"]["release"]
        self.assertEqual(sum(k.startswith(common + "/backend/") for k in baseline.tree), 257)
        self.assertFalse(any(k.startswith(common + "/docs/") for k in baseline.tree))
        self.assertTrue(any(k.endswith(".body") for k in baseline.external))
        proof = baseline.index["links"]["backup_proof"]["root"]
        self.assertIn(proof + "/runtime.py", baseline.external)
        self.assertNotIn(proof + "/runtime.py", baseline.tree)

    def test_ui_keeps_old_assets_and_serves_the_pinned_current_entry(self):
        b = self.baseline
        self.assertEqual(len(b.ui["members"]), 15)
        self.assertEqual(b.report()["ui_retained_hashed_assets"], 12)
        html = b.tree[b.ui["release"] + "/index.html"]
        for member, pin in b.ui["members"].items():
            self.assertEqual(rb.digest(b.tree[b.ui["release"] + "/" + member]), pin["sha256"])
            if member != "index.html":
                self.assertEqual(member.encode() in html, member in b.ui["current"])

    def test_candidate_uses_specific_role_preimage_and_existing_git_delta(self):
        baseline, plan = self.baseline, self.plan()
        files = rb.candidate(baseline, plan)
        receipt = json.loads(files["receipt.json"])
        candidate = json.loads(files["release/manifest.json"])
        self.assertEqual(receipt["original_manifest_sha256"], plan["manifest_sha256"])
        self.assertEqual(receipt["candidate_manifest_sha256"], rb.digest(files["release/manifest.json"]))
        for member in plan["changes"]:
            self.assertEqual(files["release/" + member], rb.source_at(AFTER, "backend/pam/" + member))
        for member in set(baseline.manifest("scheduler")["files"]) - plan["changes"].keys():
            self.assertEqual(candidate["files"][member], baseline.manifest("scheduler")["files"][member])
        self.assertEqual(rb.digest(rb.packed(baseline.manifest("scheduler"))), plan["manifest_sha256"])

    def test_new_member_requires_proven_absence_and_explicit_role_package(self):
        plan = self.plan()
        member = "api/bond_maturities.py"
        plan.update(before="b30eb1600f206ef33e2a92eba4c087d810c90351", after="f05027062c465cb751bb8e2a71846966963d6d46",
                    changes={member: dict(source="backend/pam/" + member, old_sha256=None)})
        files = rb.candidate(self.baseline, plan)
        self.assertEqual(files["release/" + member], rb.source_at(plan["after"], "backend/pam/" + member))
        self.assertNotIn(member, self.baseline.manifest("scheduler")["files"])
        plan["changes"][member]["old_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "requires absence"):
            rb.candidate(self.baseline, plan)

    def test_rejects_wrong_role_stale_member_and_overlapping_change(self):
        plan = self.plan()
        plan["role"] = "web"
        with self.assertRaisesRegex(ValueError, "role manifest preimage mismatch"):
            rb.candidate(self.baseline, plan)
        plan["role"] = "scheduler"
        plan["changes"]["api/system_health.py"]["old_sha256"] = "1" * 64
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            rb.candidate(self.baseline, plan)
        with self.assertRaisesRegex(ValueError, "conflicts"):
            rb.merge_source(b"a=4\n", b"a=1\n", b"a=3\n")

    def test_preserves_independent_live_only_lines_and_deployed_line_endings(self):
        before = b"def original():\n    return 1\n\n\n\n\ndef site():\n    return 0\n"
        live = before.replace(b"return 0", b"return 12").replace(b"\n", b"\r\n")
        self.assertEqual(rb.merge_source(live, before, before.replace(b"return 1", b"return 3")),
                         live.replace(b"return 1\r", b"return 3\r"))

    def test_directory_readback_rejects_missing_changed_and_unlisted_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "rebuilt"
            expected = {"release/entry.py": b"pass\n"}
            rb.output_files(root, expected)
            rb.verify_tree(root, expected)
            with self.assertRaisesRegex(ValueError, "new directory"):
                rb.output_files(root, expected)
            extra = root / "extra"
            extra.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "unexpected"):
                rb.verify_tree(root, expected)
            extra.unlink()
            member = root / "release/entry.py"
            member.write_bytes(b"return\n")
            with self.assertRaisesRegex(ValueError, "changed"):
                rb.verify_tree(root, expected)
            member.unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                rb.verify_tree(root, expected)


if __name__ == "__main__":
    unittest.main()
