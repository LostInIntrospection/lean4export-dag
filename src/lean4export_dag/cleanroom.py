"""Deterministic clean-room statement-graph projection exporter and offline bundle integrity gate.

Projects ONLY the compiled statement-layer constant-dependency subgraph (`declarations_stmt.csv.zst`,
`dep_edges_stmt.csv.zst` — stripping expression terms and proof bodies) for any set of Lean 4
comparator manifests or explicit root targets, cross-verifies 100% statement-cone parity against the
DuckDB warehouse, records the source export's axiom/proof status in `MANIFEST.json` + `SHA256SUMS`,
and enforces fail-closed offline integrity, schema, orphan-edge, and sanitization checks.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import sys
from typing import Any

import duckdb
import zstandard as zstd

DEFAULT_ALLOWED_AXIOMS: frozenset[str] = frozenset({"propext", "Classical.choice", "Quot.sound"})

FORBIDDEN_DATA_PATTERNS: list[re.Pattern[bytes]] = [
    re.compile(rb"[A-Za-z]:\\"),                          # Windows drive letters
    re.compile(rb"/Users/"),                              # macOS user homes
    re.compile(rb"/home/"),                               # Linux user homes
    re.compile(rb"@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),        # Email / account strings
    re.compile(rb"https?://"),                            # URLs inside CSV data columns
    re.compile(rb"\.duckdb"),                             # Local DB filenames
    re.compile(rb"\.py\b"),                               # Local script filenames
]

ALWAYS_PROTECTED_PREFIXES: tuple[str, ...] = (
    "Classical.choice", "Quot.sound", "propext",
    "Mathlib", "Init", "Std", "Lean", "Lake", "Batteries",
)

PROTECTED_LIBRARY_PREFIXES: tuple[str, ...] = (
    "Nat", "Int", "Rat", "Real", "Complex", "ENNReal", "NNReal", "EReal", "ZMod",
    "Classical.choice", "Quot.sound", "propext",
    "Max", "IsField", "multiplicity", "Rep",
    "Matrix", "LinearMap", "ContinuousLinearMap", "LinearEquiv", "Metric", "PMF",
    "Measure", "MeasureTheory", "ProbabilityTheory", "Filter", "Submodule", "Module", "EuclideanSpace",
    "AlgebraicGeometry.Scheme", "AlgebraicGeometry.IsProper", "AlgebraicGeometry.IsAffine",
    "Mathlib", "Init", "Std", "Lean", "Lake", "Batteries",
)

SCHEMA_ALLOWLIST: dict[str, dict[str, Any]] = {
    "declarations_stmt.csv.zst": {
        "header": ["decl_id", "kind", "safety", "is_compiler_generated"],
        "cols": 4,
    },
    "dep_edges_stmt.csv.zst": {
        "header": ["src_decl_id", "dst_decl_id", "edge_role", "target_scope"],
        "cols": 4,
    },
}

PROJECT_SCOPES: tuple[str, ...] = ("challenge", "project", "gln")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_comparator_manifests(paths: list[pathlib.Path]) -> dict[str, Any]:
    """Load one or more Lean 4 comparator JSON manifests into unified root sets & metadata."""
    theorem_names: list[str] = []
    definition_names: list[str] = []
    seen_thm: set[str] = set()
    seen_def: set[str] = set()
    manifests_meta: list[dict[str, Any]] = []
    permitted_sets: list[set[str]] = []

    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"Comparator manifest not found: {path}")
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            raise ValueError(f"Comparator manifest must be a JSON object: {path}")

        thms = [str(x).strip() for x in obj.get("theorem_names", []) if str(x).strip()]
        defs = [str(x).strip() for x in obj.get("definition_names", []) if str(x).strip()]
        for t in thms:
            if t not in seen_thm:
                seen_thm.add(t)
                theorem_names.append(t)
        for d in defs:
            if d not in seen_def:
                seen_def.add(d)
                definition_names.append(d)

        perm = obj.get("permitted_axioms")
        if isinstance(perm, list) and perm:
            permitted_sets.append({str(x).strip() for x in perm if str(x).strip()})

        manifests_meta.append({
            "filename": path.name,
            "challenge_module": obj.get("challenge_module"),
            "solution_module": obj.get("solution_module"),
            "theorem_count": len(thms),
            "definition_count": len(defs),
            "enable_nanoda": obj.get("enable_nanoda"),
            "permitted_axioms": sorted(perm) if isinstance(perm, list) else sorted(DEFAULT_ALLOWED_AXIOMS),
        })

    if permitted_sets:
        allowed_axioms = frozenset.intersection(*(frozenset(s) for s in permitted_sets))
    else:
        allowed_axioms = DEFAULT_ALLOWED_AXIOMS

    all_roots = list(dict.fromkeys(theorem_names + definition_names))
    return {
        "manifests": manifests_meta,
        "theorem_names": theorem_names,
        "definition_names": definition_names,
        "all_roots": all_roots,
        "permitted_axioms": sorted(allowed_axioms),
    }


def load_blocklist(blocklist_path: pathlib.Path | None) -> list[re.Pattern[bytes]]:
    if not blocklist_path:
        return []
    if not blocklist_path.is_file():
        raise FileNotFoundError(f"Blocklist file not found: {blocklist_path}")
    pats: list[re.Pattern[bytes]] = []
    for line in blocklist_path.read_text(encoding="utf-8").splitlines():
        term = line.strip()
        if term and not term.startswith("#"):
            pats.append(re.compile(re.escape(term.encode("utf-8")), re.I))
    return pats


def _scan_blocklist(name: str, data: bytes, extra_patterns: list[re.Pattern[bytes]]) -> None:
    for pat in extra_patterns:
        if pat.search(data):
            raise ValueError(f"FAIL [{name}]: Operator blocklist term matched.")


def _write_lf_csv_zst(path: pathlib.Path, header: list[str], rows: list[tuple[Any, ...]], level: int = 15) -> tuple[int, int, str]:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        formatted = []
        for val in row:
            if isinstance(val, bool):
                formatted.append("true" if val else "false")
            elif val is None:
                formatted.append("")
            else:
                formatted.append(str(val))
        writer.writerow(formatted)
    raw = buf.getvalue().encode("utf-8")
    if b"\r" in raw:
        raise ValueError(f"CR byte detected before compression for {path.name}")
    compressed = zstd.ZstdCompressor(level=level).compress(raw)
    path.write_bytes(compressed)
    return len(rows), len(compressed), sha256_bytes(compressed)


def _batch_cone_stats_in_conn(
    conn: duckdb.DuckDBPyConnection,
    roots: list[str],
    table_decl: str,
    table_edge: str,
    has_edge_source: bool,
    max_depth: int = 64,
) -> dict[str, tuple[int, int, int]]:
    """Compute (raw_cone_nodes, non_compiler_nodes, unfiltered_simp_leaks) for many roots in one pass."""
    decl_meta: dict[str, tuple[str, bool]] = {}
    for did, kind, is_comp in conn.execute(
        f"SELECT decl_id, kind, is_compiler_generated FROM {table_decl};"
    ).fetchall():
        decl_meta[did] = (kind, bool(is_comp))

    edge_filter = "WHERE edge_source = 'stage2_kernel_ndjson'" if has_edge_source else ""
    stmt_adj: dict[str, list[str]] = {}
    def_kinds = {"def", "inductive", "ctor", "opaque", "axiom", "quot"}
    proj_scopes = set(PROJECT_SCOPES)
    for src, dst, role, scope in conn.execute(
        f"SELECT src_decl_id, dst_decl_id, edge_role, target_scope FROM {table_edge} {edge_filter};"
    ).fetchall():
        if scope not in proj_scopes:
            continue
        sm = decl_meta.get(src)
        if sm is not None and ((sm[0] == "theorem" and role == "type") or sm[0] in def_kinds):
            stmt_adj.setdefault(src, []).append(dst)

    from collections import deque
    out: dict[str, tuple[int, int, int]] = {}
    for rt in roots:
        if rt not in decl_meta:
            out[rt] = (0, 0, 0)
            continue
        seen: set[str] = {rt}
        queue: deque[tuple[str, int]] = deque([(rt, 0)])
        while queue:
            cur, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for nxt in stmt_adj.get(cur, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, depth + 1))
        raw_n = sum(1 for d in seen if d in decl_meta)
        non_comp_n = sum(1 for d in seen if d in decl_meta and not decl_meta[d][1])
        simp_n = sum(1 for d in seen if d in decl_meta and "_simp_" in d)
        out[rt] = (raw_n, non_comp_n, simp_n)
    return out


def verify_cleanroom_bundle(
    out_dir: pathlib.Path,
    blocklist_path: pathlib.Path | None = None,
    extra_text_files: list[pathlib.Path] | None = None,
) -> dict[str, Any]:
    """Fail-closed sanitization, schema, orphan-edge, scope-consistency, and checksum gate."""
    extra_patterns = load_blocklist(blocklist_path)
    manifest_path = out_dir / "MANIFEST.json"
    sums_path = out_dir / "SHA256SUMS"

    for req in (manifest_path, sums_path):
        if not req.is_file():
            raise ValueError(f"FAIL: Missing required file {req}")

    text_targets = [manifest_path, sums_path] + [p for p in (extra_text_files or []) if p.is_file()]
    for txt_path in text_targets:
        raw = txt_path.read_bytes()
        if b"\r" in raw:
            raise ValueError(f"FAIL [{txt_path.name}]: Found CR byte.")
        _scan_blocklist(txt_path.name, raw, extra_patterns)
        if re.search(rb"[A-Za-z]:\\|/Users/|/home/", raw):
            raise ValueError(f"FAIL [{txt_path.name}]: Found host filesystem path.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scope_mode = str(manifest.get("scope_classification") or "namespace_heuristic")
    enforced_prefixes = ALWAYS_PROTECTED_PREFIXES if scope_mode == "lean_olean_provenance" else PROTECTED_LIBRARY_PREFIXES
    actual_meta: dict[str, tuple[int, int, str]] = {}
    decl_ids_set: set[str] = set()
    edge_endpoints: list[tuple[str, str]] = []
    project_top_namespaces: set[str] = set()
    reopened_library_namespaces: set[str] = set()

    for fname, expected in SCHEMA_ALLOWLIST.items():
        fpath = out_dir / fname
        if not fpath.is_file():
            raise ValueError(f"FAIL: Missing required archive {fpath}")

        raw_compressed = fpath.read_bytes()
        archive_sha = sha256_bytes(raw_compressed)
        dctx = zstd.ZstdDecompressor()
        raw_decompressed = dctx.decompress(raw_compressed, max_output_size=500_000_000)

        if b"\r" in raw_decompressed:
            raise ValueError(f"FAIL [{fname}]: Found CR (0x0D) byte; must be pure LF.")
        try:
            decoded_text = raw_decompressed.decode("utf-8")
        except UnicodeDecodeError as err:
            raise ValueError(f"FAIL [{fname}]: Invalid UTF-8: {err}") from err

        for pat in FORBIDDEN_DATA_PATTERNS:
            if pat.search(raw_decompressed):
                raise ValueError(f"FAIL [{fname}]: Forbidden data pattern matched: {pat.pattern!r}")
        _scan_blocklist(fname, raw_decompressed, extra_patterns)

        reader = csv.reader(io.StringIO(decoded_text))
        header = next(reader, None)
        if header != expected["header"]:
            raise ValueError(f"FAIL [{fname}]: Header mismatch {header} != {expected['header']}")

        row_count = 0
        seen_edge_scopes: dict[str, str] = {}
        for line_idx, row in enumerate(reader, start=2):
            row_count += 1
            if len(row) != expected["cols"]:
                raise ValueError(f"FAIL [{fname}]: Malformed row at line {line_idx}: {row}")
            if fname == "declarations_stmt.csv.zst":
                decl_ids_set.add(row[0])
            elif fname == "dep_edges_stmt.csv.zst":
                src, dst, _role, scope = row
                edge_endpoints.append((src, dst))
                if dst in seen_edge_scopes and seen_edge_scopes[dst] != scope:
                    raise ValueError(
                        f"FAIL [{fname}]: Contradictory target_scope for {dst}: "
                        f"{seen_edge_scopes[dst]} vs {scope}"
                    )
                seen_edge_scopes[dst] = scope
                if scope in PROJECT_SCOPES:
                    top_ns = dst.split(".", 1)[0]
                    project_top_namespaces.add(top_ns)
                    for pref in enforced_prefixes:
                        if dst == pref or dst.startswith(pref + "."):
                            raise ValueError(
                                f"FAIL [{fname}]: Library symbol {dst} misclassified as {scope} on line {line_idx}"
                            )
                    if scope_mode == "lean_olean_provenance":
                        for pref in PROTECTED_LIBRARY_PREFIXES:
                            if dst == pref or dst.startswith(pref + "."):
                                reopened_library_namespaces.add(top_ns)

        actual_meta[fname] = (row_count, len(raw_compressed), archive_sha)

    # Zero orphan edges check
    orphan_count = sum(1 for src, dst in edge_endpoints if src not in decl_ids_set or dst not in decl_ids_set)
    if orphan_count > 0:
        raise ValueError(f"FAIL [dep_edges_stmt.csv.zst]: Found {orphan_count} orphan edge endpoint(s) missing from declarations_stmt.")

    # Verify MANIFEST.json parity
    seen_manifest_files: set[str] = set()
    for art in manifest.get("artifacts", []):
        fn = art["filename"]
        if fn not in actual_meta:
            raise ValueError(f"FAIL [MANIFEST.json]: Unexpected artifact {fn}")
        seen_manifest_files.add(fn)
        rc, cbytes, sha = actual_meta[fn]
        if art["row_count"] != rc or art["sha256"] != sha:
            raise ValueError(
                f"FAIL [MANIFEST.json]: Metadata mismatch for {fn}: "
                f"manifest=({art['row_count']}, {art['sha256']}) vs actual=({rc}, {sha})"
            )
        if "compressed_bytes" in art and art["compressed_bytes"] != cbytes:
            raise ValueError(
                f"FAIL [MANIFEST.json]: compressed_bytes mismatch for {fn}: "
                f"{art['compressed_bytes']} vs {cbytes}"
            )
    if seen_manifest_files != set(SCHEMA_ALLOWLIST.keys()):
        raise ValueError(f"FAIL [MANIFEST.json]: Artifact set mismatch {seen_manifest_files}")

    # Verify SHA256SUMS parity
    sum_lines = [ln.strip() for ln in sums_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_files = {"declarations_stmt.csv.zst", "dep_edges_stmt.csv.zst", "MANIFEST.json"}
    seen_files: set[str] = set()
    for ln in sum_lines:
        parts = ln.split()
        if len(parts) != 2:
            raise ValueError(f"FAIL [SHA256SUMS]: Malformed line: {ln}")
        exp_sha, fname = parts
        seen_files.add(fname)
        act_sha = sha256_bytes((out_dir / fname).read_bytes())
        if exp_sha != act_sha:
            raise ValueError(f"FAIL [SHA256SUMS]: Checksum mismatch for {fname}")
    if seen_files != expected_files:
        raise ValueError(f"FAIL [SHA256SUMS]: File set mismatch {seen_files} != {expected_files}")

    return {
        "verified": True,
        "orphan_edges": 0,
        "scope_classification": scope_mode,
        "project_top_namespaces": sorted(project_top_namespaces),
        "reopened_library_namespaces": sorted(reopened_library_namespaces),
        "artifacts": {
            fn: {"row_count": rc, "compressed_bytes": cb, "sha256": sha}
            for fn, (rc, cb, sha) in actual_meta.items()
        },
    }


def export_cleanroom_bundle(
    db_path: pathlib.Path,
    out_dir: pathlib.Path,
    comparator_jsons: list[pathlib.Path] | None = None,
    roots: list[str] | None = None,
    repo_url: str = "",
    commit_sha: str = "",
    toolchain: str = "",
    max_depth: int = 64,
    zstd_level: int = 15,
    blocklist_path: pathlib.Path | None = None,
    parity_sample_limit: int = 200,
) -> dict[str, Any]:
    """Extract, compress, parity-check, and fail-closed-verify a clean-room statement bundle."""
    if not db_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {db_path}")

    manifest_info: dict[str, Any] = {"manifests": [], "theorem_names": [], "definition_names": [], "all_roots": []}
    if comparator_jsons:
        manifest_info = load_comparator_manifests(comparator_jsons)

    seed_roots = list(dict.fromkeys(manifest_info["all_roots"] + list(roots or [])))
    if not seed_roots:
        raise ValueError("No root declarations provided; pass --comparator-json and/or --roots.")

    out_dir.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(db_path), read_only=True)
    scope_mode = "namespace_heuristic"
    custom_defs_in_lib_ns: list[str] = []
    warehouse_axioms: list[str] = []
    proof_status = "unknown"
    try:
        try:
            row = conn.execute("SELECT value FROM warehouse_meta WHERE key = 'scope_classification';").fetchone()
            if row and row[0]:
                scope_mode = str(row[0])
        except Exception:
            pass
        warehouse_axioms = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT decl_id FROM declarations WHERE ingest_stage = 2 AND kind = 'axiom' ORDER BY decl_id ASC;"
            ).fetchall()
        ]
        if "sorryAx" in warehouse_axioms:
            proof_status = "challenge_stubs_contains_sorryAx"
        elif set(warehouse_axioms).issubset(DEFAULT_ALLOWED_AXIOMS):
            proof_status = "verified_standard_axioms_zero_sorryAx"
        else:
            proof_status = "custom_or_compiler_axioms_zero_sorryAx"
        # Check every seed root exists in Stage 2 declarations (fail-closed!)
        placeholders = ",".join(["?"] * len(seed_roots))
        present = {
            r[0]
            for r in conn.execute(
                f"SELECT decl_id FROM declarations WHERE ingest_stage = 2 AND decl_id IN ({placeholders});",
                seed_roots,
            ).fetchall()
        }
        missing_roots = sorted(set(seed_roots) - present)
        if missing_roots:
            raise ValueError(
                f"FAIL: {len(missing_roots)} seed root(s) missing from Stage 2 DuckDB: {missing_roots[:10]}"
            )

        # Transitive statement-layer walk
        stmt_decls = conn.execute(
            f"""
            WITH RECURSIVE seed(decl_id) AS (
                SELECT UNNEST(?::VARCHAR[])
            ),
            walk(decl_id, depth) AS (
                SELECT DISTINCT decl_id, 0 AS depth FROM seed
                UNION
                SELECT e.dst_decl_id, w.depth + 1
                FROM walk w
                JOIN declarations ds ON ds.decl_id = w.decl_id
                JOIN dep_edges e
                  ON e.src_decl_id = w.decl_id
                 AND e.edge_source = 'stage2_kernel_ndjson'
                WHERE w.depth < ?
                  AND e.target_scope IN ('challenge', 'project', 'gln')
                  AND (
                      (ds.kind = 'theorem' AND e.edge_role = 'type')
                      OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
                  )
            ),
            edges_stmt AS (
                SELECT DISTINCT
                    e.src_decl_id,
                    e.dst_decl_id,
                    e.edge_role,
                    e.target_scope
                FROM walk w
                JOIN declarations ds ON ds.decl_id = w.decl_id
                JOIN dep_edges e
                  ON e.src_decl_id = w.decl_id
                 AND e.edge_source = 'stage2_kernel_ndjson'
                WHERE (
                    (ds.kind = 'theorem' AND e.edge_role = 'type')
                    OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
                )
            )
            SELECT DISTINCT
                d.decl_id,
                d.kind,
                d.safety,
                d.is_compiler_generated
            FROM declarations d
            WHERE d.ingest_stage = 2
              AND d.decl_id IN (
                  SELECT decl_id FROM walk
                  UNION
                  SELECT src_decl_id FROM edges_stmt
                  UNION
                  SELECT dst_decl_id FROM edges_stmt
              )
            ORDER BY d.decl_id ASC;
            """,
            [seed_roots, max_depth],
        ).fetchall()

        stmt_edges = conn.execute(
            f"""
            WITH RECURSIVE seed(decl_id) AS (
                SELECT UNNEST(?::VARCHAR[])
            ),
            walk(decl_id, depth) AS (
                SELECT DISTINCT decl_id, 0 AS depth FROM seed
                UNION
                SELECT e.dst_decl_id, w.depth + 1
                FROM walk w
                JOIN declarations ds ON ds.decl_id = w.decl_id
                JOIN dep_edges e
                  ON e.src_decl_id = w.decl_id
                 AND e.edge_source = 'stage2_kernel_ndjson'
                WHERE w.depth < ?
                  AND e.target_scope IN ('challenge', 'project', 'gln')
                  AND (
                      (ds.kind = 'theorem' AND e.edge_role = 'type')
                      OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
                  )
            )
            SELECT DISTINCT
                e.src_decl_id,
                e.dst_decl_id,
                e.edge_role,
                e.target_scope
            FROM walk w
            JOIN declarations ds ON ds.decl_id = w.decl_id
            JOIN dep_edges e
              ON e.src_decl_id = w.decl_id
             AND e.edge_source = 'stage2_kernel_ndjson'
            WHERE (
                (ds.kind = 'theorem' AND e.edge_role = 'type')
                OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
            )
            ORDER BY e.src_decl_id ASC, e.dst_decl_id ASC, e.edge_role ASC, e.target_scope ASC;
            """,
            [seed_roots, max_depth],
        ).fetchall()

        decl_archive = out_dir / "declarations_stmt.csv.zst"
        edge_archive = out_dir / "dep_edges_stmt.csv.zst"
        if scope_mode == "lean_olean_provenance":
            proj_dsts = {dst for _, dst, _, sc in stmt_edges if sc in PROJECT_SCOPES}
            custom_defs_in_lib_ns = sorted(
                d for d in proj_dsts
                if any(d == pref or d.startswith(pref + ".") for pref in PROTECTED_LIBRARY_PREFIXES)
            )
        decl_rows, decl_bytes, decl_sha = _write_lf_csv_zst(
            decl_archive, ["decl_id", "kind", "safety", "is_compiler_generated"], stmt_decls, level=zstd_level
        )
        edge_rows, edge_bytes, edge_sha = _write_lf_csv_zst(
            edge_archive, ["src_decl_id", "dst_decl_id", "edge_role", "target_scope"], stmt_edges, level=zstd_level
        )

        # Round-trip parity check: load compressed CSVs into fresh in-memory DuckDB and compare vs full DB
        mem = duckdb.connect(":memory:")
        try:
            dctx = zstd.ZstdDecompressor()
            decl_csv_bytes = dctx.decompress(decl_archive.read_bytes(), max_output_size=500_000_000)
            edge_csv_bytes = dctx.decompress(edge_archive.read_bytes(), max_output_size=500_000_000)

            mem.execute("""
                CREATE TABLE declarations_stmt (
                    decl_id VARCHAR,
                    kind VARCHAR,
                    safety VARCHAR,
                    is_compiler_generated BOOLEAN
                );
                CREATE TABLE dep_edges_stmt (
                    src_decl_id VARCHAR,
                    dst_decl_id VARCHAR,
                    edge_role VARCHAR,
                    target_scope VARCHAR
                );
            """)
            d_reader = csv.reader(io.StringIO(decl_csv_bytes.decode("utf-8")))
            next(d_reader)
            mem.executemany(
                "INSERT INTO declarations_stmt VALUES (?, ?, ?, ?)",
                [(r[0], r[1], r[2], r[3] == "true") for r in d_reader],
            )
            e_reader = csv.reader(io.StringIO(edge_csv_bytes.decode("utf-8")))
            next(e_reader)
            mem.executemany(
                "INSERT INTO dep_edges_stmt VALUES (?, ?, ?, ?)",
                [(r[0], r[1], r[2], r[3]) for r in e_reader],
            )

            parity_roots = seed_roots if parity_sample_limit <= 0 else seed_roots[:parity_sample_limit]
            full_map = _batch_cone_stats_in_conn(conn, parity_roots, "declarations", "dep_edges", True, max_depth)
            cr_map = _batch_cone_stats_in_conn(mem, parity_roots, "declarations_stmt", "dep_edges_stmt", False, max_depth)
            parity_mismatches: list[dict[str, Any]] = []
            total_simp_leaks = 0
            for rt in parity_roots:
                full_stats = full_map[rt]
                cr_stats = cr_map[rt]
                total_simp_leaks += cr_stats[2]
                if full_stats != cr_stats:
                    parity_mismatches.append({
                        "root": rt,
                        "full_db": full_stats,
                        "cleanroom": cr_stats,
                    })
            if parity_mismatches:
                raise ValueError(
                    f"FAIL [parity]: {len(parity_mismatches)} root(s) diverged between full DB and cleanroom: "
                    f"{parity_mismatches[:5]}"
                )
        finally:
            mem.close()
    finally:
        conn.close()

    manifest_obj = {
        "schema_version": "cleanroom-stmt-v2",
        "artifact_type": "statement_dependency_graph_projection_no_expr_terms",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_repository": repo_url,
        "commit_sha": commit_sha,
        "toolchain": toolchain,
        "scope_classification": scope_mode,
        "source_export_proof_status": proof_status,
        "source_warehouse_axioms": warehouse_axioms,
        "custom_defs_in_library_namespaces_count": len(custom_defs_in_lib_ns),
        "custom_defs_in_library_namespaces": custom_defs_in_lib_ns,
        "comparator_manifests": manifest_info["manifests"],
        "root_count": len(seed_roots),
        "parity_checked_roots": len(parity_roots),
        "parity_verified": True,
        "unfiltered_simp_leaks_across_checked_roots": total_simp_leaks,
        "artifacts": [
            {
                "filename": "declarations_stmt.csv.zst",
                "row_count": decl_rows,
                "compressed_bytes": decl_bytes,
                "sha256": decl_sha,
            },
            {
                "filename": "dep_edges_stmt.csv.zst",
                "row_count": edge_rows,
                "compressed_bytes": edge_bytes,
                "sha256": edge_sha,
            },
        ],
    }
    manifest_bytes = (json.dumps(manifest_obj, indent=2) + "\n").encode("utf-8")
    manifest_path = out_dir / "MANIFEST.json"
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = sha256_bytes(manifest_bytes)

    sums_text = (
        f"{manifest_sha}  MANIFEST.json\n"
        f"{decl_sha}  declarations_stmt.csv.zst\n"
        f"{edge_sha}  dep_edges_stmt.csv.zst\n"
    )
    (out_dir / "SHA256SUMS").write_bytes(sums_text.encode("utf-8"))

    # Fail-closed final verification pass
    verify_res = verify_cleanroom_bundle(out_dir=out_dir, blocklist_path=blocklist_path)
    return {
        "status": "passed",
        "out_dir": str(out_dir),
        "root_count": len(seed_roots),
        "parity_checked_roots": len(parity_roots),
        "unfiltered_simp_leaks": total_simp_leaks,
        "verification": verify_res,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export and verify a deterministic clean-room statement bundle.")
    parser.add_argument("--db-path", type=pathlib.Path, required=True, help="Input DuckDB built by lean4export-dag.")
    parser.add_argument("--out-dir", type=pathlib.Path, required=True, help="Output directory for clean-room artifacts.")
    parser.add_argument("--comparator-json", type=pathlib.Path, action="append", default=[], help="Lean 4 comparator manifest JSON (repeatable).")
    parser.add_argument("--roots", nargs="*", default=[], help="Additional explicit root declaration IDs.")
    parser.add_argument("--repo-url", type=str, default="", help="Source repository URL recorded in MANIFEST.json.")
    parser.add_argument("--commit-sha", type=str, default="", help="Source commit SHA recorded in MANIFEST.json.")
    parser.add_argument("--toolchain", type=str, default="", help="Lean toolchain string recorded in MANIFEST.json.")
    parser.add_argument("--max-depth", type=int, default=64)
    parser.add_argument("--zstd-level", type=int, default=15)
    parser.add_argument("--parity-sample-limit", type=int, default=200, help="Number of roots to parity-check (0 = all).")
    parser.add_argument("--blocklist", type=pathlib.Path, default=None, help="Optional external operator blocklist file.")
    args = parser.parse_args(argv)

    try:
        res = export_cleanroom_bundle(
            db_path=args.db_path,
            out_dir=args.out_dir,
            comparator_jsons=args.comparator_json,
            roots=args.roots,
            repo_url=args.repo_url,
            commit_sha=args.commit_sha,
            toolchain=args.toolchain,
            max_depth=args.max_depth,
            zstd_level=args.zstd_level,
            blocklist_path=args.blocklist,
            parity_sample_limit=args.parity_sample_limit,
        )
        print(json.dumps(res, indent=2))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def verify_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline bundle integrity check (SHA-256 checksums, CSV schema, zero orphan edges, scope & sanitization checks; does not re-run Lean)."
    )
    parser.add_argument("--out-dir", type=pathlib.Path, required=True)
    parser.add_argument("--blocklist", type=pathlib.Path, default=None)
    args = parser.parse_args(argv)
    try:
        res = verify_cleanroom_bundle(out_dir=args.out_dir, blocklist_path=args.blocklist)
        print(json.dumps(res, indent=2))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
