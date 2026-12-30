# Ready-to-Run DuckDB Audit Queries (`lean4export-dag`)

Once you have built `gln.duckdb` from MIT's `Results-solution.ndjson.zst` (`lean4export 3.1.0`) using `lean4export-dag`, you can run any of these self-contained SQL recipes directly in DuckDB CLI or Python:

```bash
duckdb gln.duckdb < queries/01_statement_cone.sql
```

| File | What It Checks |
|---|---|
| [`01_statement_cone.sql`](./01_statement_cone.sql) | Semantic statement cone for any `Results.*` theorem (type-only from theorems, type+value through defs) + `_simp_*` leak check. |
| [`02_graph_only_axioms.sql`](./02_graph_only_axioms.sql) | Global & per-theorem graph-only axiom footprint (`propext`, `Classical.choice`, `Quot.sound`) and `unsafe`/`partial` check. |
| [`03_mathlib_leaves.sql`](./03_mathlib_leaves.sql) | Transitive Mathlib / Lean core leaf boundary and domain bucketing for any target declaration. |
| [`04_interface_callers.sql`](./04_interface_callers.sql) | Direct Stage 2 caller counts and `edge_role` breakdown for any `Challenge.lean` interface predicate (e.g., `IsVariety` vs. `IsSmoothProper`). |
| [`05_custom_def_depth.sql`](./05_custom_def_depth.sql) | Transitive custom-definition count and max depth beneath any `Results.*` theorem before hitting Mathlib. |
