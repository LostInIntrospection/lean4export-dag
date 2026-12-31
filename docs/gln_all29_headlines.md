# Monolithic Stage 2 Metrics for All 29 `Results.*` Headlines (15 Verbatim-Audited + 14 Metrics-Only, v3)

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `99.74 GB` uncompressed, `2,375,809` exported declarations)  
**DuckDB / Clean-Room Snapshot (v3):** `246,247,412` Stage 2 kernel edges with **single canonical `target_scope` per `decl_id`** (grounded in `Challenge.lean`, `comparator.json`, `names-Results.txt`, and repository source files + parent-to-child propagation; `0` contradictory labels, `0` misclassified `Challenge.lean`/`comparator.json` targets, `100%` `inductive -> ctor` links, and Mathlib `AlgebraicGeometry.Scheme`/`IsProper`/`IsAffine` tagged `'mathlib'`). Reproducible in <1 second from clean-room release `gln-2e2c0bfdd88e-stmt-v3` (`14,890` declarations, `444,384` edges).

---

## Global Export Purity & Consistency Checks

- **Exported axioms (`kind = 'axiom'`):** strictly `["Classical.choice", "Quot.sound", "propext"]` (`0` custom axioms)
- **Non-safe declarations (`safety != 'safe'`):** **`0`** across all `2,375,809` Stage 2 declarations
- **Unfiltered `_simp_*` leaks (`queries/01_statement_cone.sql`, counted BEFORE compiler-generated filtering):** **`0`** across all 29 headlines
- **Contradictory `target_scope` labels:** **`0`** across all `246,247,412` Stage 2 edges and all `444,384` clean-room edges
- **Structure-field reachability:** `100%` of project inductives linked to constructors (`Results.galois_to_automorphic` reaches `FontaineMazurTheory.IsDeRham` at depth 4).

---

## Complete 29-Row Reference Table (Ordered by `Challenge.lean` Line)

*(Note: `Mathlib/Core Leaves` counts both Mathlib and Lean core leaves; subject columns are namespace-prefix heuristics from `queries/03_mathlib_leaves.sql`, with remaining leaves in `Logic/Core/Order`.)*

