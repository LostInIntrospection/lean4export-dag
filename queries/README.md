# Ready-to-Run DuckDB Audit Queries (`lean4export-dag`)

Once you have built a Stage 2 DuckDB warehouse using `lean4export-dag extract`, run any of these self-contained SQL recipes directly in DuckDB CLI or Python:

```bash
duckdb warehouse.duckdb < queries/01_statement_cone.sql
```

## Core Statement & Axiom Audit Queries (`01–05`)

| File | What It Checks |
|---|---|
| [`01_statement_cone.sql`](./01_statement_cone.sql) | Semantic statement cone for a target theorem (type-only from theorems, type+value through defs) + unfiltered `_simp_*` leak check. |
| [`02_graph_only_axioms.sql`](./02_graph_only_axioms.sql) | Global & per-theorem graph-only axiom footprint (`propext`, `Classical.choice`, `Quot.sound`) and `unsafe`/`partial` check. |
| [`03_mathlib_leaves.sql`](./03_mathlib_leaves.sql) | Transitive Mathlib / Lean core leaf boundary and domain bucketing for any target declaration. |
| [`04_interface_callers.sql`](./04_interface_callers.sql) | Direct Stage 2 caller counts and `edge_role` breakdown for any project interface predicate. |
| [`05_custom_def_depth.sql`](./05_custom_def_depth.sql) | Transitive custom-definition count and max depth beneath a target theorem before hitting Mathlib/core. |

## Universal Statement-Fidelity Queries (`06–08`)

| File | What It Checks |
|---|---|
| [`06_nonconstructive_choice_sweep.sql`](./06_nonconstructive_choice_sweep.sql) | Sweeps theorem statement cones for non-constructive choice escapes (`Classical.choose`, `Exists.choose`, `Classical.epsilon`, `Nonempty.some`). |
| [`07_custom_instances_and_shadowing.sql`](./07_custom_instances_and_shadowing.sql) | Detects custom typeclass instances inside statement cones and bare-name shadowing of Mathlib/Lean core identifiers. |
| [`08_namespace_leaf_breakdown.sql`](./08_namespace_leaf_breakdown.sql) | Generic top-level namespace leaf breakdown (`Mathlib`, `Std`, `Init`, `Lean`, project namespaces) for any Lean 4 repository. |

## Verification-Facade & TCB Governance Queries (`09–11`, requires `--init-tcb-tables`)

| File | What It Checks |
|---|---|
| [`09_tcb_manifest_diff.sql`](./09_tcb_manifest_diff.sql) | Diffs the transitive kernel closure of registered entrypoints (`entrypoint_map`) against signed-off TCB entries (`tcb_manifest`), flagging `sorryAx`, compiler-trust axioms (`Lean.ofReduceBool`, `Lean.trustCompiler`, and Lean 4.31+ `_native.{native_decide,bv_decide,decide}` synthetic axioms), unauthorized axioms/opaques, and `unsafe`/`partial` declarations. |
| [`10_partial_fixpoint_audit.sql`](./10_partial_fixpoint_audit.sql) | Audits `partial_fixpoint` loops reachable from verified entrypoints and checks whether clean specification theorems discharge them. |
| [`11_arch_coverage_matrix.sql`](./11_arch_coverage_matrix.sql) | Builds a per-algorithm × target-architecture verification coverage matrix, flagging missing backends, `sorryAx`, and compiler-trust dependencies. |
