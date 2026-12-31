# Monolithic Stage 2 Metrics for All 29 `Results.*` Headlines (15 Verbatim-Audited + 14 Metrics-Only, v2)

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `99.74 GB` uncompressed, `2,375,809` exported declarations)  
**DuckDB / Clean-Room Snapshot (v2):** `246,247,412` Stage 2 kernel edges (including all `31,247` `inductive -> ctor` links and exact Mathlib disambiguation of `7,536` `AlgebraicGeometry.*` declarations). Reproducible in <1 second directly from clean-room release `gln-2e2c0bfdd88e-stmt-v2` (`13,749` declarations, `426,531` edges).

---

## Global Export Purity & Consistency Checks

- **Exported axioms (`kind = 'axiom'`):** strictly `["Classical.choice", "Quot.sound", "propext"]` (`0` custom axioms)
- **Non-safe declarations (`safety != 'safe'`):** **`0`** across all `2,375,809` Stage 2 declarations
- **Unfiltered `_simp_*` leaks (`queries/01_statement_cone.sql`, counted BEFORE compiler-generated filtering):** **`0`** across all 29 headlines
- **Structure-field reachability verified:** `Results.galois_to_automorphic` reaches `FontaineMazurTheory.IsDeRham` via `Model.Geometric` → `Model.Geometric.mk` (`depth = 4`).
- **Mathlib scope verified:** `AlgebraicGeometry.Scheme`, `IsProper`, and `IsAffine` are `100%` tagged `'mathlib'` (`0` tagged `'gln'`).

---

## Complete 29-Row Reference Table (Ordered by `Challenge.lean` Line)

*(Note: `Mathlib/Core Leaves` counts both Mathlib and Lean core leaves; subject columns are namespace-prefix heuristics from `queries/03_mathlib_leaves.sql`, with remaining leaves in `Logic/Core/Order`.)*

