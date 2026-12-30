# Monolithic Stage 2 Metrics for All 29 `Results.*` Headlines (15 Verbatim-Audited + 14 Metrics-Only)

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `99.74 GB` uncompressed, `2,375,809` exported declarations)  
**DuckDB Snapshot:** `246,216,165` Stage 2 kernel edges (`type`, `value`, `ctor`, `rec_rule`, `inductive_type`, `quot`). *(Note: if you rebuild with a newer `lean4export-dag` commit that adds extra constructor/projection edges, raw edge totals may differ slightly; all SQL queries in `queries/` reproduce these exact columns on the corresponding DuckDB database.)*

---

## Global Export Purity Check (`queries/02_graph_only_axioms.sql`)

- **Exported axioms (`kind = 'axiom'`):** strictly `["Classical.choice", "Quot.sound", "propext"]` (`0` custom axioms)
- **Non-safe declarations (`safety != 'safe'`):** **`0`** across all `2,375,809` Stage 2 declarations
- **Unfiltered `_simp_*` leaks (`queries/01_statement_cone.sql`, counted BEFORE compiler-generated filtering):** **`0`** across all 29 headlines
- **Strict type-only Mathlib boundary (`queries/03_mathlib_leaves.sql`):** excludes proof-body (`edge_role = 'value'`) edges from theorems, restoring exact parity (`Results.ramanujan` == `Results.ramanujan_selberg` at `570` leaves; `Results.hasse_weil_smooth_proper` `1,585` ≤ `Results.automorphyOfMotives` `1,693`).

---

## Complete 29-Row Reference Table (Ordered by `Challenge.lean` Line)

