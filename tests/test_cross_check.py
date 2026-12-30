"""oracle: Independent Ground-Truth Reference Cross-Check for lean4export 3.1.0 NDJSON.

Implements a completely independent naive recursive reference reader (sharing ZERO code
with `lean4export_dag.stream`) and cross-checks declaration counts, constant+proj
dependency edges, and transitive axioms with 0 missing / 0 phantom edges.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import zstandard as zstd

from lean4export_dag.stream import (
    compute_graph_only_axioms,
    load_stage2_parquet_into_duckdb,
    pass1_build_flat_dag,
    pass2_resolve_mmap_dag,
)


def _reference_read_lean4export(raw_ndjson: bytes) -> tuple[dict[str, dict[str, Any]], dict[str, set[str]], set[str]]:
    """Naive dict-based spec-literal lean4export 3.1.0 reader (independent reference oracle)."""
    names: dict[int, str] = {0: ""}
    exprs: dict[int, dict[str, Any]] = {}
    decls: dict[str, dict[str, Any]] = {}
    axioms: set[str] = set()

    def fold_consts(ie: int) -> set[str]:
        node = exprs[ie]
        if "const" in node:
            return {names[node["const"]["name"]]}
        if "proj" in node:
            return {names[node["proj"]["typeName"]]} | fold_consts(node["proj"]["struct"])
        if "app" in node:
            return fold_consts(node["app"]["fn"]) | fold_consts(node["app"]["arg"])
        if "lam" in node:
            return fold_consts(node["lam"]["type"]) | fold_consts(node["lam"]["body"])
        if "forallE" in node:
            return fold_consts(node["forallE"]["type"]) | fold_consts(node["forallE"]["body"])
        if "letE" in node:
            le = node["letE"]
            return fold_consts(le["type"]) | fold_consts(le["value"]) | fold_consts(le["body"])
        if "mdata" in node:
            return fold_consts(node["mdata"]["expr"])
        return set()

    edges: dict[str, set[str]] = {}
    for line in raw_ndjson.decode("utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if "in" in obj:
            nid = obj["in"]
            if "str" in obj:
                pre = names[obj["str"]["pre"]]
                s = obj["str"]["str"]
                names[nid] = f"{pre}.{s}" if pre else s
            elif "num" in obj:
                pre = names[obj["num"]["pre"]]
                i = str(obj["num"]["i"])
                names[nid] = f"{pre}.{i}" if pre else i
        elif "ie" in obj:
            exprs[obj["ie"]] = obj
        elif "axiom" in obj:
            nm = names[obj["axiom"]["name"]]
            axioms.add(nm)
            decls[nm] = {"kind": "axiom"}
            edges[nm] = fold_consts(obj["axiom"]["type"]) - {nm}
        elif "def" in obj:
            nm = names[obj["def"]["name"]]
            decls[nm] = {"kind": "def"}
            edges[nm] = (fold_consts(obj["def"]["type"]) | fold_consts(obj["def"]["value"])) - {nm}
        elif "thm" in obj:
            nm = names[obj["thm"]["name"]]
            decls[nm] = {"kind": "theorem"}
            edges[nm] = (fold_consts(obj["thm"]["type"]) | fold_consts(obj["thm"]["value"])) - {nm}
        elif "opaque" in obj:
            nm = names[obj["opaque"]["name"]]
            decls[nm] = {"kind": "opaque"}
            e = fold_consts(obj["opaque"]["type"])
            if obj["opaque"].get("value") is not None:
                e |= fold_consts(obj["opaque"]["value"])
            edges[nm] = e - {nm}
        elif "inductive" in obj:
            ind = obj["inductive"]
            ctors_by_induct: dict[int, set[str]] = {}
            for ct in ind.get("ctors", []):
                ctors_by_induct.setdefault(int(ct["induct"]), set()).add(names[ct["name"]])
            for tp in ind.get("types", []):
                nm = names[tp["name"]]
                decls[nm] = {"kind": "inductive"}
                edges[nm] = (fold_consts(tp["type"]) | ctors_by_induct.get(int(tp["name"]), set())) - {nm}
            for ct in ind.get("ctors", []):
                nm = names[ct["name"]]
                decls[nm] = {"kind": "ctor"}
                edges[nm] = (fold_consts(ct["type"]) | {names[ct["induct"]]}) - {nm}
            for rc in ind.get("recs", []):
                nm = names[rc["name"]]
                decls[nm] = {"kind": "rec"}
                e = fold_consts(rc["type"])
                for rule in rc.get("rules", []):
                    if rule.get("rhs") is not None:
                        e |= fold_consts(rule["rhs"])
                edges[nm] = e - {nm}
        elif "quot" in obj:
            nm = names[obj["quot"]["name"]]
            decls[nm] = {"kind": "quot"}
            edges[nm] = fold_consts(obj["quot"]["type"]) - {nm}

    return decls, edges, axioms


def test_stage2_matches_independent_reference_oracle_exactly(tmp_path: Path) -> None:
    # Build realistic nested expression DAG with hash-consing, proj, letE, mdata, num names, inductive, and axiom
    records = [
        {"meta": {"exporter": {"name": "lean4export", "version": "3.1.0"}}},
        {"in": 1, "str": {"pre": 0, "str": "propext"}},
        {"in": 2, "str": {"pre": 0, "str": "Classical"}},
        {"in": 3, "str": {"pre": 2, "str": "choice"}},
        {"in": 4, "str": {"pre": 0, "str": "Challenge"}},
        {"in": 5, "str": {"pre": 4, "str": "Datum"}},
        {"in": 6, "str": {"pre": 5, "str": "field"}},
        {"in": 7, "num": {"pre": 6, "i": 1}},
        {"in": 8, "str": {"pre": 0, "str": "Results"}},
        {"in": 9, "str": {"pre": 8, "str": "grandRiemann"}},
        {"in": 10, "str": {"pre": 8, "str": "shtukas_definition"}},
        {"in": 11, "str": {"pre": 4, "str": "Shtuka"}},
        {"in": 12, "str": {"pre": 11, "str": "mk"}},
        {"in": 13, "str": {"pre": 11, "str": "rec"}},
        {"ie": 0, "sort": 0},
        {"ie": 1, "const": {"name": 1, "us": []}},
        {"ie": 2, "const": {"name": 3, "us": []}},
        {"ie": 3, "proj": {"typeName": 5, "idx": 0, "struct": 0}},
        {"ie": 4, "mdata": {"data": {}, "expr": 3}},
        {"ie": 5, "app": {"fn": 4, "arg": 1}},
        {"ie": 6, "letE": {"name": 0, "type": 0, "value": 5, "body": 2, "nondep": False}},
        {"axiom": {"name": 1, "levelParams": [], "type": 0, "isUnsafe": False}},
        {"axiom": {"name": 3, "levelParams": [], "type": 0, "isUnsafe": False}},
        {"def": {"name": 5, "levelParams": [], "type": 0, "value": 0, "hints": {"regular": 1}, "safety": "safe"}},
        {"def": {"name": 7, "levelParams": [], "type": 0, "value": 5, "hints": {"regular": 1}, "safety": "safe"}},
        {"inductive": {
            "types": [{"name": 11, "levelParams": [], "type": 0, "isUnsafe": False}],
            "ctors": [{"name": 12, "induct": 11, "levelParams": [], "type": 4, "isUnsafe": False}],
            "recs": [{"name": 13, "induct": 11, "levelParams": [], "type": 0, "rules": [{"ctor": 12, "nfields": 0, "rhs": 1}], "isUnsafe": False}],
        }},
        {"thm": {"name": 9, "levelParams": [], "type": 4, "value": 6}},
        {"thm": {"name": 10, "levelParams": [], "type": 0, "value": 5}},
    ]
    raw = ("\n".join(json.dumps(r) for r in records) + "\n").encode("utf-8")
    ref_decls, ref_edges, ref_axioms = _reference_read_lean4export(raw)

    zst_path = tmp_path / "sample.ndjson.zst"
    zst_path.write_bytes(zstd.ZstdCompressor().compress(raw))
    dag_dir = tmp_path / "dag"
    pq_dir = tmp_path / "pq"
    db_path = tmp_path / "gln.duckdb"

    pass1_build_flat_dag(
        zst_path=zst_path, dag_dir=dag_dir,
        expected_compressed_sha256=None, expected_uncompressed_sha256="",
    )
    pass2_resolve_mmap_dag(dag_dir=dag_dir, parquet_dir=pq_dir, db_path=db_path, workers=1)
    load_stage2_parquet_into_duckdb(db_path=db_path, parquet_dir=pq_dir)

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        got_decls = {r[0] for r in conn.execute("SELECT decl_id FROM declarations WHERE ingest_stage=2").fetchall()}
        assert got_decls == set(ref_decls.keys()), f"Decl mismatch: {got_decls ^ set(ref_decls.keys())}"

        # Compare EVERY edge per declaration (0 missing, 0 phantom!)
        for src, expected_dsts in ref_edges.items():
            got_dsts = {
                r[0] for r in conn.execute(
                    "SELECT dst_decl_id FROM dep_edges WHERE src_decl_id=? AND edge_source='stage2_kernel_ndjson'",
                    [src],
                ).fetchall()
            }
            assert got_dsts == expected_dsts, f"Edge mismatch on {src}: missing={expected_dsts - got_dsts}, phantom={got_dsts - expected_dsts}"

        # Verify graph-only axioms for Results.grandRiemann match exact reference closure
        ax_gr = compute_graph_only_axioms(conn, "Results.grandRiemann")
        assert set(ax_gr["axioms"]) == {"propext", "Classical.choice"}
        assert ax_gr["axioms_verified_via_graph_traversal"] is True
        assert set(ref_axioms) == {"propext", "Classical.choice"}
    finally:
        conn.close()


def test_dynamic_namespace_discovery_ctor_edges_and_null_cols(tmp_path: Path) -> None:
    """Verify dynamic --project-root discovery, AlgebraicGeometry->mathlib, inductive->ctor edges, and NULL uncomputed cols."""
    from lean4export_dag.stream import classify_target_scope, discover_project_namespaces

    proj = tmp_path / "gln_mock"
    (proj / "GrothendieckKatz").mkdir(parents=True)
    (proj / "Challenge.lean").write_text(
        "namespace CompletedLFunctionResults\ndef Aux : Prop := True\nend CompletedLFunctionResults\n",
        encoding="utf-8",
    )
    proj_ns, ch_ns = discover_project_namespaces(project_root=proj)
    assert "GrothendieckKatz" in proj_ns
    assert "CompletedLFunctionResults" in proj_ns and "CompletedLFunctionResults" in ch_ns
    assert classify_target_scope("GrothendieckKatz.Foo", project_namespaces=proj_ns) == "gln"
    assert classify_target_scope("AlgebraicGeometry.Scheme", project_namespaces=proj_ns) == "mathlib"

    records = [
        {"meta": {"exporter": {"name": "lean4export", "version": "3.1.0"}}},
        {"in": 1, "str": {"pre": 0, "str": "CustomAx"}},
        {"in": 2, "str": {"pre": 0, "str": "MyInd"}},
        {"in": 3, "str": {"pre": 2, "str": "mk"}},
        {"in": 4, "str": {"pre": 0, "str": "MyThm"}},
        {"ie": 1, "sort": 0},
        {"ie": 2, "const": {"name": 1, "us": []}},
        {"ie": 3, "const": {"name": 2, "us": []}},
        {"axiom": {"name": 1, "levelParams": [], "type": 1}},
        {"inductive": {
            "types": [{"name": 2, "levelParams": [], "type": 1}],
            "ctors": [{"name": 3, "levelParams": [], "type": 2, "induct": 2, "cidx": 0, "numParams": 0, "numFields": 0}],
            "recs": [],
        }},
        {"thm": {"name": 4, "levelParams": [], "type": 3, "value": 3}},
    ]
    zst_path = tmp_path / "ctor_ax.ndjson.zst"
    cctx = zstd.ZstdCompressor(level=1)
    zst_path.write_bytes(cctx.compress(("\n".join(json.dumps(r) for r in records) + "\n").encode("utf-8")))

    dag_dir = tmp_path / "dag"
    pq_dir = tmp_path / "pq"
    db_path = tmp_path / "test.duckdb"
    decl_list = tmp_path / "decls.txt"
    decl_list.write_text("MyThm\nMyInd\nMyInd.mk\n", encoding="utf-8")
    pass1_build_flat_dag(zst_path, dag_dir, max_ram_gb=8.0)
    pass2_resolve_mmap_dag(dag_dir, pq_dir, db_path=db_path, workers=1, project_root=proj, decl_list_file=decl_list)
    load_stage2_parquet_into_duckdb(db_path=db_path, parquet_dir=pq_dir)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        ax_col, sha_col = con.execute("SELECT axiom_set, content_sha256 FROM declarations WHERE decl_id = 'MyThm'").fetchone()
        assert ax_col is None, f"Expected NULL for uncomputed axiom_set, got {ax_col}"
        assert sha_col is None, f"Expected NULL for uncomputed content_sha256, got {sha_col}"
        ax = compute_graph_only_axioms(con, "MyThm", max_depth=16)
        assert ax["found"] is True and ax["axioms"] == ["CustomAx"], f"inductive->ctor axiom missed: {ax}"

        # Fail-closed check: missing declaration MUST NOT pass axioms_strictly_allowed
        missing_ax = compute_graph_only_axioms(con, "DoesNotExist.Thm")
        assert missing_ax["found"] is False
        assert missing_ax["axioms_strictly_allowed"] is False
        assert missing_ax["error"] == "declaration_not_found"

        # Checked statement cone reports truncation explicitly
        from lean4export_dag.stream import compute_statement_cone_checked
        cone = compute_statement_cone_checked(con, "MyThm", limit=1)
        assert cone["found"] is True and cone["count"] == 1 and cone["truncated"] is True
    finally:
        con.close()


def test_fail_closed_paths_mathlib_collision_and_decl_list(tmp_path: Path) -> None:
    """Verify missing paths raise FileNotFoundError, AlgebraicGeometry folder doesn't hijack Mathlib, and --decl-list works."""
    import pytest
    from lean4export_dag.stream import classify_target_scope, discover_project_namespaces, load_decl_list

    with pytest.raises(FileNotFoundError):
        discover_project_namespaces(project_root=tmp_path / "nonexistent_dir")
    with pytest.raises(FileNotFoundError):
        load_decl_list(tmp_path / "nonexistent.txt")

    proj = tmp_path / "gln_collision"
    (proj / "AlgebraicGeometry").mkdir(parents=True)
    (proj / "Challenge.lean").write_text("namespace IsDedekindDomain\nend IsDedekindDomain\n", encoding="utf-8")
    proj_ns, _ = discover_project_namespaces(project_root=proj)
    assert "AlgebraicGeometry" not in proj_ns
    assert "IsDedekindDomain" not in proj_ns
    assert classify_target_scope("AlgebraicGeometry.Scheme", project_namespaces=proj_ns) == "mathlib"

    decl_file = tmp_path / "names.txt"
    decl_file.write_text("AlgebraicGeometry.MyCustomLocalDef\n", encoding="utf-8")
    exact_ids = load_decl_list(decl_file)
    assert classify_target_scope("AlgebraicGeometry.MyCustomLocalDef", challenge_ids=exact_ids, project_namespaces=proj_ns) == "challenge"


