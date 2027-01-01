# lean4export-dag

Bounded-RAM streaming constant-dependency DAG extractor, clean-room statement-graph projection tool, and Trust-Computing-Base (TCB) SQL auditor for **Lean 4 `lean4export 3.1.0`** (`.ndjson.zst` and plain `.ndjson`) kernel exports.

## Why Use `lean4export-dag`?
Standalone kernel checkers (such as Lean's paranoid kernel and `nanoda`) verify that proofs typecheck, **not** whether the theorem statements in a large Lean formalization mean what their names suggest, nor whether a verified software implementation relies on `native_decide` / `bv_decide` compiler-trust axioms or unverified FFI/hardware boundaries.

`lean4export-dag` converts massive `lean4export 3.1.0` kernel exports (from hundreds of megabytes up to **100 GB / 1.71 billion lines**) into a queryable DuckDB/Parquet constant-dependency graph and compact **clean-room statement-graph bundles** (typically **3,000×–83,000× smaller** than the raw `lean4export` stream by projecting down to statement-reachable declaration IDs and dependency edges while stripping expression terms and proof bodies) so reviewers can audit:
- **Exact statement cones (`compute_statement_cone`):** every project definition, type, and constructor a theorem statement transitively depends on (type-only from theorems, type+value through defs, zero proof-term noise, zero `_simp_*` leaks), guiding human specialists to the exact `.lean` definitions that require semantic review.
- **Graph-only transitive axioms (`compute_graph_only_axioms`):** computed strictly by walking `dep_edges` to `kind = 'axiom'` leaves (catching `sorryAx`, custom axioms, and Lean 4.31+ `_native.{native_decide,bv_decide,decide}` compiler-trust axioms).
- **Clean-room statement-graph projections (`cleanroom` / `verify-cleanroom`):** deterministic Zstd-compressed CSV subgraphs (`declarations_stmt.csv.zst`, `dep_edges_stmt.csv.zst`), `MANIFEST.json` (recording `.olean` scope provenance and `source_export_proof_status`), and `SHA256SUMS`. *(Note: clean-room bundles project the dependency graph only—they are not reversible compression of Lean expressions or proofs—and `verify-cleanroom` verifies offline bundle self-consistency, schema, zero orphans, and SHA-256 checksums without re-invoking Lean.)*
- **Verification-Facade & TCB Governance (`--init-tcb-tables` + Recipes `09–11`):** optional DuckDB tables (`tcb_manifest`, `entrypoint_map`, `audit_verdicts`) for auditing production Lean / Aeneas / FFI verification surfaces.

## Architecture (9 Bytes per `ie` Node)
- **Pass 1 (Single-pass `.ndjson.zst` or `.ndjson` stream + on-the-fly SHA-256):**
  - Stores every `ie` node across `ie_tag.bin` (`u8`), `ie_a.bin` (`u32`), `ie_b.bin` (`u32`), plus `let_overflow.bin` (`2 x u32` for `letE`).
  - Records all 6 `lean4export` declaration kinds (`axiom`, `def`, `thm`, `opaque`, `quot`, `inductive.{types,ctors,recs}`) with exact root `ie` IDs, `safety`, and `hints`.
- **Pass 2 (Shared read-only OS `mmap` iterative DFS):**
  - Walks each declaration's exact root `ie` IDs and emits **every** reachable `Expr.const.name` and `Expr.proj.typeName` (matching Lean's `getUsedConstantsAsSet`), tagged by `edge_role` (`type`, `value`, `inductive_type`, `ctor`, `rec_rule`, `quot`) and `target_scope` (`challenge`, `project`, `mathlib`, `lean_core`).
  - Supports **exact `.olean` module-provenance classification (`--module-map` via `scripts/export_module_map.lean`)** so custom project definitions added inside reopened Mathlib/core namespaces (e.g. `namespace PMF`, `namespace Matrix`, `namespace LinearMap`) are unfolded as project code while Mathlib/Batteries extensions under `Nat.*`/`List.*` are separated cleanly from Lean toolchain sysroot (`lean_core`). Falls back to dynamic namespace discovery with a Mathlib collision guard when no compiled `.olean` environment is available.

## Verified Cross-Ecosystem Benchmarks