| # | Headline Theorem | `Challenge.lean` Lines | Raw Cone | Non-Comp Cone | Unfiltered `_simp_` | Mathlib/Core Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Coverage |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `Results.words` | `L37621–L37625` | 2,700 | 1,608 | 0 | 2,108 | 98 | 98 | 171 | 176 | 17 | 22 | Verbatim (`LLC` / `IsLocalLanglandsData`) |
| 2 | `Results.cusp_forms_are_covers` | `L37627–L37628` | 1,357 | 995 | 0 | 1,530 | 81 | 0 | 122 | 145 | 19 | 11 | Metrics only |
| 3 | `Results.ramanujan_selberg` | `L37630–L37632` | 755 | 612 | 0 | 1,195 | 71 | 0 *(+1 LSeries)* | 113 | 133 | 31 | 9 | Verbatim (`Model.Ramanujan` `‖z‖ = 1`) |
| 4 | `Results.riemann_hypothesis_standard_and_pairs` | `L37634–L37637` | 689 | 573 | 0 | 1,044 | 57 | 0 | 92 | 114 | 14 | 6 | Verbatim (`_root_.RiemannHypothesis`) |
| 5 | `Results.base_change_induction_strong_artin` | `L37639–L37641` | 1,596 | 1,024 | 0 | 1,704 | 86 | 1 | 144 | 149 | 14 | 20 | Verbatim (`Transfers` / `StrongArtin`) |
| 6 | `Results.purity_and_riemann_hypothesis` | `L37643–L37645` | 1,569 | 1,016 | 0 | 1,634 | 76 | 0 *(+2 LSeries)* | 141 | 150 | 17 | 22 | Metrics only |
| 7 | `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 889 | 725 | 0 | 1,281 | 78 | 0 *(+4 LSeries)* | 125 | 135 | 21 | 8 | Verbatim (`EigenvalueOneQuarterClassicalForms`) |
| 8 | `Results.cusp_forms_equiv_irreducible_representations` | `L37650–L37656` | 2,025 | 1,551 | 0 | 1,767 | 87 | 0 *(+1 LSeries)* | 146 | 171 | 24 | 13 | Metrics only |
| 9 | `Results.functoriality_all_representations` | `L37658–L37659` | 3,267 | 2,049 | 0 | 1,995 | 100 | 0 | 181 | 166 | 20 | 22 | Verbatim (`OtherForms` / `Forms.{transfer,trick,lift}`) |
| 10 | `Results.galois_to_automorphic` | `L37661–L37662` | 2,066 | 1,179 | 0 | 1,851 | 81 | 95 *(+2 LSeries)* | 152 | 147 | 14 | 20 | Verbatim (`Field.GeometricRepresentations` / `Model.Geometric`) |
| 11 | `Results.riemann_hypothesis_automorphic_and_sato_tate` | `L37664–L37670` | 1,375 | 1,049 | 0 | 1,559 | 83 | 96 | 136 | 138 | 16 | 11 | Verbatim (`LocalFactors` / `IsSerreFactors` / `LanglandsGroup`) |
| 12 | `Results.automorphic_to_galois` | `L37672–L37675` | 2,102 | 1,188 | 0 | 1,695 | 83 | 0 | 155 | 141 | 14 | 20 | Verbatim (`Model.AdicReciprocity` / `IsAut`) |
| 13 | `Results.arithmetic_representations_de_rham` | `L37677–L37679` | 1,322 | 803 | 0 | 1,542 | 74 | 0 | 130 | 144 | 17 | 21 | Metrics only |
| 14 | `Results.weight_monodromy_theorem` | `L37681–L37682` | 1,852 | 954 | 0 | 1,670 | 60 | 96 | 148 | 136 | 12 | 20 | Metrics only |
| 15 | `Results.artin_type_implies_artin` | `L37684` | 1,838 | 1,002 | 0 | 1,614 | 78 | 0 | 141 | 141 | 14 | 19 | Verbatim + Stage 2 metrics |
| 16 | `Results.weights_zero_one_iff_abelian_varieties` | `L37686–L37690` | 1,653 | 1,052 | 0 | 1,897 | 80 | 119 *(+2 LSeries)* | 149 | 168 | 14 | 21 | Metrics only |
| 17 | `Results.hasse_weil_smooth_proper` | `L37692–L37697` | 2,267 | 1,443 | 0 | 2,180 | 83 | 204 *(+2 LSeries)* | 162 | 168 | 15 | 26 | Metrics only |
| 18 | `Results.section_conjecture_theorem` | `L37699–L37723` | 1,804 | 1,043 | 0 | 1,834 | 65 | 96 | 137 | 146 | 13 | 24 | Metrics only |
| 19 | `Results.p_curvature_theorem` | `L37725–L37728` | 52 | 52 | 0 | 392 | 9 | 48 | 37 | 0 | 0 | 6 | Metrics only |
| 20 | `Results.ramanujan` | `L37730` | 755 | 612 | 0 | 1,195 | 71 | 0 *(+1 LSeries)* | 113 | 133 | 31 | 9 | Verbatim (`type_of% @ramanujan_selberg`) |
| 21 | `Results.riemannForMotives` | `L37732` | 3,147 | 1,923 | 0 | 2,352 | 89 | 204 *(+2 LSeries)* | 179 | 176 | 17 | 28 | Metrics only |
| 22 | `Results.automorphyOfMotives` | `L37734` | 2,967 | 1,771 | 0 | 2,293 | 89 | 204 *(+2 LSeries)* | 175 | 171 | 15 | 26 | Metrics only |
| 23 | `Results.grandRiemann` | `L37736` | 1,430 | 1,099 | 0 | 1,568 | 83 | 96 | 136 | 138 | 16 | 11 | Verbatim (`Model.GrandRiemann`) |
| 24 | `Results.eigenvalueOneQuarter` | `L37738` | 2,181 | 1,293 | 0 | 1,881 | 97 | 0 *(+4 LSeries)* | 165 | 166 | 21 | 20 | Verbatim + Stage 2 metrics |
| 25 | `Results.points_are_zeros_definition` | `L37753` | 521 | 401 | 0 | 699 | 0 | 0 | 37 | 86 | 21 | 9 | Verbatim (`faithful_to_stated_abstraction`) |
| 26 | `Results.shtukas_definition` | `L37755` | 1,722 | 1,260 | 0 | 1,217 | 14 | 0 | 81 | 123 | 37 | 26 | Verbatim + Stage 2 metrics |
| 27 | `Results.periodRings` | `L37757` | 800 | 364 | 0 | 688 | 18 | 0 | 84 | 22 | 0 | 3 | Metrics only |
| 28 | `Results.arthurForm` | `L37770–L37773` | 78 | 52 | 0 | 354 | 19 | 0 | 27 | 24 | 6 | 0 | Metrics only |
| 29 | `Results.genericTempered` | `L37775` | 65 | 47 | 0 | 352 | 18 | 0 | 30 | 28 | 7 | 2 | Metrics only |