def test_cutoff_zst_incomplete_tail_and_multiframe(tmp_path: Path) -> None:
    """Verify cut-off zstd frames & truncated trailing JSON lines fail, while valid final lines & multi-frame zst succeed."""
    import orjson
    import pytest

    cctx = zstd.ZstdCompressor(level=1)
    # 1. Valid final line with NO trailing newline must be parsed (not silently dropped)
    rec1 = json.dumps({"in": 1, "str": {"pre": 0, "str": "propext"}}).encode()
    rec2 = json.dumps({"ie": 0, "sort": 0}).encode()
    rec3 = json.dumps({"axiom": {"name": 1, "levelParams": [], "type": 0}}).encode()
    no_nl_zst = tmp_path / "no_nl.ndjson.zst"
    no_nl_zst.write_bytes(cctx.compress(b"\n".join([rec1, rec2, rec3])))  # no trailing \n
    p1 = pass1_build_flat_dag(no_nl_zst, tmp_path / "dag_nonl", max_ram_gb=8.0, expected_compressed_sha256="", expected_uncompressed_sha256="")
    assert p1["declarations_extracted"] == 1 and p1["axioms_in_export"] == ["propext"]

    # 2. Multi-frame zstd (two concatenated frames) must read BOTH frames
    mf_zst = tmp_path / "multiframe.ndjson.zst"
    mf_zst.write_bytes(cctx.compress(rec1 + b"\n" + rec2 + b"\n") + cctx.compress(rec3 + b"\n"))
    p1_mf = pass1_build_flat_dag(mf_zst, tmp_path / "dag_mf", max_ram_gb=8.0, expected_compressed_sha256="", expected_uncompressed_sha256="")
    assert p1_mf["declarations_extracted"] == 1

    # 3. Truncated mid-JSON trailing line must raise JSONDecodeError
    bad_tail_zst = tmp_path / "bad_tail.ndjson.zst"
    bad_tail_zst.write_bytes(cctx.compress(rec1 + b"\n" + b'{"ie": 0, "sor'))
    with pytest.raises(orjson.JSONDecodeError):
        pass1_build_flat_dag(bad_tail_zst, tmp_path / "dag_badtail", max_ram_gb=8.0, expected_compressed_sha256="", expected_uncompressed_sha256="")

    # 4. Truncated zstd frame must raise ZstdError
    raw_zst = cctx.compress(rec1 + b"\n" + rec2 + b"\n" + rec3 + b"\n")
    trunc_zst = tmp_path / "trunc.ndjson.zst"
    trunc_zst.write_bytes(raw_zst[:-5])
    with pytest.raises(zstd.ZstdError):
        pass1_build_flat_dag(trunc_zst, tmp_path / "dag_trunc", max_ram_gb=8.0, expected_compressed_sha256="", expected_uncompressed_sha256="")


