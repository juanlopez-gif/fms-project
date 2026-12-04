"""Authenticate two independent rounds and apply a reviewed isolated revision."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from fms.orchestration.schemas import ReviewReport
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, locked
from fms.orchestration.supervisor import Supervisor


BASE = Path(__file__).resolve().parent
ROLE_ORDER = ("math_verifier", "simulation_verifier") * 2


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def git(root, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=root, text=True).strip()


def reviews(state, block, tree, candidate, paths, *, rounds=2):
    source = Supervisor(tree)
    command_state = source._read()
    reports = []
    owners = set()
    for index, (role, path) in enumerate(zip(ROLE_ORDER[:2 * rounds], paths, strict=True)):
        path = path.resolve()
        assert path.is_relative_to(tree / "artifacts")
        report = ReviewReport.model_validate_json(path.read_text())
        session = report.reviewer_session_id
        registered = [row for row in state["sessions"] if row["session"] == session]
        assert session not in owners and registered
        registration = registered[-1]
        assert registration["block"] == block and registration["role"] == role
        assert registration["round"] == index // 2 + 1
        assert report.task_id == candidate["task_id"] and report.snapshot == candidate["snapshot"]
        assert report.backend_kind == "host" and report.role == role
        assert report.verdict == "pass" and report.checks_executed
        assert all(finding.status == "resolved" for finding in report.findings)
        source._check_receipts(command_state, report.checks_executed, candidate["snapshot"], session)
        outputs = source._manifest(report.evidence_paths)
        for check_id in report.checks_executed:
            check = command_state["commands"][check_id]
            for name, expected in check.get("output_artifacts", {}).items():
                assert digest(tree / name) == expected, name
        reports.append(dict(role=role, round=registration["round"], session=session, path=str(path),
                            sha256=digest(path), receipts=report.checks_executed, evidence=outputs))
        owners.add(session)
    return reports


def qualify(state, block, candidate, report_paths, *, rounds=2):
    tree = Path(state[candidate.get("tree", "worktree")])
    assert snapshot(tree) == candidate["snapshot"]
    assert git(tree, "rev-parse", "HEAD") == candidate["commit"] and not git(tree, "status", "--porcelain")
    source = Supervisor(tree)
    command_state = source._read()
    source._check_receipts(command_state, candidate["engineering_receipts"], candidate["snapshot"], "/root")
    for check_id in candidate["engineering_receipts"]:
        record = command_state["commands"][check_id]
        for name, expected in record.get("output_artifacts", {}).items():
            assert digest(tree / name) == expected, name
    return dict(block=block, candidate=candidate,
                reviews=reviews(state, block, tree, candidate, report_paths, rounds=rounds))


def replace(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def integrate(state, block, gate_path, decision_path):
    candidate = state[block]["candidate"]
    gate, decision = read(gate_path), read(decision_path)
    assert qualify(state, block, candidate, [Path(item["path"]) for item in gate["reviews"]]) == gate
    assert decision["integration_authorized"] is True and decision["block"] == block
    assert decision["snapshot"] == candidate["snapshot"] and decision["review_gate_sha256"] == digest(gate_path)
    root, tree = Path(state["root"]), Path(state[candidate.get("tree", "worktree")])
    destination = BASE / f"{block}_integration.json"
    assert not destination.exists() and snapshot(root) == candidate["base_snapshot"]
    assert all(digest(root / path) == saved for path, saved in state["protected_files"].items())
    names = git(tree, "diff", "--no-renames", "--name-status", candidate["base_commit"], "HEAD")
    assert names
    changes = []
    for entry in names.splitlines():
        kind, name = entry.split("\t", 1)
        source, target = tree / name, root / name
        assert kind in {"A", "M"} and source.is_file() and target.resolve().is_relative_to(root)
        assert target.exists() == (kind == "M") and name not in state["protected_files"]
        changes.append(dict(path=name, before=digest(target) if kind == "M" else None, after=digest(source)))
    previous = BASE / f"{block}_prior_source"
    subprocess.run(["git", "worktree", "add", "--detach", str(previous), candidate["base_commit"]],
                   cwd=tree, check=True)
    assert snapshot(previous) == candidate["base_snapshot"]
    record = dict(status="prepared", candidate=candidate, files=changes, prior_source=str(previous),
                  decision_sha256=digest(decision_path), review_gate_sha256=digest(gate_path))
    atomic_json(destination, record)
    applied = []
    try:
        for item in changes:
            target = root / item["path"]
            assert (digest(target) if target.exists() else None) == item["before"]
            replace(tree / item["path"], target)
            applied.append(item)
            assert digest(target) == item["after"]
        assert snapshot(root) == candidate["snapshot"]
        assert all(digest(root / path) == saved for path, saved in state["protected_files"].items())
    except BaseException:
        for item in reversed(applied):
            if item["before"] is None:
                (root / item["path"]).unlink()
            else:
                replace(previous / item["path"], root / item["path"])
        atomic_json(destination, dict(record, status="rolled_back"))
        raise
    atomic_json(destination, dict(record, status="integrated", finished_at=time.time()))
    state[block].update(status="integrated", integration_receipt=str(destination))
    atomic_json(BASE / "checkpoint.json", state)
    print(f"Integrated {len(changes)} files at {candidate['snapshot']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_subparsers(dest="action", required=True)
    gate = group.add_parser("gate")
    release = group.add_parser("integrate")
    public = group.add_parser("public-round", help="authenticate the first certification round before opening holdout inputs")
    for sub in (gate, release):
        sub.add_argument("--block", choices=("animation", "certification"), required=True)
        sub.add_argument("--gate", type=Path, required=True)
    gate.add_argument("--reviews", nargs=4, type=Path, required=True)
    release.add_argument("--decision", type=Path, required=True)
    public.add_argument("--out", type=Path, required=True)
    public.add_argument("--reviews", nargs=2, type=Path, required=True)
    args = parser.parse_args()
    with locked(BASE / "integration_window"):
        state = read(BASE / "checkpoint.json")
        if args.action == "public-round":
            assert not args.out.exists()
            candidate = state["certification"]["candidate"]
            evidence = qualify(state, "certification", candidate, args.reviews, rounds=1)
            atomic_json(args.out, evidence)
            state["certification"]["public_round_1"] = dict(snapshot=candidate["snapshot"], evidence=str(args.out.resolve()),
                                                            sha256=digest(args.out))
            atomic_json(BASE / "checkpoint.json", state)
            print(digest(args.out))
        elif args.action == "gate":
            assert not args.gate.exists()
            evidence = qualify(state, args.block, state[args.block]["candidate"], args.reviews)
            atomic_json(args.gate, evidence)
            print(digest(args.gate))
        else:
            integrate(state, args.block, args.gate, args.decision)


if __name__ == "__main__":
    main()
