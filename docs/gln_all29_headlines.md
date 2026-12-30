# Complete `29 / 29` Headline `Results.*` Monolithic Stage 2 Reference Table (`constantterm/gln@2e2c0bfdd88e`)

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `99.74 GB` uncompressed, `2,375,809` exported declarations, `246,216,165` kernel edges)  
**Extraction Tool:** [`lean4export-dag`](https://github.com/LostInIntrospection/lean4export-dag)

---

## Global Export Purity Guarantee (All `2,375,809` Stage 2 Declarations)

- **Global exported axioms:** strictly **`["Classical.choice", "Quot.sound", "propext"]`** (`0` custom axioms anywhere in the export)
- **Global `unsafe` / `partial` declarations:** **`0`**
- **`_simp_*` leaks across all measured statement cones:** **`0`**

---

## Complete `29 / 29` `Results.*` Headline Table (Ordered by `Challenge.lean` Line)

| # | Headline Theorem | `Challenge.lean` Lines | Stmt Cone | `_simp_*` | Total Mathlib Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Audit Coverage |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `Results.words` | `L37621–L37625` | 1,372 | 0 | 3,275 | 75 | 195 | 169 | 37 | 14 | 106 | Verbatim (`LLC` / `IsLocalLanglandsData`) |
| 2 | `Results.cusp_forms_are_covers` | `L37627–L37628` | 448 | 0 | 1,366 | 55 | 0 | 91 | 40 | 13 | 4 | Stage 2 metrics |
| 3 | `Results.ramanujan_selberg` | `L37630–L37632` | 112 | 0 | 583 | 39 | 0 | 31 | 27 | 10 | 2 | Verbatim (`Model.Ramanujan` `‖z‖ = 1`) |
| 4 | `Results.riemann_hypothesis_standard_and_pairs` | `L37634–L37637` | — | 0 | Mathlib `RiemannHypothesis` | — | — | — | — | — | — | Verbatim (`_root_.RiemannHypothesis`) |
| 5 | `Results.base_change_induction_strong_artin` | `L37639–L37641` | 500 | 0 | 1,209 | 68 | 0 | 74 | 36 | 13 | 2 | Verbatim (`Transfers` / `StrongArtin`) |
| 6 | `Results.purity_and_riemann_hypothesis` | `L37643–L37645` | 571 | 0 | 2,103 | 56 | 0 | 117 | 36 | 14 | 90 | Stage 2 metrics |
| 7 | `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 132 | 0 | 652 | 38 | 0 *(+1 LSeries)* | 48 | 28 | 8 | 2 | Verbatim (`EigenvalueOneQuarterClassicalForms`) |
| 8 | `Results.cusp_forms_equiv_irreducible_representations` | `L37650–L37656` | 464 | 0 | 1,192 | 50 | 0 | 71 | 31 | 15 | 2 | Stage 2 metrics |
| 9 | `Results.functoriality_all_representations` | `L37658–L37659` | 1,311 | 0 | 2,620 | 79 | 0 | 154 | 39 | 13 | 95 | Verbatim (`OtherForms` / `Forms.{transfer,trick,lift}`) |
| 10 | `Results.galois_to_automorphic` | `L37661–L37662` | 357 | 0 | 1,352 | 40 | 191 | 57 | 27 | 6 | 6 | Verbatim (`Field.GeometricRepresentations` / `Model.Geometric`) |
| 11 | `Results.riemann_hypothesis_automorphic_and_sato_tate` | `L37664–L37670` | — | 0 | — | — | — | — | — | — | — | Verbatim (`LocalFactors` / `IsSerreFactors` / `LanglandsGroup`) |
| 12 | `Results.automorphic_to_galois` | `L37672–L37675` | 679 | 0 | 2,411 | 63 | 0 | 125 | 35 | 13 | 97 | Verbatim (`Model.AdicReciprocity` / `IsAut`) |
| 13 | `Results.arithmetic_representations_de_rham` | `L37677–L37679` | 576 | 0 | 2,126 | 61 | 0 | 106 | 32 | 15 | 90 | Stage 2 metrics (`IsDeRham` verified) |
| 14 | `Results.weight_monodromy_theorem` | `L37681–L37682` | 645 | 0 | 2,488 | 22 | 191 | 108 | 7 | 0 | 99 | Stage 2 metrics (`IsSmoothProper` verified) |
| 15 | `Results.artin_type_implies_artin` | `L37684` | 516 | 0 | 1,632 | 45 | 0 | 74 | 35 | 12 | 26 | Verbatim + Stage 2 metrics |
| 16 | `Results.weights_zero_one_iff_abelian_varieties` | `L37686–L37690` | 798 | 0 | 2,707 | 60 | 205 | 122 | 35 | 13 | 96 | Stage 2 metrics |
| 17 | `Results.hasse_weil_smooth_proper` | `L37692–L37697` | 910 | 0 | 2,198 | 52 | 318 | 78 | 32 | 12 | 10 | Stage 2 metrics (`IsVariety` + `IsSmoothProper`) |
| 18 | `Results.section_conjecture_theorem` | `L37699–L37723` | 534 | 0 | 1,528 | 19 | 149 | 63 | 10 | 0 | 18 | Stage 2 metrics |
| 19 | `Results.p_curvature_theorem` | `L37725–L37728` | 147 | 0 | 691 | 4 | 98 | 39 | 0 | 0 | 4 | Stage 2 metrics |
| 20 | `Results.ramanujan` | `L37730` | 112 | 0 | 580 | 39 | 0 | 31 | 27 | 10 | 2 | Verbatim (`type_of% @ramanujan_selberg`) |
| 21 | `Results.riemannForMotives` | `L37732` | 1,322 | 0 | 3,285 | 69 | 317 | 141 | 37 | 15 | 97 | Stage 2 metrics (`IsVariety` verified) |
| 22 | `Results.automorphyOfMotives` | `L37734` | 987 | 0 | 2,307 | 65 | 317 | 88 | 32 | 13 | 10 | Stage 2 metrics (`IsVariety` verified) |
| 23 | `Results.grandRiemann` | `L37736` | 968 | 0 | 2,039 | — | — | — | — | — | — | Verbatim (`Model.GrandRiemann`) |
| 24 | `Results.eigenvalueOneQuarter` | `L37738` | 568 | 0 | 1,732 | 52 | 0 *(+1 LSeries)* | 98 | 37 | 12 | 26 | Verbatim + Stage 2 metrics |
| 25 | `Results.points_are_zeros_definition` | `L37753` | 123 | 0 | 423 | 0 | — | — | — | — | — | Verbatim (`faithful_to_stated_abstraction`) |
| 26 | `Results.shtukas_definition` | `L37755` | 468 | 0 | 1,371 | — | — | — | — | — | — | Verbatim + Stage 2 metrics |
| 27 | `Results.periodRings` | `L37757` | 321 | 0 | 1,136 | 0 | 0 | 53 | 0 | 0 | 23 | Stage 2 metrics (`DeRhamPeriods` verified) |
| 28 | `Results.arthurForm` | `L37770–L37773` | 48 | 0 | 424 | 21 | 0 | 32 | 12 | 6 | 2 | Stage 2 metrics |
| 29 | `Results.genericTempered` | `L37775` | 41 | 0 | 406 | 19 | 0 | 24 | 14 | 7 | 2 | Stage 2 metrics |

> **Reproducibility:** Any row above can be reproduced directly on `gln.duckdb` using the SQL scripts in [`queries/`](../queries/README.md).
