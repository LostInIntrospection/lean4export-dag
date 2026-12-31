# Monolithic Stage 2 Metrics for All 29 `Results.*` Headlines (15 Verbatim-Audited + 14 Metrics-Only, v4)

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `99.74 GB` uncompressed, `2,375,809` exported declarations)  
**DuckDB / Clean-Room Snapshot (v4):** `246,247,412` Stage 2 kernel edges with **single canonical `target_scope` per `decl_id`** (protected Lean core & Mathlib root namespaces `Nat`, `Int`, `Rat`, `Real`, `Complex`, `Classical`, `Quot`, `Max`, `IsField`, `multiplicity`, `AlgebraicGeometry.Scheme`/`IsProper`/`IsAffine`, etc. locked to `'lean_core'`/`'mathlib'`; project roots grounded strictly in `comparator.json` (`3,858`) + `Challenge.lean` (`70` verified top-level project namespaces, including all 9 previously-unlabelled repo definitions); `0` contradictory labels, `100%` `inductive -> ctor` links (`738/738`), and fail-closed verification in `scripts/verify_cleanroom.py`). Reproducible in <1 second from clean-room release `gln-2e2c0bfdd88e-stmt-v4` (`13,932` declarations, `435,434` edges).

---

## Global Export Purity & Consistency Checks

- **Exported axioms (`kind = 'axiom'`):** strictly `["Classical.choice", "Quot.sound", "propext"]` (`0` custom axioms)
- **Non-safe declarations (`safety != 'safe'`):** **`0`** across all `2,375,809` Stage 2 declarations
- **Unfiltered `_simp_*` leaks (`queries/01_statement_cone.sql`, counted BEFORE compiler-generated filtering):** **`0`** across all 29 headlines
- **Contradictory `target_scope` labels:** **`0`** across all `246,247,412` Stage 2 edges and all `435,434` clean-room edges
- **Protected library roots (`Nat`, `Int`, `Rat`, `Real`, `Complex`, `Classical.choice`, `Quot.sound`, `propext`, `Max`, `IsField`, `multiplicity`, `AlgebraicGeometry.Scheme`/`IsProper`/`IsAffine`):** **`0`** misclassified as `'challenge'`/`'gln'` (enforced fail-closed by `scripts/verify_cleanroom.py`)
- **Structure-field reachability:** `100%` of project inductives linked to constructors (`738/738`; `Results.galois_to_automorphic` reaches `FontaineMazurTheory.IsDeRham` at depth 4).

---

## Complete 29-Row Reference Table (Ordered by `Challenge.lean` Line)

*(Note: `Mathlib/Core Leaves` counts both Mathlib and Lean core leaves; subject columns are namespace-prefix heuristics from `queries/03_mathlib_leaves.sql`, with remaining leaves in `Logic/Core/Order`.)*

