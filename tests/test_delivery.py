import ast
import io
import json
import zipfile
from pathlib import Path

import pytest

from tools import core_gate, package


def test_board_sources_avoid_micropython_incompatible_forms() -> None:
    """CPython accepts a tuple of prefixes; MicroPython raises TypeError instead."""
    offenders: list[str] = []
    for path in sorted((package.ROOT / "sixpoint").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("startswith", "endswith")
                and node.args
                and isinstance(node.args[0], ast.Tuple)
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_package_is_reproducible_and_only_locked_assets_ship() -> None:
    first = package.build()
    assert first == package.build()
    package.verify(first)
    with zipfile.ZipFile(io.BytesIO(first)) as z:
        assert all(
            "fixture" not in n and "site.json" not in n and "main.py" not in n
            for n in z.namelist()
        )
        assert (
            z.read("sixpoint_app/mp_deployment_source/dict.txt")
            == (package.SOURCE / "mp_deployment_source/dict.txt").read_bytes()
        )
    bad = io.BytesIO(first)
    with zipfile.ZipFile(bad, "a") as z:
        z.writestr("sixpoint_app/site.json", "{}")
    with pytest.raises(ValueError, match="members"):
        package.verify(bad.getvalue())


def test_tampered_asset_hash_and_missing_lock_record_fail(tmp_path: Path) -> None:
    manifest = json.loads((package.ROOT / "assets.lock.json").read_bytes())
    lock = tmp_path / "lock.json"
    manifest["files"][0]["sha256"] = "0" * 64
    lock.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="mismatch"):
        package.assets(package.SOURCE, lock)
    manifest["files"].pop(0)
    lock.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="missing"):
        package.assets(package.SOURCE, lock)


@pytest.mark.parametrize(
    "mode", ["missing", "unmeasured", "zero", "partial", "empty", "arcs"]
)
def test_core_gate_fails_closed(tmp_path: Path, mode: str) -> None:
    sample = {
        "summary": {"num_branches": 2, "covered_branches": 2, "missing_branches": 0},
        "missing_branches": [],
        "executed_branches": [[1, 2], [1, 3]],
    }
    files = {n: json.loads(json.dumps(sample)) for n in core_gate.CORE}
    entry = files["sixpoint/timing.py"]
    if mode == "missing":
        files.pop("sixpoint/arbiter.py")
    elif mode == "zero":
        entry["summary"]["num_branches"] = 0
    elif mode == "partial":
        entry["summary"]["covered_branches"] = 1
    elif mode == "empty":
        entry["executed_branches"] = []
    elif mode == "arcs":
        entry["missing_branches"] = [[1, 3]]
    p = tmp_path / "cov.json"
    p.write_text(
        json.dumps({"meta": {"branch_coverage": mode != "unmeasured"}, "files": files})
    )
    with pytest.raises((KeyError, ValueError)):
        core_gate.check(p)


def test_field_inputs_frozen_and_unchanged() -> None:
    root = package.ROOT
    if not (root / "fixtures/field/frame_141.png").exists():
        pytest.skip("field photographs are kept out of the repository")
    labels = json.loads((root / "fixtures/field/frame_141.labels.json").read_bytes())
    frozen = json.loads((root / "evidence/qa/frame_141.frozen.json").read_bytes())
    for name, key in [
        (labels["image"], "sha256"),
        (labels["annotated_reference"], "annotated_reference_sha256"),
    ]:
        assert package.sha((root / "fixtures/field" / name).read_bytes()) == labels[key]
    assert all(p["roi"] is None for p in labels["points"])
    assert (
        package.sha((root / frozen["candidate_path"]).read_bytes())
        == frozen["candidate_sha256"]
    )
    assert (
        all(p["review_status"] == "frozen" for p in frozen["points"])
        and len(frozen["points"]) == 6
    )