def test_missing_dependency_returns_incomplete(tmp_path: Path) -> None:
    """Verify a dangling edge to a missing declaration returns status='incomplete' and axioms_strictly_allowed=False."""
    from lean4export_dag.stream import init_schema, _ensure_stage2_columns

    db_path = tmp_path / "incomplete.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        init_schema(con)
        _ensure_stage2_columns(con)
        con.execute("""
            INSERT INTO declarations (decl_id, module_path, wing_folder, kind, signature_text, content_sha256, source_file, line_start, line_end, ingest_stage, safety, hints)
            VALUES ('MyThm', 'MyThm', 'MyThm', 'theorem', 'theorem MyThm', NULL, 'MyThm.lean', 0, 0, 2, 'safe', '');
        """)
        con.execute("""
            INSERT INTO dep_edges (src_decl_id, dst_decl_id, edge_type, crosses_wing, edge_source, edge_role, target_scope)
            VALUES ('MyThm', 'Ghost.MissingDef', 'kernel_value', FALSE, 'stage2_kernel_ndjson', 'value', 'gln');
        """)
        res = compute_graph_only_axioms(con, "MyThm")
        assert res["found"] is True
        assert res["status"] == "incomplete"
        assert res["missing_dependencies"] == ["Ghost.MissingDef"]
        assert res["axioms_verified_via_graph_traversal"] is False
        assert res["axioms_strictly_allowed"] is False
    finally:
        con.close()


