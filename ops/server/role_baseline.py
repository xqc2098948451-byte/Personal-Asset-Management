"""Reconstruct sealed trial application files from a full Git clone, without site access."""
import argparse
import copy
import gzip
import hashlib
import io
import json
import os
import re
import stat
import tarfile
import subprocess
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
DATA = Path(__file__).with_suffix("")
COMMIT = r"[0-9a-f]{40}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(obj):
    return (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode("ascii")


def safe_path(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_./-]+", name)
            and all(piece not in ("", ".", "..") for piece in name.split("/")), f"invalid member path {name!r}")
    return name


def fingerprint(pin):
    return pin["sha256"] if isinstance(pin, dict) else pin


def checked(raw, pin, label):
    require(digest(raw) == fingerprint(pin), f"digest mismatch for {label}")
    if isinstance(pin, dict) and "size" in pin:
        require(len(raw) == pin["size"], f"size mismatch for {label}")
    return raw


def git(*args, data=None):
    return subprocess.run(["git", "-C", str(REPO), *args], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def blobs(objects):
    """Fetch all fixed Git objects in one process and retain unfiltered bytes."""
    ids = sorted(set(objects))
    require(all(re.fullmatch(COMMIT, oid) for oid in ids), "invalid Git blob identity")
    raw = git("cat-file", "--batch", data="".join(oid + "\n" for oid in ids).encode())
    result = {}
    pos = 0
    for oid in ids:
        end = raw.index(b"\n", pos)
        header = raw[pos:end].decode("ascii").split()
        require(len(header) == 3 and header[:2] == [oid, "blob"],
                f"Git blob unavailable in this clone: {oid}")
        stop = end + 1 + int(header[2])
        require(raw[stop:stop + 1] == b"\n", "invalid Git batch output")
        result[oid] = raw[end + 1:stop]
        pos = stop + 1
    require(pos == len(raw), "unexpected Git batch output")
    return result


class Baseline:
    def __init__(self):
        self.index = json.loads((DATA / "baseline.json").read_bytes())
        require(self.index["version"] == 1, "unknown baseline")
        self.manifests = {}
        self.external = {}
        self.contents = {}
        self.tree = {}

        base = self.index["base"]
        rc_bytes = checked((DATA / "common-rc.json").read_bytes(), base["manifest_sha256"], "common RC")
        rc = json.loads(rc_bytes)
        require(rc["source_commit"] == base["commit"] and re.fullmatch(COMMIT, base["commit"]), "RC commit")
        require(git("rev-parse", base["commit"] + "^{tree}").decode().strip() == rc["source_tree"], "RC tree")
        paths = {}
        for row in git("ls-tree", "-r", "-z", base["commit"], "--", "backend", "ops/server").split(b"\0"):
            if row:
                identity, name = row.split(b"\t", 1)
                mode, kind, oid = identity.decode().split()
                if mode in ("100644", "100755") and kind == "blob":
                    paths[name.decode()] = oid
        sources = json.loads((DATA / "sources.json").read_bytes())
        base_blobs = {r["path"]: paths[r["path"]] for r in rc["files"] if r["path"].startswith(("backend/", "ops/server/"))}
        objects = blobs([*base_blobs.values(), *(s["blob"] for s in sources.values() if "blob" in s)])
        for sha, source in sources.items():
            if "blob" in source:
                raw = objects[source["blob"]]
                if "eol" in source:
                    require(source["eol"] == "crlf", "unknown line ending")
                    raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            else:
                name = safe_path(source["archive"])
                raw = (DATA / name).read_bytes()
                if name.endswith(".gz"):
                    raw = gzip.decompress(raw)
            self.contents[sha] = checked(raw, sha, source)
        self.add(base["release"], "rc-manifest.json", rc_bytes)
        for row in rc["files"]:
            name, sha = safe_path(row["path"]), row["sha256"]
            if name.startswith(tuple(base["external_paths"])):
                self.external[f"{base['release']}/{name}"] = sha
            else:
                require(name.startswith(tuple(base["application_paths"])), "unclassified common RC member")
                raw = objects[base_blobs[name]] if name in base_blobs else self.contents[sha]
                self.add(base["release"], name, checked(raw, sha, name))

        for role, item in self.index["roles"].items():
            manifest = self.manifest(role)
            require(item["entry"] in manifest["files"], f"missing entry for {role}")
            self.add(item["release"], "manifest.json", packed(manifest))
            self.add_members(item["release"], manifest["files"])
        for item in self.index["extensions"].values():
            manifest = item["manifest"]
            require(manifest["base_rc_sha256"] == base["manifest_sha256"], "upstream common RC")
            self.add(item["root"], "manifest.json", checked(packed(manifest), item["sha256"], item["root"]))
            self.add_members(item["root"], manifest["python_files"])
            self.add_members(item["root"], manifest.get("static_files", {}))
        for item in self.index["links"].values():
            for name, pin in item["members"].items():
                if name in item.get("external", ()):
                    self.external[f"{item['root']}/{name}"] = pin
                else:
                    self.add_members(item["root"], {name: pin})
            if "manifest.json" in item.get("external", ()):
                self.external[f"{item['root']}/manifest.json"] = item["manifest_sha256"]
        self.ui = json.loads((DATA / "ui.json").read_bytes())
        ui = self.ui
        archive = checked((DATA / "ui-assets.tar.xz").read_bytes(), ui["archive_sha256"], "UI archive")
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tar:
            require(sorted(tar.getnames()) == sorted(ui["members"]), "unexpected UI archive members")
            for member in tar:
                pin = ui["members"][member.name]
                require(member.isfile() and member.size == pin["size"], "invalid UI archive member")
                with tar.extractfile(member) as stream:
                    self.add(ui["release"], member.name, checked(stream.read(), pin, member.name))
        html = self.tree[ui["release"] + "/index.html"].decode()
        current = {"index.html", *re.findall(r'(?:src|href)="/(assets/[\w.-]+)"', html)}
        require(current == set(ui["current"]) and current <= ui["members"].keys(), "UI entry assets")
        self.check_bindings()

    def add(self, root, member, raw):
        require("/" not in safe_path(root), "invalid release directory")
        key = f"{root}/{safe_path(member)}"
        require(key not in self.tree, f"duplicate member {key}")
        self.tree[key] = raw

    def add_members(self, root, pins):
        for name, pin in pins.items():
            self.add(root, name, checked(self.contents[fingerprint(pin)], pin, name))

    def manifest(self, role, seen=()):
        if role not in self.manifests:
            require(role not in seen, "cycle in role templates")
            item = self.index["roles"][role]
            if "template" in item:
                manifest = json.loads((DATA / safe_path(item["template"])).read_bytes())
            else:
                change = item["delta"]
                parent = change["parent"]
                manifest = {"files": {}} if parent == "empty" else copy.deepcopy(self.manifest(parent, (*seen, role)))
                for name in change["remove_fields"]:
                    del manifest[name]
                for name in change["remove_files"]:
                    del manifest["files"][name]
                manifest.update(change["fields"])
                manifest["files"].update(change["files"])
            checked(packed(manifest), item["manifest_sha256"], role)
            self.manifests[role] = manifest
        return self.manifests[role]

    def check_bindings(self):
        roles, extensions, links = (self.index[n] for n in ("roles", "extensions", "links"))
        base = self.index["base"]
        for role, m in self.manifests.items():
            if role == "backup":
                continue
            require(m["base_rc_sha256"] == base["manifest_sha256"] and
                    Path(m["base_release"]).name == base["release"], f"{role} common RC")
            proof = links["backup_proof"]
            require(m["backup_prior"]["manifest_sha256"] == proof["manifest_sha256"] and
                    Path(m["backup_prior"]["root"]).name == proof["root"], f"{role} backup proof")
            for key, prior in m["entries"].items():
                ext = extensions[key]
                require(prior["manifest_sha256"] == ext["sha256"] and Path(prior["root"]).name == ext["root"]
                        and prior["entry"] in ext["manifest"]["python_files"], f"{role} prior {key}")
        backup = self.manifests["backup"]
        wrapper = links["backup_wrapper"]
        upstream = roles["backup_dependency"]
        require(backup["upstream_manifest_sha256"] == upstream["manifest_sha256"] and
                backup["upstream_wrapper_sha256"] == wrapper["members"]["backup_runtime.py"], "backup binding")
        loader = self.contents[fingerprint(backup["files"]["backup_runtime.py"])]
        require(all(item.encode() in loader for item in (wrapper["root"], upstream["release"])), "backup loader paths")
        scheduler = extensions["scheduler"]["manifest"]
        require(scheduler["source05_manifest_sha256"] == extensions["source05"]["sha256"] and
                Path(scheduler["source05_provider"]).name == extensions["source05"]["root"], "scheduler provider")

    def report(self):
        return {
            "role_members": {k: len(v["files"]) for k, v in self.manifests.items()},
            "role_manifests": {k: v["manifest_sha256"] for k, v in self.index["roles"].items()},
            "software_files_including_manifests": len(self.tree),
            "external_fingerprints": len(self.external),
            "ui_current_files": self.ui["current"],
            "ui_retained_hashed_assets": len(self.ui["members"]) - len(self.ui["current"]),
        }


def mode_for(name, directory, readonly_release, public_release):
    if name.split("/", 1)[0] == public_release:
        return 0o755 if directory else 0o644
    frozen = name.split("/", 1)[0] == readonly_release
    if directory:
        return 0o500 if frozen else 0o700
    return 0o400 if frozen else 0o600


def output_files(directory, files, readonly_release=None, public_release=None):
    """Stage verified bytes under the same parent. The destination must be new."""
    directory = directory.absolute()
    require(directory.parent.is_dir() and not directory.exists() and not directory.is_symlink(),
            "destination must be a new directory under an existing parent")
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "output"
        stage.mkdir()
        for name, raw in files.items():
            path = stage / safe_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(raw)
        if os.name == "posix":
            for path in sorted(stage.rglob("*"), key=lambda p: len(p.parts), reverse=True):
                path.chmod(mode_for(path.relative_to(stage).as_posix(), path.is_dir(), readonly_release, public_release))
            stage.chmod(0o700)
        verify_tree(stage, files, readonly_release, public_release)
        stage.rename(directory)


def verify_tree(directory, files, readonly_release=None, public_release=None):
    require(directory.is_dir() and not directory.is_symlink(), "invalid reconstructed directory")
    seen = set()
    parents = {p.as_posix() for name in files for p in Path(name).parents}
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "symlink in reconstructed directory")
        name = path.relative_to(directory).as_posix()
        if os.name == "posix":
            require(stat.S_IMODE(path.stat().st_mode) == mode_for(name, path.is_dir(), readonly_release, public_release),
                    f"unexpected reconstructed permissions {name}")
        if path.is_dir():
            require(name in parents, f"unexpected reconstructed directory {name}")
        else:
            require(path.is_file() and name in files and path.read_bytes() == files[name],
                    f"unexpected or changed reconstructed member {name}")
            seen.add(name)
    require(seen == set(files), "missing reconstructed member")