| # | Headline Theorem | `Challenge.lean` Lines | Raw Cone | Non-Comp Cone | Unfiltered `_simp_` | Mathlib Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Coverage |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `Results.words` | `L37621–L37625` | 2,530 | 1,372 | 0 | 2,055 | 86 | 137 | 158 | 156 | 13 | 43 | Verbatim (`LLC` / `IsLocalLanglandsData`) |
| 2 | `Results.cusp_forms_are_covers` | `L37627–L37628` | 639 | 448 | 0 | 967 | 54 | 0 | 83 | 111 | 12 | 9 | Metrics only |
| 3 | `Results.ramanujan_selberg` | `L37630–L37632` | 125 | 112 | 0 | 570 | 35 | 0 | 45 | 81 | 10 | 1 | Verbatim (`Model.Ramanujan` `‖z‖ = 1`) |
| 4 | `Results.riemann_hypothesis_standard_and_pairs` | `L37634–L37637` | 541 | 441 | 0 | 957 | 54 | 0 | 85 | 108 | 12 | 5 | Verbatim (`_root_.RiemannHypothesis`) |
| 5 | `Results.base_change_induction_strong_artin` | `L37639–L37641` | 638 | 500 | 0 | 1,002 | 62 | 0 | 99 | 106 | 12 | 7 | Verbatim (`Transfers` / `StrongArtin`) |
| 6 | `Results.purity_and_riemann_hypothesis` | `L37643–L37645` | 974 | 571 | 0 | 1,304 | 63 | 0 | 106 | 131 | 13 | 20 | Metrics only |
| 7 | `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 164 | 132 | 0 | 545 | 37 | 0 *(+1 LSeries)* | 69 | 56 | 8 | 6 | Verbatim (`EigenvalueOneQuarterClassicalForms`) |
| 8 | `Results.cusp_forms_equiv_irreducible_representations` | `L37650–L37656` | 602 | 464 | 0 | 891 | 47 | 0 | 81 | 112 | 14 | 8 | Metrics only |
| 9 | `Results.functoriality_all_representations` | `L37658–L37659` | 2,059 | 1,311 | 0 | 1,688 | 85 | 0 | 138 | 145 | 12 | 20 | Verbatim (`OtherForms` / `Forms.{transfer,trick,lift}`) |
| 10 | `Results.galois_to_automorphic` | `L37661–L37662` | 550 | 357 | 0 | 1,055 | 40 | 136 | 79 | 83 | 6 | 27 | Verbatim (`Field.GeometricRepresentations` / `Model.Geometric`) |
| 11 | `Results.riemann_hypothesis_automorphic_and_sato_tate` | `L37664–L37670` | 1,273 | 865 | 0 | 1,512 | 62 | 136 | 120 | 123 | 14 | 33 | Verbatim (`LocalFactors` / `IsSerreFactors` / `LanglandsGroup`) |
| 12 | `Results.automorphic_to_galois` | `L37672–L37675` | 1,242 | 679 | 0 | 1,436 | 70 | 0 | 118 | 127 | 12 | 19 | Verbatim (`Model.AdicReciprocity` / `IsAut`) |
| 13 | `Results.arithmetic_representations_de_rham` | `L37677–L37679` | 961 | 576 | 0 | 1,355 | 67 | 0 | 101 | 127 | 14 | 20 | Metrics only |
| 14 | `Results.weight_monodromy_theorem` | `L37681–L37682` | 1,317 | 645 | 0 | 1,421 | 32 | 136 | 103 | 68 | 0 | 41 | Metrics only |
| 15 | `Results.artin_type_implies_artin` | `L37684` | 954 | 516 | 0 | 1,071 | 55 | 0 | 98 | 103 | 11 | 6 | Verbatim + Stage 2 metrics |
| 16 | `Results.weights_zero_one_iff_abelian_varieties` | `L37686–L37690` | 1,364 | 798 | 0 | 1,733 | 66 | 148 | 116 | 131 | 12 | 43 | Metrics only |
| 17 | `Results.hasse_weil_smooth_proper` | `L37692–L37697` | 1,445 | 910 | 0 | 1,585 | 50 | 217 | 113 | 104 | 11 | 36 | Metrics only |
| 18 | `Results.section_conjecture_theorem` | `L37699–L37723` | 892 | 534 | 0 | 1,063 | 23 | 100 | 84 | 51 | 0 | 31 | Metrics only |
| 19 | `Results.p_curvature_theorem` | `L37725–L37728` | 235 | 147 | 0 | 533 | 11 | 53 | 54 | 6 | 0 | 20 | Metrics only |
| 20 | `Results.ramanujan` | `L37730` | 125 | 112 | 0 | 570 | 35 | 0 | 45 | 81 | 10 | 1 | Verbatim (`type_of% @ramanujan_selberg`) |
| 21 | `Results.riemannForMotives` | `L37732` | 2,186 | 1,322 | 0 | 2,128 | 76 | 217 | 142 | 144 | 14 | 49 | Metrics only |
| 22 | `Results.automorphyOfMotives` | `L37734` | 1,534 | 987 | 0 | 1,693 | 64 | 217 | 121 | 109 | 12 | 36 | Metrics only |
| 23 | `Results.grandRiemann` | `L37736` | 1,400 | 968 | 0 | 1,568 | 63 | 136 | 127 | 127 | 14 | 33 | Verbatim (`Model.GrandRiemann`) |
| 24 | `Results.eigenvalueOneQuarter` | `L37738` | 1,018 | 568 | 0 | 1,151 | 64 | 0 *(+1 LSeries)* | 116 | 108 | 11 | 6 | Verbatim + Stage 2 metrics |
| 25 | `Results.points_are_zeros_definition` | `L37753` | 185 | 123 | 0 | 258 | 0 | 0 | 6 | 16 | 0 | 4 | Verbatim (`faithful_to_stated_abstraction`) |
| 26 | `Results.shtukas_definition` | `L37755` | 652 | 468 | 0 | 652 | 1 | 0 | 39 | 60 | 20 | 17 | Verbatim + Stage 2 metrics |
| 27 | `Results.periodRings` | `L37757` | 715 | 321 | 0 | 620 | 18 | 0 | 72 | 19 | 0 | 0 | Metrics only |
| 28 | `Results.arthurForm` | `L37770–L37773` | 74 | 48 | 0 | 336 | 19 | 0 | 20 | 24 | 6 | 0 | Metrics only |
| 29 | `Results.genericTempered` | `L37775` | 59 | 41 | 0 | 327 | 18 | 0 | 23 | 28 | 7 | 2 | Metrics only |

> **Reproducibility:** Every column above is directly reproducible on `gln.duckdb` using [`queries/01_statement_cone.sql`](../queries/01_statement_cone.sql), [`queries/02_graph_only_axioms.sql`](../queries/02_graph_only_axioms.sql), and [`queries/03_mathlib_leaves.sql`](../queries/03_mathlib_leaves.sql).
