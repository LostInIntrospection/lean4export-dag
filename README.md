# lean4export-dag

Lossless, bounded-RAM streaming extractor for **Lean 4 `lean4export 3.1.0` `.ndjson.zst`** kernel exports into partitioned Zstd Parquet and DuckDB, with **graph-only transitive axiom verification** and `edge_role` / `target_scope` separation.

## Why Use `lean4export-dag`?
Standalone kernel checkers (such as Lean's paranoid kernel and `nanoda`) verify that proofs typecheck, **not** whether the theorem statements in a 37,779-line `Challenge.lean` mean what their names suggest. `lean4export-dag` converts massive `lean4export 3.1.0` `.ndjson.zst` exports (e.g. `constantterm/gln`'s `Results-solution.ndjson.zst` at **12.19 GB compressed / 99.74 GB uncompressed / 1.71 billion lines**) into a queryable DuckDB/Parquet dependency graph so reviewers can trace **every definition a theorem statement depends on** (`compute_statement_cone`), as well as compute graph-only transitive axioms (`compute_graph_only_axioms`).

Pass `--decl-list <names-Results.txt|comparator.json>` (recommended for exact declaration-level scope tagging without prefix collisions) and optionally `--project-root <path-to-lean-repo>`. Use a fresh DuckDB file when upgrading from earlier builds.

`lean4export-dag` uses a two-pass flat binary representation (**9 bytes per `ie` node**):
- **Pass 1 (Single-pass zstd stream + on-the-fly SHA-256):**
  - Stores every `ie` node across `ie_tag.bin` (`u8`), `ie_a.bin` (`u32`), `ie_b.bin` (`u32`), plus `let_overflow.bin` (`2 x u32` for `letE`).
  - Records all 6 `lean4export` declaration kinds (`axiom`, `def`, `thm`, `opaque`, `quot`, `inductive.{types,ctors,recs}`) with exact root `ie` IDs, `safety`, and `hints`.
- **Pass 2 (Shared read-only OS `mmap` iterative DFS):**
  - Walks each declaration's exact root `ie` IDs and emits **every** reachable `Expr.const.name` and `Expr.proj.typeName` (matching Lean's `getUsedConstantsAsSet`), tagged by `edge_role` (`type`, `value`, `inductive_type`, `ctor`, `rec_rule`, `quot`) and `target_scope` (`challenge`, `gln`, `mathlib`, `lean_core`).
- **Graph-Only Transitive Axiom Verification:**
  - Computes each declaration's transitive axiom footprint strictly by walking `dep_edges` until reaching `kind = 'axiom'` leaves (no hardcoded global axiom stamping).

## Verified Benchmark (`constantterm/gln` `Results-solution.ndjson.zst`)

| Metric | Measured Result |
|---|---|
| Input archive | `12,186,304,173 B` compressed / `99,741,333,546 B` uncompressed (`1,714,615,667` lines) |
| Pass 1 (`ie` nodes / names / decls) | `1,691,763,039` `ie` nodes (`0` non-monotonic), `20,514,151` names, `2,375,809` decls |
| Pass 1 peak RSS & throughput | **`3.64 GB` RAM**, `70.3 MB/s` (`1,353s`), `14.45 GB` flat DAG on disk |
| Pass 2 (`mmap` DFS, 4 workers) | **`246,216,165` kernel edges*** (`0` lookup misses, `8.24 GB` max worker RSS, `509s`) |
| DuckDB load peak RSS | **`16.44 GB` RAM** (`316s`) |
| `unsafe` / `partial` declarations | `0` |

*\*Benchmark measured prior to adding `inductive -> ctor` edges; total edge count with constructor links is slightly higher.*

## Quickstart

```bash
uv venv
uv pip install -e ".[dev]"
pytest -v
```

Run against a `lean4export 3.1.0` `.ndjson.zst` archive:

```bash
lean4export-dag --zst path/to/Results-solution.ndjson.zst --db lean4export.duckdb --workers 4
```

## License
MIT — authored by [LostInIntrospection](https://github.com/LostInIntrospection).