| # | Headline Theorem | `Challenge.lean` Lines | Raw Cone | Non-Comp Cone | Unfiltered `_simp_` | Mathlib/Core Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Coverage |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `Results.words` | `L37621–L37625` | 2,916 | 1,671 | 0 | 1,958 | 134 | 126 | 219 | 156 | 17 | 40 | Verbatim (`LLC` / `IsLocalLanglandsData`) |
| 2 | `Results.cusp_forms_are_covers` | `L37627–L37628` | 1,514 | 1,049 | 0 | 1,393 | 97 | 0 | 146 | 137 | 19 | 8 | Metrics only |
| 3 | `Results.ramanujan_selberg` | `L37630–L37632` | 818 | 636 | 0 | 1,130 | 81 | 0 | 125 | 121 | 31 | 7 | Verbatim (`Model.Ramanujan` `‖z‖ = 1`) |
| 4 | `Results.riemann_hypothesis_standard_and_pairs` | `L37634–L37637` | 772 | 598 | 0 | 975 | 71 | 0 | 103 | 104 | 14 | 3 | Verbatim (`_root_.RiemannHypothesis`) |
| 5 | `Results.base_change_induction_strong_artin` | `L37639–L37641` | 1,711 | 1,062 | 0 | 1,610 | 122 | 1 | 179 | 133 | 14 | 40 | Verbatim (`Transfers` / `StrongArtin`) |
| 6 | `Results.purity_and_riemann_hypothesis` | `L37643–L37645` | 1,652 | 1,044 | 0 | 1,561 | 107 | 0 *(+2 LSeries)* | 175 | 138 | 17 | 37 | Metrics only |
| 7 | `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 959 | 747 | 0 | 1,210 | 94 | 0 *(+2 LSeries)* | 138 | 124 | 20 | 3 | Verbatim (`EigenvalueOneQuarterClassicalForms`) |
| 8 | `Results.cusp_forms_equiv_irreducible_representations` | `L37650–L37656` | 2,255 | 1,660 | 0 | 1,601 | 107 | 0 | 168 | 157 | 24 | 9 | Metrics only |
| 9 | `Results.functoriality_all_representations` | `L37658–L37659` | 3,411 | 2,092 | 0 | 1,859 | 137 | 0 | 231 | 147 | 20 | 41 | Verbatim (`OtherForms` / `Forms.{transfer,trick,lift}`) |
| 10 | `Results.galois_to_automorphic` | `L37661–L37662` | 2,213 | 1,225 | 0 | 1,761 | 114 | 124 *(+2 LSeries)* | 196 | 130 | 14 | 38 | Verbatim (`Field.GeometricRepresentations` / `Model.Geometric`) |
| 11 | `Results.riemann_hypothesis_automorphic_and_sato_tate` | `L37664–L37670` | 1,549 | 1,100 | 0 | 1,447 | 107 | 124 | 158 | 126 | 16 | 7 | Verbatim (`LocalFactors` / `IsSerreFactors` / `LanglandsGroup`) |
| 12 | `Results.automorphic_to_galois` | `L37672–L37675` | 2,187 | 1,211 | 0 | 1,620 | 115 | 0 | 198 | 122 | 14 | 39 | Verbatim (`Model.AdicReciprocity` / `IsAut`) |
| 13 | `Results.arithmetic_representations_de_rham` | `L37677–L37679` | 1,398 | 827 | 0 | 1,476 | 106 | 0 | 164 | 127 | 17 | 37 | Metrics only |
| 14 | `Results.weight_monodromy_theorem` | `L37681–L37682` | 1,939 | 987 | 0 | 1,626 | 94 | 125 | 191 | 120 | 12 | 38 | Metrics only |
| 15 | `Results.artin_type_implies_artin` | `L37684` | 1,901 | 1,022 | 0 | 1,550 | 110 | 0 | 183 | 124 | 14 | 39 | Verbatim + Stage 2 metrics |
| 16 | `Results.weights_zero_one_iff_abelian_varieties` | `L37686–L37690` | 1,812 | 1,102 | 0 | 1,801 | 112 | 147 *(+2 LSeries)* | 186 | 149 | 14 | 37 | Metrics only |
| 17 | `Results.hasse_weil_smooth_proper` | `L37692–L37697` | 2,655 | 1,577 | 0 | 2,047 | 115 | 238 *(+2 LSeries)* | 218 | 146 | 15 | 45 | Metrics only |
| 18 | `Results.section_conjecture_theorem` | `L37699–L37723` | 1,827 | 1,046 | 0 | 1,814 | 99 | 96 | 173 | 115 | 13 | 46 | Metrics only |
| 19 | `Results.p_curvature_theorem` | `L37725–L37728` | 92 | 66 | 0 | 424 | 10 | 60 | 61 | 2 | 0 | 4 | Metrics only |
| 20 | `Results.ramanujan` | `L37730` | 818 | 636 | 0 | 1,130 | 81 | 0 | 125 | 121 | 31 | 7 | Verbatim (`type_of% @ramanujan_selberg`) |
| 21 | `Results.riemannForMotives` | `L37732` | 3,544 | 2,058 | 0 | 2,205 | 122 | 238 *(+2 LSeries)* | 242 | 155 | 17 | 46 | Metrics only |
| 22 | `Results.automorphyOfMotives` | `L37734` | 3,360 | 1,905 | 0 | 2,153 | 122 | 238 *(+2 LSeries)* | 239 | 148 | 15 | 46 | Metrics only |
| 23 | `Results.grandRiemann` | `L37736` | 1,604 | 1,150 | 0 | 1,456 | 107 | 124 | 158 | 126 | 16 | 7 | Verbatim (`Model.GrandRiemann`) |
| 24 | `Results.eigenvalueOneQuarter` | `L37738` | 2,266 | 1,321 | 0 | 1,794 | 136 | 0 *(+2 LSeries)* | 208 | 147 | 20 | 39 | Verbatim + Stage 2 metrics |
| 25 | `Results.points_are_zeros_definition` | `L37753` | 519 | 399 | 0 | 696 | 0 | 0 | 43 | 88 | 21 | 4 | Verbatim (`faithful_to_stated_abstraction`) |
| 26 | `Results.shtukas_definition` | `L37755` | 1,783 | 1,284 | 0 | 1,198 | 33 | 0 | 106 | 123 | 37 | 13 | Verbatim + Stage 2 metrics |
| 27 | `Results.periodRings` | `L37757` | 800 | 364 | 0 | 688 | 32 | 0 | 110 | 18 | 0 | 14 | Metrics only |
| 28 | `Results.arthurForm` | `L37770–L37773` | 78 | 52 | 0 | 354 | 19 | 0 | 29 | 21 | 6 | 1 | Metrics only |
| 29 | `Results.genericTempered` | `L37775` | 63 | 45 | 0 | 349 | 18 | 0 | 31 | 24 | 7 | 4 | Metrics only |