def merge_source(live, before, after):
    """Apply only the reviewed Git delta to the role's own preimage."""
    if before == after:
        raise ValueError("no source change")
    if live == before:
        return after
    crlf = b"\r\n" in live
    require(not crlf or b"\n" not in live.replace(b"\r\n", b""), "mixed deployed line endings require manual review")
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / name for name in ("live.py", "before.py", "after.py")]
        for path, body in zip(paths, (live, before, after), strict=True):
            require(b"\0" not in body, "binary source delta")
            path.write_bytes(body.replace(b"\r\n", b"\n"))
        result = subprocess.run(["git", "merge-file", "-p", *map(str, paths)], capture_output=True)
    require(result.returncode == 0, "source delta conflicts with the deployed role; review the live preimage")
    return result.stdout.replace(b"\n", b"\r\n") if crlf else result.stdout


def source_at(commit, name):
    info = git("ls-tree", "-z", commit, "--", name)
    if not info:
        return None
    entry, path = info.rstrip(b"\0").split(b"\t", 1)
    mode, kind, oid = entry.decode().split()
    require(mode in ("100644", "100755") and kind == "blob" and path.decode() == name, "invalid source file")
    return git("cat-file", "blob", oid)


def candidate(baseline, plan):
    role = plan["role"]
    item = baseline.index["roles"][role]
    require(item["manifest_sha256"] == plan["manifest_sha256"], "role manifest preimage mismatch")
    manifest = copy.deepcopy(baseline.manifest(role))
    changes = plan["changes"]
    require(isinstance(changes, dict) and changes, "expected a non-empty member change map")
    for commit in (plan["before"], plan["after"]):
        require(re.fullmatch(COMMIT, commit) and git("rev-parse", commit + "^{commit}").decode().strip() == commit,
                "source commits must be full immutable commit IDs")
    payload = {name: baseline.contents[fingerprint(pin)] for name, pin in manifest["files"].items()}
    receipt = {}
    for member, change in changes.items():
        safe_path(member)
        source = safe_path(change["source"])
        require(member.endswith(".py") and source.startswith(("backend/pam/", "ops/server/"))
                and source.endswith(".py"), "expected a Python member and a repository source path")
        old = change["old_sha256"]
        live = payload.get(member)
        before = source_at(plan["before"], source)
        after = source_at(plan["after"], source)
        require(after is not None, "source removed: review loader and package fallback before deleting a member")
        if live is None:
            package, separator, _ = member.partition("/")
            require(separator and source == "backend/pam/" + member
                    and any(n.startswith(package + "/") for n in manifest["files"]),
                    "new overlay requires an existing role package and matching application source")
            base_root = baseline.index["base"]["release"]
            live = baseline.tree.get(f"{base_root}/{source}")
        if live is None:
            require(old is None and before is None, "new source requires absence from the role, common RC and source preimage")
            merged = after
        else:
            checked(live, old, member)
            require(before is not None, "missing Git preimage for the deployed member")
            merged = merge_source(live, before, after)
        require(merged != live, f"no change to deployed member {member}")
        compile(merged, member, "exec", dont_inherit=True)
        new_sha = digest(merged)
        payload[member] = merged
        pin = manifest["files"].get(member, next(iter(manifest["files"].values())))
        manifest["files"][member] = dict(sha256=new_sha, size=len(merged)) if isinstance(pin, dict) else new_sha
        receipt[member] = dict(source=source, before=old, after=new_sha)
    payload["manifest.json"] = packed(manifest)
    record = dict(role=role, status="OFFLINE_CANDIDATE", original_release=item["release"],
                  original_manifest_sha256=item["manifest_sha256"], candidate_manifest_sha256=digest(payload["manifest.json"]),
                  source_before=plan["before"], source_after=plan["after"], changes=receipt)
    return {"receipt.json": packed(record), **{"release/" + name: raw for name, raw in payload.items()}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify", help="verify compiled source mappings; optionally verify reconstructed bytes")
    verify.add_argument("--tree", type=Path)
    restore = commands.add_parser("restore", help="restore software to a new local directory")
    restore.add_argument("output", type=Path)
    update = commands.add_parser("candidate", help="apply reviewed Git source deltas to one role offline")
    update.add_argument("plan", type=Path)
    update.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        baseline = Baseline()
        if args.command == "candidate":
            files = candidate(baseline, json.loads(args.plan.read_bytes()))
            output_files(args.output, files)
            print(files["receipt.json"].decode(), end="")
        else:
            readonly_release = baseline.index["links"]["backup_proof"]["root"]
            if args.command == "restore":
                output_files(args.output, baseline.tree, readonly_release, baseline.ui["release"])
            elif args.tree:
                verify_tree(args.tree, baseline.tree, readonly_release, baseline.ui["release"])
            print(packed(baseline.report()).decode(), end="")
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        cli.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