| # | Headline Theorem | `Challenge.lean` Lines | Raw Cone | Non-Comp Cone | Unfiltered `_simp_` | Mathlib/Core Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Coverage |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `Results.words` | `L37621–L37625` | 3,692 | 2,139 | 0 | 2,117 | 98 | 126 | 175 | 139 | 18 | 24 | Verbatim (`LLC` / `IsLocalLanglandsData`) |
| 2 | `Results.cusp_forms_are_covers` | `L37627–L37628` | 2,234 | 1,488 | 0 | 1,541 | 81 | 0 | 123 | 115 | 20 | 15 | Metrics only |
| 3 | `Results.ramanujan_selberg` | `L37630–L37632` | 1,514 | 1,061 | 0 | 1,337 | 71 | 0 *(+1 LSeries)* | 114 | 104 | 32 | 14 | Verbatim (`Model.Ramanujan` `‖z‖ = 1`) |
| 4 | `Results.riemann_hypothesis_standard_and_pairs` | `L37634–L37637` | 1,473 | 1,008 | 0 | 1,253 | 57 | 0 | 94 | 94 | 15 | 11 | Verbatim (`_root_.RiemannHypothesis`) |
| 5 | `Results.base_change_induction_strong_artin` | `L37639–L37641` | 2,448 | 1,500 | 0 | 1,772 | 86 | 1 | 147 | 119 | 15 | 22 | Verbatim (`Transfers` / `StrongArtin`) |
| 6 | `Results.purity_and_riemann_hypothesis` | `L37643–L37645` | 2,397 | 1,487 | 0 | 1,728 | 76 | 0 *(+2 LSeries)* | 145 | 119 | 18 | 24 | Metrics only |
| 7 | `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 1,754 | 1,233 | 0 | 1,463 | 78 | 0 *(+4 LSeries)* | 127 | 108 | 22 | 13 | Verbatim (`EigenvalueOneQuarterClassicalForms`) |
| 8 | `Results.cusp_forms_equiv_irreducible_representations` | `L37650–L37656` | 2,975 | 2,087 | 0 | 1,776 | 87 | 0 *(+1 LSeries)* | 149 | 138 | 25 | 16 | Metrics only |
| 9 | `Results.functoriality_all_representations` | `L37658–L37659` | 4,197 | 2,562 | 0 | 2,029 | 100 | 0 | 183 | 135 | 21 | 24 | Verbatim (`OtherForms` / `Forms.{transfer,trick,lift}`) |
| 10 | `Results.galois_to_automorphic` | `L37661–L37662` | 2,942 | 1,658 | 0 | 1,929 | 81 | 124 *(+2 LSeries)* | 155 | 116 | 15 | 22 | Verbatim (`Field.GeometricRepresentations` / `Model.Geometric`) |
| 11 | `Results.riemann_hypothesis_automorphic_and_sato_tate` | `L37664–L37670` | 2,281 | 1,532 | 0 | 1,710 | 83 | 124 | 138 | 112 | 17 | 16 | Verbatim (`LocalFactors` / `IsSerreFactors` / `LanglandsGroup`) |
| 12 | `Results.automorphic_to_galois` | `L37672–L37675` | 2,935 | 1,650 | 0 | 1,795 | 83 | 0 | 159 | 112 | 15 | 22 | Verbatim (`Model.AdicReciprocity` / `IsAut`) |
| 13 | `Results.arithmetic_representations_de_rham` | `L37677–L37679` | 2,145 | 1,262 | 0 | 1,666 | 74 | 0 | 134 | 114 | 18 | 23 | Metrics only |
| 14 | `Results.weight_monodromy_theorem` | `L37681–L37682` | 2,614 | 1,401 | 0 | 1,787 | 60 | 125 | 151 | 109 | 13 | 22 | Metrics only |
| 15 | `Results.artin_type_implies_artin` | `L37684` | 2,631 | 1,457 | 0 | 1,728 | 78 | 0 | 144 | 113 | 15 | 21 | Verbatim + Stage 2 metrics |
| 16 | `Results.weights_zero_one_iff_abelian_varieties` | `L37686–L37690` | 2,550 | 1,542 | 0 | 1,959 | 80 | 147 *(+2 LSeries)* | 153 | 136 | 15 | 23 | Metrics only |
| 17 | `Results.hasse_weil_smooth_proper` | `L37692–L37697` | 3,410 | 2,028 | 0 | 2,183 | 84 | 238 *(+2 LSeries)* | 169 | 134 | 16 | 28 | Metrics only |
| 18 | `Results.section_conjecture_theorem` | `L37699–L37723` | 2,554 | 1,486 | 0 | 1,942 | 65 | 96 | 140 | 134 | 13 | 25 | Metrics only |
| 19 | `Results.p_curvature_theorem` | `L37725–L37728` | 292 | 210 | 0 | 504 | 10 | 60 | 49 | 0 | 0 | 7 | Metrics only |
| 20 | `Results.ramanujan` | `L37730` | 1,514 | 1,061 | 0 | 1,337 | 71 | 0 *(+1 LSeries)* | 114 | 104 | 32 | 14 | Verbatim (`type_of% @ramanujan_selberg`) |
| 21 | `Results.riemannForMotives` | `L37732` | 4,321 | 2,525 | 0 | 2,341 | 90 | 238 *(+2 LSeries)* | 186 | 140 | 18 | 30 | Metrics only |
| 22 | `Results.automorphyOfMotives` | `L37734` | 4,120 | 2,359 | 0 | 2,291 | 90 | 238 *(+2 LSeries)* | 182 | 136 | 16 | 28 | Metrics only |
| 23 | `Results.grandRiemann` | `L37736` | 2,336 | 1,582 | 0 | 1,719 | 83 | 124 | 138 | 112 | 17 | 16 | Verbatim (`Model.GrandRiemann`) |
| 24 | `Results.eigenvalueOneQuarter` | `L37738` | 3,098 | 1,827 | 0 | 1,972 | 97 | 0 *(+4 LSeries)* | 169 | 131 | 22 | 22 | Verbatim + Stage 2 metrics |
| 25 | `Results.points_are_zeros_definition` | `L37753` | 1,099 | 765 | 0 | 890 | 0 | 0 | 37 | 65 | 21 | 13 | Verbatim (`faithful_to_stated_abstraction`) |
| 26 | `Results.shtukas_definition` | `L37755` | 2,448 | 1,703 | 0 | 1,302 | 14 | 0 | 83 | 82 | 37 | 27 | Verbatim + Stage 2 metrics |
| 27 | `Results.periodRings` | `L37757` | 1,205 | 629 | 0 | 797 | 18 | 0 | 85 | 16 | 0 | 4 | Metrics only |
| 28 | `Results.arthurForm` | `L37770–L37773` | 548 | 358 | 0 | 535 | 19 | 0 | 28 | 19 | 6 | 3 | Metrics only |
| 29 | `Results.genericTempered` | `L37775` | 587 | 359 | 0 | 609 | 18 | 0 | 31 | 40 | 7 | 7 | Metrics only |