def test_cli_fails_on_sorryAx_and_missing_target_and_reports_three_outcomes(tmp_path: Path) -> None:
    """Verify CLI fails on sorryAx & missing --targets, returns not_checked without --targets, and passes with clean --targets."""
    from lean4export_dag.stream import main

    cctx = zstd.ZstdCompressor(level=1)

    # Export A: contains sorryAx
    sorry_recs = [
        {"in": 1, "str": {"pre": 0, "str": "sorryAx"}},
        {"in": 2, "str": {"pre": 0, "str": "BrokenThm"}},
        {"ie": 0, "sort": 0},
        {"ie": 1, "const": {"name": 1, "us": []}},
        {"axiom": {"name": 1, "levelParams": [], "type": 0}},
        {"thm": {"name": 2, "levelParams": [], "type": 0, "value": 1}},
    ]
    sorry_zst = tmp_path / "sorry.ndjson.zst"
    sorry_zst.write_bytes(cctx.compress(("\n".join(json.dumps(r) for r in sorry_recs) + "\n").encode()))
    rep_sorry = tmp_path / "rep_sorry.json"
    rc_sorry = main([
        "--zst-path", str(sorry_zst), "--dag-dir", str(tmp_path / "dag_s"),
        "--db-path", str(tmp_path / "s.duckdb"), "--parquet-dir", str(tmp_path / "pq_s"),
        "--report-path", str(rep_sorry), "--workers", "1",
    ])
    assert rc_sorry == 1
    assert json.loads(rep_sorry.read_text())["overall_status"] == "failed"

    # Export B: clean export (propext only)
    clean_recs = [
        {"in": 1, "str": {"pre": 0, "str": "propext"}},
        {"in": 2, "str": {"pre": 0, "str": "CleanThm"}},
        {"ie": 0, "sort": 0},
        {"ie": 1, "const": {"name": 1, "us": []}},
        {"axiom": {"name": 1, "levelParams": [], "type": 0}},
        {"thm": {"name": 2, "levelParams": [], "type": 0, "value": 1}},
    ]
    clean_zst = tmp_path / "clean.ndjson.zst"
    clean_zst.write_bytes(cctx.compress(("\n".join(json.dumps(r) for r in clean_recs) + "\n").encode()))

    # B1: missing --targets -> exit 1 (failed)
    rep_miss = tmp_path / "rep_miss.json"
    rc_miss = main([
        "--zst-path", str(clean_zst), "--dag-dir", str(tmp_path / "dag_m"),
        "--db-path", str(tmp_path / "m.duckdb"), "--parquet-dir", str(tmp_path / "pq_m"),
        "--report-path", str(rep_miss), "--workers", "1", "--targets", "NoSuch.Thm",
    ])
    assert rc_miss == 1
    assert json.loads(rep_miss.read_text())["target_check_status"] == "failed"

    # B2: no --targets -> exit 0 with explicit not_checked + whole_file_axioms_ok=True
    rep_nc = tmp_path / "rep_nc.json"
    rc_nc = main([
        "--zst-path", str(clean_zst), "--dag-dir", str(tmp_path / "dag_nc"),
        "--db-path", str(tmp_path / "nc.duckdb"), "--parquet-dir", str(tmp_path / "pq_nc"),
        "--report-path", str(rep_nc), "--workers", "1",
    ])
    assert rc_nc == 0
    nc_data = json.loads(rep_nc.read_text())
    assert nc_data["overall_status"] == "not_checked"
    assert nc_data["whole_file_axioms_ok"] is True

    # B3: valid --targets CleanThm -> exit 0 with overall_status='passed'
    rep_ok = tmp_path / "rep_ok.json"
    rc_ok = main([
        "--zst-path", str(clean_zst), "--dag-dir", str(tmp_path / "dag_ok"),
        "--db-path", str(tmp_path / "ok.duckdb"), "--parquet-dir", str(tmp_path / "pq_ok"),
        "--report-path", str(rep_ok), "--workers", "1", "--targets", "CleanThm",
    ])
    assert rc_ok == 0
    assert json.loads(rep_ok.read_text())["overall_status"] == "passed"