| Repository / Export | Raw `lean4export` Size | Statement-Graph Bundle | Size Reduction | Root Parity | Source Export Proof Status |
|---|---:|---:|---:|---:|---|
| `constantterm/gln` (`Results-solution.ndjson.zst`, 29 headlines) | `99.74 GB` uncompressed (`1.71B` lines) | `~1.2 MB` | `~83,000×` | `29/29` (`100%`) | Full Solution (`0 sorryAx`, `0 unsafe`) |
| `anthropics/formal-math/lattices@6bb031d7` (385 theorems, full Solution, `.olean` provenance) | `4.0 GB` (`75.69M` lines) | `511.5 KB` (`5,970` decls, `111,120` edges) | `~8,200×` | `385/385` (`100%`, bit-identical CSVs across Challenge & Solution) | Full Solution (`0 sorryAx`, `0 unsafe`) |
| `openai/math@a2bbc6fd` (4 headline `ComparatorChallenges`, `.olean` provenance) | `444 MB` | `61.9 KB` (`1,100` decls, `11,516` edges) | `~7,500×` | `7/7` (`100%`) | **Challenge stubs (`sorryAx` placeholders — statements only)** |
| `openai/math@a2bbc6fd` (3 `enable_nanoda=false` Solutions, `.olean` provenance) | `684 MB` | `16.5 KB` (`499` decls, `3,080` edges) | `~43,000×` | `6/6` (`100%`) | Full Solution (`0 sorryAx`, `0 unsafe`) |

## Quickstart

```bash
uv venv
uv pip install -e ".[dev]"
uv run pytest -v
```

### 1. (Recommended) Export Exact `.olean` Module Provenance & Extract DAG

Because Lean 4 projects can reopen existing Mathlib/core namespaces (e.g., defining project helpers under `namespace PMF` or `namespace Matrix`), export the exact constant-to-module provenance map from the compiled Lean environment first (writes zero host paths):

```bash
lake env lean --run path/to/lean4export-dag/scripts/export_module_map.lean \
  module_map.tsv RootModule1 RootModule2
```

Then extract the `lean4export` stream (`.ndjson.zst` or plain `.ndjson`) with `--module-map`:

```bash
lean4export-dag extract \
  --zst-path path/to/export.ndjson.zst \
  --module-map module_map.tsv \
  --comparator-json path/to/comparator.json \
  --db-path warehouse.duckdb \
  --parquet-dir warehouse_parquet \
  --report-path extract_report.json \
  --workers 4
```

Add `--init-tcb-tables` to initialize the optional `tcb_manifest`, `entrypoint_map`, and `audit_verdicts` tables for SQL recipes `09–11`.

### 2. Build & Verify a Clean-Room Statement-Layer Bundle

```bash
lean4export-dag cleanroom \
  --db-path warehouse.duckdb \
  --comparator-json path/to/comparator.json \
  --out-dir cleanroom_bundle \
  --repo-url https://github.com/org/repo \
  --commit-sha <git-sha> \
  --toolchain leanprover/lean4:v4.34.1 \
  --parity-sample-limit 0

lean4export-dag verify-cleanroom --out-dir cleanroom_bundle
```

### 3. Run Audit SQL Recipes
See [`queries/README.md`](./queries/README.md) for all 11 ready-to-run DuckDB SQL recipes covering statement cones, graph-only axioms, non-constructive choice sweeps (`Classical.choose` / `Exists.choose`), custom instance shadowing, namespace leaf breakdowns, TCB manifest diffs (including Lean `v4.31+` `_native.{native_decide,bv_decide,decide}` axioms), `partial_fixpoint` loop audits, and hardware architecture coverage matrices.

### Status Outcomes
The JSON extraction report emits explicit fail-closed outcomes:
- `overall_status = "passed"`: whole-file axioms & safety passed (`axioms_in_export ⊆ permitted_axioms`, `0` `unsafe`/`partial`), `0` `ie` lookup misses, and every target declaration was found with `0` missing dependencies and strictly allowed transitive axioms.
- `overall_status = "not_checked"`: no `--targets` / `--comparator-json` supplied; whole-file axiom & safety checks still ran.
- `overall_status = "incomplete"` / `"failed"`: exit code `1` (missing target, missing dependency in `dep_edges`, disallowed axiom such as `sorryAx` or compiler-trust axioms, hash mismatch, or truncated stream).

## License
MIT — authored by [LostInIntrospection](https://github.com/LostInIntrospection).
