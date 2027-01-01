"""Unit & negative tests for TCB / Verification-Facade SQL recipes (09-11) and --init-tcb-tables."""

from __future__ import annotations

import pathlib

import duckdb

from lean4export_dag.stream import _ensure_stage2_columns, init_schema, init_tcb_schema

QUERIES_DIR = pathlib.Path(__file__).resolve().parent.parent / "queries"


def _seed_facade_db(db_path: pathlib.Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_path))
    init_schema(con)
    _ensure_stage2_columns(con)
    init_tcb_schema(con)

    decls = [
        ("propext", "Init", "Init", "axiom", "safe"),
        ("sorryAx", "Init", "Init", "axiom", "safe"),
        ("Lean.ofReduceBool", "Lean", "Lean", "axiom", "safe"),
        ("symcrust.common.wipe_slice.spec", "symcrust", "symcrust", "axiom", "safe"),
        ("symcrust.unregistered.bad_axiom", "symcrust", "symcrust", "axiom", "safe"),
        ("symcrust.common.featurePresent", "symcrust", "symcrust", "opaque", "safe"),
        ("Lean.Order.fix", "Lean", "Lean", "def", "safe"),
        ("symcrust.mlkem.sample_ntt_loop", "symcrust", "symcrust", "def", "safe"),
        ("symcrust.mlkem.unspec_loop", "symcrust", "symcrust", "def", "partial"),
        ("symcrust.mlkem.sample_ntt_loop.spec", "symcrust", "symcrust", "theorem", "safe"),
        ("symcrust.mlkem.encapsulate", "symcrust", "symcrust", "def", "safe"),
        ("symcrust.mlkem.encapsulate.spec", "symcrust", "symcrust", "theorem", "safe"),
        ("symcrust.mlkem.decapsulate", "symcrust", "symcrust", "def", "safe"),
        ("symcrust.mlkem.decapsulate.spec", "symcrust", "symcrust", "theorem", "safe"),
    ]
    for did, mod, wing, kind, safety in decls:
        con.execute(
            """
            INSERT INTO declarations (
                decl_id, module_path, wing_folder, kind, signature_text, content_sha256,
                source_file, line_start, line_end, ingest_stage, safety, hints
            ) VALUES (?, ?, ?, ?, ?, NULL, ?, 0, 0, 2, ?, '');
            """,
            [did, mod, wing, kind, f"{kind} {did}", f"{mod}.lean", safety],
        )

    edges = [
        # encapsulate.spec -> clean signed wipe_slice + Lean.ofReduceBool + sample_ntt_loop (which has spec)
        ("symcrust.mlkem.encapsulate.spec", "symcrust.mlkem.encapsulate", "type", "project"),
        ("symcrust.mlkem.encapsulate.spec", "symcrust.common.wipe_slice.spec", "value", "project"),
        ("symcrust.mlkem.encapsulate.spec", "Lean.ofReduceBool", "value", "lean_core"),
        ("symcrust.mlkem.encapsulate", "symcrust.mlkem.sample_ntt_loop", "value", "project"),
        ("symcrust.mlkem.sample_ntt_loop", "Lean.Order.fix", "value", "lean_core"),
        ("symcrust.mlkem.sample_ntt_loop.spec", "symcrust.mlkem.sample_ntt_loop", "type", "project"),
        # decapsulate.spec -> unregistered bad_axiom + sorryAx + unspec_loop (no spec!)
        ("symcrust.mlkem.decapsulate.spec", "symcrust.mlkem.decapsulate", "type", "project"),
        ("symcrust.mlkem.decapsulate.spec", "symcrust.unregistered.bad_axiom", "value", "project"),
        ("symcrust.mlkem.decapsulate.spec", "sorryAx", "value", "lean_core"),
        ("symcrust.mlkem.decapsulate", "symcrust.mlkem.unspec_loop", "value", "project"),
    ]
    for src, dst, role, scope in edges:
        con.execute(
            """
            INSERT INTO dep_edges (src_decl_id, dst_decl_id, edge_type, crosses_wing, edge_source, edge_role, target_scope)
            VALUES (?, ?, ?, FALSE, 'stage2_kernel_ndjson', ?, ?);
            """,
            [src, dst, f"kernel_{role}", role, scope],
        )

    # Register only wipe_slice.spec in tcb_manifest
    con.execute(
        """
        INSERT INTO tcb_manifest VALUES
        ('symcrust.common.wipe_slice.spec', 'OPTIMIZER_BARRIER', 'ALL',
         'Volatile zeroization barrier preventing dead-store elimination.', 'auditor', 'deadbeef');
        """
    )
    con.execute(
        """
        INSERT INTO entrypoint_map VALUES
        ('mlkem_encaps_x86', 'ML-KEM-768', 'symcrust::mlkem::encapsulate',
         'symcrust.mlkem.encapsulate', 'symcrust.mlkem.encapsulate.spec', 'x86_64'),
        ('mlkem_decaps_arm', 'ML-KEM-768', 'symcrust::mlkem::decapsulate',
         'symcrust.mlkem.decapsulate', 'symcrust.mlkem.decapsulate.spec', 'aarch64');
        """
    )
    return con


def test_tcb_manifest_diff_partial_fixpoint_and_arch_coverage(tmp_path: pathlib.Path) -> None:
    con = _seed_facade_db(tmp_path / "facade.duckdb")
    try:
        # 1. Recipe 09: signed wipe_slice.spec is accepted; Lean.ofReduceBool, bad_axiom, sorryAx are flagged!
        q09 = (QUERIES_DIR / "09_tcb_manifest_diff.sql").read_text(encoding="utf-8")
        rows09 = con.execute(q09).fetchall()
        flagged = {(r[0], r[3], r[6]) for r in rows09}
        assert ("mlkem_encaps_x86", "symcrust.common.wipe_slice.spec", "UNAUTHORIZED_AXIOM") not in flagged
        assert ("mlkem_encaps_x86", "Lean.ofReduceBool", "NATIVE_DECIDE_OR_BV_DECIDE_COMPILER_TRUST") in flagged
        assert ("mlkem_decaps_arm", "symcrust.unregistered.bad_axiom", "UNAUTHORIZED_AXIOM") in flagged
        assert ("mlkem_decaps_arm", "sorryAx", "UNSOUND_SORRY_ESCAPE") in flagged

        # 2. Recipe 10: sample_ntt_loop passes (spec-linked), unspec_loop fails (no spec!)
        q10 = (QUERIES_DIR / "10_partial_fixpoint_audit.sql").read_text(encoding="utf-8")
        rows10 = {r[2]: r[5] for r in con.execute(q10).fetchall()}
        assert rows10["symcrust.mlkem.sample_ntt_loop"] == "PASS_SPEC_LINKED"
        assert rows10["symcrust.mlkem.unspec_loop"] == "FAIL_UNSPECIFIED_LOOP"

        # 3. Recipe 11: x86_64 verified (with compiler_trust=1), aarch64 fails (has sorryAx!)
        q11 = (QUERIES_DIR / "11_arch_coverage_matrix.sql").read_text(encoding="utf-8")
        rows11 = {(r[0], r[1]): (r[3], r[4], r[6]) for r in con.execute(q11).fetchall()}
        assert rows11[("ML-KEM-768", "x86_64")] == (1, 1, "PASS_FULLY_VERIFIED")
        assert rows11[("ML-KEM-768", "aarch64")] == (0, 0, "FAIL_PARTIAL_VERIFICATION")
    finally:
        con.close()
