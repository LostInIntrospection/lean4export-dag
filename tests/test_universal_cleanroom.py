"""Tests for universal --comparator-json support, plain .ndjson streaming, and cleanroom export/verify."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest
import zstandard as zstd

from lean4export_dag import cli
from lean4export_dag.cleanroom import (
    export_cleanroom_bundle,
    load_comparator_manifests,
    verify_cleanroom_bundle,
)
from lean4export_dag.stream import compute_statement_cone_checked


def _sample_project_records(include_simp_leak: bool = False) -> list[dict]:
    records = [
        {"meta": {"exporter": {"name": "lean4export", "version": "3.1.0"}}},
        {"in": 1, "str": {"pre": 0, "str": "propext"}},
        {"in": 2, "str": {"pre": 0, "str": "Classical"}},
        {"in": 3, "str": {"pre": 2, "str": "choice"}},
        {"in": 4, "str": {"pre": 0, "str": "CryptoDefs"}},
        {"in": 5, "str": {"pre": 4, "str": "QWordRAM"}},
        {"in": 6, "str": {"pre": 5, "str": "mk"}},
        {"in": 7, "str": {"pre": 0, "str": "Challenge"}},
        {"in": 8, "str": {"pre": 7, "str": "Machine"}},
        {"in": 9, "str": {"pre": 8, "str": "main_thm"}},
        {"in": 10, "str": {"pre": 0, "str": "Mathlib"}},
        {"in": 11, "str": {"pre": 10, "str": "Matrix"}},
        {"in": 12, "str": {"pre": 11, "str": "det"}},
        {"in": 13, "str": {"pre": 7, "str": "Paper1"}},
        {"in": 14, "str": {"pre": 13, "str": "p1_thm"}},
        {"in": 15, "str": {"pre": 4, "str": "cost_simp_1"}},
        {"in": 16, "str": {"pre": 4, "str": "_simp_1"}},
        {"ie": 0, "sort": 0},
        {"ie": 1, "const": {"name": 1, "us": []}},   # propext
        {"ie": 2, "const": {"name": 3, "us": []}},   # Classical.choice
        {"ie": 3, "const": {"name": 5, "us": []}},   # CryptoDefs.QWordRAM
        {"ie": 4, "const": {"name": 12, "us": []}},  # Mathlib.Matrix.det
        {"ie": 5, "app": {"fn": 3, "arg": 4}},
        {"ie": 6, "app": {"fn": 1, "arg": 2}},
        {"ie": 7, "const": {"name": 16, "us": []}},  # CryptoDefs._simp_1
        {"ie": 8, "app": {"fn": 5, "arg": 7}},
        {"axiom": {"name": 1, "levelParams": [], "type": 0, "isUnsafe": False}},
        {"axiom": {"name": 3, "levelParams": [], "type": 0, "isUnsafe": False}},
        {"def": {"name": 12, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"inductive": {
            "types": [{"name": 5, "levelParams": [], "type": 4, "isUnsafe": False}],
            "ctors": [{"name": 6, "induct": 5, "levelParams": [], "type": 4, "isUnsafe": False}],
            "recs": [],
        }},
        {"def": {"name": 16, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"thm": {"name": 9, "levelParams": [], "type": 8 if include_simp_leak else 5, "value": 6}},
        {"thm": {"name": 14, "levelParams": [], "type": 3, "value": 1}},
    ]
    return records


def test_universal_multi_comparator_plain_ndjson_and_cleanroom_roundtrip(tmp_path: Path) -> None:
    proj = tmp_path / "mock_lattices"
    (proj / "CryptoDefs").mkdir(parents=True)
    (proj / "CryptoDefs" / "RAM.lean").write_text("namespace CryptoDefs\nend CryptoDefs\n", encoding="utf-8")
    (proj / "Challenge").mkdir(parents=True)

    m1 = proj / "comparator-machine.json"
    m1.write_text(json.dumps({
        "challenge_module": "Challenge.Machine",
        "solution_module": "Solution.Machine",
        "theorem_names": ["Challenge.Machine.main_thm"],
        "definition_names": [],
        "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
        "enable_nanoda": True,
    }), encoding="utf-8")

    m2 = proj / "comparator-paper1.json"
    m2.write_text(json.dumps({
        "challenge_module": "Challenge.Paper1",
        "solution_module": "Solution.Paper1",
        "theorem_names": ["Challenge.Paper1.p1_thm"],
        "definition_names": [],
        "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
        "enable_nanoda": True,
    }), encoding="utf-8")

    cm = load_comparator_manifests([m1, m2])
    assert cm["theorem_names"] == ["Challenge.Machine.main_thm", "Challenge.Paper1.p1_thm"]

    # Plain uncompressed .ndjson input (not .zst!)
    ndjson_path = tmp_path / "export.ndjson"
    ndjson_path.write_text("\n".join(json.dumps(r) for r in _sample_project_records()) + "\n", encoding="utf-8")

    db_path = tmp_path / "lattices.duckdb"
    rep_path = tmp_path / "report.json"
    rc = cli.main([
        "extract",
        "--zst-path", str(ndjson_path),
        "--dag-dir", str(tmp_path / "dag"),
        "--parquet-dir", str(tmp_path / "pq"),
        "--db-path", str(db_path),
        "--project-root", str(proj),
        "--comparator-json", str(m1),
        "--comparator-json", str(m2),
        "--report-path", str(rep_path),
        "--workers", "1",
    ])
    assert rc == 0
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["overall_status"] == "passed"
    assert rep["target_check_status"] == "passed"
    assert rep["target_checks"]["Challenge.Machine.main_thm"]["stage2_statement_cone"]["unfiltered_simp_leaks"] == 0

    # Verify target_scope used 'project' (NOT 'gln') and Mathlib stayed 'mathlib'
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        scopes = dict(conn.execute(
            "SELECT dst_decl_id, target_scope FROM dep_edges WHERE src_decl_id = 'Challenge.Machine.main_thm' AND edge_role = 'type'"
        ).fetchall())
        assert scopes["CryptoDefs.QWordRAM"] == "project"
        assert scopes["Mathlib.Matrix.det"] == "mathlib"
    finally:
        conn.close()

    # Export clean-room bundle via CLI subcommand + verify parity & zero leaks
    out_dir = tmp_path / "cleanroom_out"
    blocklist = tmp_path / "blocklist.txt"
    blocklist.write_text("secret_internal_token\n", encoding="utf-8")
    rc_cr = cli.main([
        "cleanroom",
        "--db-path", str(db_path),
        "--out-dir", str(out_dir),
        "--comparator-json", str(m1),
        "--comparator-json", str(m2),
        "--repo-url", "https://example.org/mock/lattices",
        "--commit-sha", "0123456789abcdef",
        "--toolchain", "leanprover/lean4:v4.34.1",
        "--blocklist", str(blocklist),
    ])
    assert rc_cr == 0
    assert (out_dir / "MANIFEST.json").is_file()
    assert (out_dir / "SHA256SUMS").is_file()

    # Negative test: inject blocklist leak (pure LF) into MANIFEST.json and confirm verify-cleanroom fails closed
    manifest_p = out_dir / "MANIFEST.json"
    manifest_p.write_bytes(manifest_p.read_bytes() + b"secret_internal_token\n")
    with pytest.raises(ValueError, match="Operator blocklist term matched"):
        verify_cleanroom_bundle(out_dir, blocklist_path=blocklist)


def test_unfiltered_simp_leak_detected_in_stream_statement_cone(tmp_path: Path) -> None:
    proj = tmp_path / "mock_simp"
    (proj / "CryptoDefs").mkdir(parents=True)
    m1 = proj / "comparator.json"
    m1.write_text(json.dumps({
        "challenge_module": "Challenge.Machine",
        "solution_module": "Solution.Machine",
        "theorem_names": ["Challenge.Machine.main_thm"],
        "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
    }), encoding="utf-8")

    zst_path = tmp_path / "simp.ndjson.zst"
    raw = ("\n".join(json.dumps(r) for r in _sample_project_records(include_simp_leak=True)) + "\n").encode("utf-8")
    zst_path.write_bytes(zstd.ZstdCompressor(level=1).compress(raw))

    db_path = tmp_path / "simp.duckdb"
    rep_path = tmp_path / "simp_rep.json"
    rc = cli.main([
        "--zst-path", str(zst_path),
        "--dag-dir", str(tmp_path / "dag"),
        "--parquet-dir", str(tmp_path / "pq"),
        "--db-path", str(db_path),
        "--project-root", str(proj),
        "--comparator-json", str(m1),
        "--report-path", str(rep_path),
        "--workers", "1",
    ])
    assert rc == 0
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        res = compute_statement_cone_checked(conn, "Challenge.Machine.main_thm")
        assert res["unfiltered_simp_leaks"] == 1
    finally:
        conn.close()


def test_module_map_provenance_handles_reopened_mathlib_namespaces_and_core_split(tmp_path: Path) -> None:
    """Verify --module-map unfolds project defs inside PMF.* / Matrix.* while keeping Mathlib PMF.* as leaves."""
    records = [
        {"meta": {"exporter": {"name": "lean4export", "version": "3.1.0"}}},
        {"in": 1, "str": {"pre": 0, "str": "PMF"}},
        {"in": 2, "str": {"pre": 1, "str": "prob"}},          # project-defined in PaperDefs.Common.Probability!
        {"in": 3, "str": {"pre": 1, "str": "bind"}},          # Mathlib-defined in Mathlib.Probability.PMF!
        {"in": 4, "str": {"pre": 0, "str": "PaperDefs"}},
        {"in": 5, "str": {"pre": 4, "str": "customHelper"}},  # child of PMF.prob -> MUST be reached!
        {"in": 6, "str": {"pre": 0, "str": "Nat"}},
        {"in": 7, "str": {"pre": 6, "str": "Prime"}},         # Mathlib-defined under Nat.* -> must be 'mathlib'!
        {"in": 8, "str": {"pre": 6, "str": "add"}},           # Init-defined under Nat.* -> must be 'lean_core'!
        {"in": 9, "str": {"pre": 0, "str": "QL"}},
        {"in": 10, "str": {"pre": 9, "str": "thm_reopened"}},
        {"in": 11, "str": {"pre": 0, "str": "Mathlib"}},
        {"in": 12, "str": {"pre": 11, "str": "InternalHelper"}},  # child of PMF.bind -> MUST NOT be unfolded!
        {"ie": 0, "sort": 0},
        {"ie": 1, "const": {"name": 2, "us": []}},   # PMF.prob
        {"ie": 2, "const": {"name": 3, "us": []}},   # PMF.bind
        {"ie": 3, "const": {"name": 5, "us": []}},   # PaperDefs.customHelper
        {"ie": 4, "const": {"name": 7, "us": []}},   # Nat.Prime
        {"ie": 5, "const": {"name": 8, "us": []}},   # Nat.add
        {"ie": 6, "const": {"name": 12, "us": []}},  # Mathlib.InternalHelper
        {"ie": 7, "app": {"fn": 1, "arg": 2}},       # PMF.prob + PMF.bind
        {"ie": 8, "app": {"fn": 3, "arg": 4}},       # PaperDefs.customHelper + Nat.Prime
        {"ie": 9, "app": {"fn": 8, "arg": 5}},       # + Nat.add
        {"def": {"name": 12, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 3, "levelParams": [], "type": 0, "value": 6, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 7, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 8, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 5, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 2, "levelParams": [], "type": 0, "value": 9, "hints": {"regular": 1}, "safety": "safe"}},
        {"thm": {"name": 10, "levelParams": [], "type": 7, "value": 0}},
    ]
    ndjson_path = tmp_path / "reopened.ndjson"
    ndjson_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    modmap = tmp_path / "modmap.tsv"
    modmap.write_text(
        "decl_id\tscope\tdefining_module\n"
        "QL.thm_reopened\tproject\tChallenge.Paper1\n"
        "PMF.prob\tproject\tPaperDefs.Common.Probability\n"
        "PaperDefs.customHelper\tproject\tPaperDefs.Common.Probability\n"
        "PMF.bind\tmathlib\tMathlib.Probability.ProbabilityMassFunction.Basic\n"
        "Mathlib.InternalHelper\tmathlib\tMathlib.Probability.ProbabilityMassFunction.Basic\n"
        "Nat.Prime\tmathlib\tMathlib.Data.Nat.Prime.Basic\n"
        "Nat.add\tlean_core\tInit.Prelude\n",
        encoding="utf-8",
    )
    comp = tmp_path / "comparator.json"
    comp.write_text(json.dumps({
        "theorem_names": ["QL.thm_reopened"],
        "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
    }), encoding="utf-8")

    db_path = tmp_path / "reopened.duckdb"
    rc = cli.main([
        "extract",
        "--zst-path", str(ndjson_path),
        "--dag-dir", str(tmp_path / "dag"),
        "--parquet-dir", str(tmp_path / "pq"),
        "--db-path", str(db_path),
        "--module-map", str(modmap),
        "--comparator-json", str(comp),
        "--report-path", str(tmp_path / "rep.json"),
        "--workers", "1",
    ])
    assert rc == 0

    out_dir = tmp_path / "cr"
    assert cli.main([
        "cleanroom",
        "--db-path", str(db_path),
        "--out-dir", str(out_dir),
        "--comparator-json", str(comp),
    ]) == 0

    manifest = json.loads((out_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["scope_classification"] == "lean_olean_provenance"
    assert manifest["source_export_proof_status"] == "verified_standard_axioms_zero_sorryAx"
    assert manifest["artifact_type"] == "statement_dependency_graph_projection_no_expr_terms"
    assert manifest["custom_defs_in_library_namespaces"] == ["PMF.prob"]

    vres = verify_cleanroom_bundle(out_dir)
    assert vres["verified"] is True
    assert vres["reopened_library_namespaces"] == ["PMF"]

    # Check exact decompressed statement edges & declarations
    dctx = zstd.ZstdDecompressor()
    decls_csv = dctx.decompress((out_dir / "declarations_stmt.csv.zst").read_bytes()).decode("utf-8")
    edges_csv = dctx.decompress((out_dir / "dep_edges_stmt.csv.zst").read_bytes()).decode("utf-8")
    assert "PMF.prob," in decls_csv
    assert "PaperDefs.customHelper," in decls_csv          # unfolded through PMF.prob!
    assert "Mathlib.InternalHelper," not in decls_csv      # NOT unfolded through Mathlib PMF.bind!
    assert "QL.thm_reopened,PMF.prob,type,project" in edges_csv
    assert "QL.thm_reopened,PMF.bind,type,mathlib" in edges_csv
    assert "PMF.prob,Nat.Prime,value,mathlib" in edges_csv
    assert "PMF.prob,Nat.add,value,lean_core" in edges_csv
