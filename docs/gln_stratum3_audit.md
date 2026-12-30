# Complementary Stratum III Statement-Fidelity & Monolithic Kernel-Graph Audit of `constantterm/gln@2e2c0bfdd88e`

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Verification Export:** MIT `Results-solution.ndjson.zst` (`lean4export 3.1.0`, `12,186,304,173 B` compressed / `99,741,333,546 B` uncompressed, `1,714,615,667` lines)  
**Extraction Tool:** [`lean4export-dag`](https://github.com/LostInIntrospection/lean4export-dag) (lossless 9-byte/node streaming NDJSON → Parquet/DuckDB)

> **Scope & Attribution:** All mathematical theorems and Lean 4 proofs belong solely to their respective authors. This document provides an independent, verbatim statement-fidelity check of core **Stratum III** custom interface stacks in `Challenge.lean` (`37,779` lines, LF SHA-256 `7192667d9446d5714487fb3907e57df3184e74b949f0810ab0477fc7f0b54e1d`) and graph-only dependency metrics over the full monolithic `246,216,165`-edge Stage 2 export. It complements multi-checker kernel certification work (e.g., [math.mit.edu/~drew/gln/](https://math.mit.edu/~drew/gln/) and [`mathadoor-labs/gln-independent-audit`](https://github.com/mathadoor-labs/gln-independent-audit)).

---

## 1. Monolithic Stage 2 Export Summary (`246.2M` Edges)

Streaming the entire `99.74 GB` uncompressed `Results-solution.ndjson.zst` (verifying both compressed SHA-256 `257599ce1ff67123...` and uncompressed SHA-256 `c3072ccce91fe4e6...` on the fly) yields:
- **`1,691,763,039`** expression (`ie`) nodes (`0` lookup misses, `0` non-monotonic IEs)
- **`2,375,809`** exported declarations (`0` `unsafe`, `0` `partial`)
- **`246,216,165`** kernel dependency edges (`type`: `71,493,232`, `value`: `170,750,577`, `rec_rule`: `1,774,039`, `ctor`: `1,765,004`, `inductive_type`: `433,308`, `quot`: `5`)
- **`100.0%`** manifest presence: `3,858 / 3,858` `comparator.json` targets and `3,891 / 3,891` `names-Results.txt` entries present in DuckDB.

### Audited `Results.*` Statement-Cone & Mathlib-Leaf Table

Every theorem below was checked via **graph-only transitive axiom traversal** over `edge_source = 'stage2_kernel_ndjson'`. All depend **strictly** on `["Classical.choice", "Quot.sound", "propext"]` with `unsafe_or_partial = []` and `0` `_simp_*` leaks in their statement cones:

| Headline Theorem | `Challenge.lean` Lines | Stmt Cone | Total Mathlib Leaves | `NumberField` | `AlgGeom/Cat` | `Alg/LinAlg` | `Cpx/Analysis` | `Measure` | `Topology` | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `Results.grandRiemann` | `L37736`, `L23636–L23639` | 968 | 2,039 | — | — | — | — | — | — | `faithful_to_classical` |
| `Results.shtukas_definition` | `L37755` | 468 | 1,371 | — | — | — | — | — | — | `faithful_to_classical` |
| `Results.points_are_zeros_definition` | `L37753` | 123 | 423 | 0 *(abstract `[Field k] [Ground k]`)* | — | — | — | — | — | `faithful_to_stated_abstraction` |
| `Results.automorphic_to_galois` | `L37672–L37675` | 679 | 2,411 | 63 | 0 | 125 | 35 | 13 | 97 | `faithful_to_classical` |
| `Results.galois_to_automorphic` | `L37661–L37662` | 357 | 1,352 | 40 | 191 | 57 | 27 | 6 | 6 | `faithful_to_classical` |
| `Results.words` (`LLC` + `CompletedLDataExist`) | `L37621–L37625` | 1,372 | 3,275 | 75 | 195 | 169 | 37 | 14 | 106 | `faithful_to_classical` |
| `Results.functoriality_all_representations` | `L37658–L37659` | 1,311 | 2,620 | 79 | 0 | 154 | 39 | 13 | 95 | `faithful_to_classical` |
| `Results.ramanujan` | `L37730` | 112 | 580 | 39 | 0 | 31 | 27 | 10 | 2 | `faithful_to_classical` |
| `Results.ramanujan_selberg` | `L37630–L37632` | 112 | 583 | 39 | 0 | 31 | 27 | 10 | 2 | `faithful_to_classical` |
| `Results.eigenvalueOneQuarter` | `L37738` | 568 | 1,732 | 52 | 0 *(+1 LSeries)* | 98 | 37 | 12 | 26 | `faithful_to_classical` |
| `Results.base_change_induction_strong_artin` | `L37639–L37641` | 500 | 1,209 | 68 | 0 | 74 | 36 | 13 | 2 | `faithful_to_classical` |
| `Results.artin_type_implies_artin` | `L37684` | 516 | 1,632 | 45 | 0 | 74 | 35 | 12 | 26 | `faithful_to_classical` |
| `Results.eigenvalue_one_quarter_implies_artin` | `L37647–L37648` | 132 | 652 | 38 | 0 *(+1 LSeries)* | 48 | 28 | 8 | 2 | `faithful_to_classical` |

*(Additional audited headlines: `Results.riemann_hypothesis_standard_and_pairs` links directly to Mathlib `_root_.RiemannHypothesis` (`riemannZeta`, `Complex.re`), not the local `def RiemannHypothesis` at `L23778`; `Results.riemann_hypothesis_automorphic_and_sato_tate` verified verbatim through `LocalFactors` / `IsSerreFactors`.)*

---

## 2. Verbatim Stratum III Interface Checks

### 2.1 Non-Circular Borel–Jacquet Automorphy (`Challenge.lean:L8611–L8648`)
`AutomorphicRepresentation.Rep` defines automorphic and cuspidal representations independently on $\mathrm{GL}_n(\mathbb{A}_F)$ (not circularly via Galois representations):
- `SmFin` (`L8611–L8615`): open compact finite stabilizer (`level`), archimedean $C^\infty$ (`ContDiffOn ℝ ∞`), and $K_\infty$-finiteness (`compactFinite` via `UnitaryMatrices`).
- `IsAut` (`L8621–L8624`): $\mathrm{GL}_n(F)$-left invariance (`inv`), $\mathfrak{Z}(\mathfrak{g})$-finiteness via archimedean Capelli operators (`centreFinite`), and moderate polynomial growth (`growth`).
- `HasVanishingConstantTerms` (`L8626–L8629`) & `Cuspidal` (`L8648`): vanishing Haar integrals over fundamental domains of every proper standard parabolic unipotent radical (`0 < i < n`), plus $(\mathfrak{g}, K_\infty) \times \mathrm{GL}_n(\mathbb{A}_F^\infty)$ irreducibility (`IrrSub`, `L8634–L8635`).

### 2.2 Classical Fontaine–Mazur Conditions (`Challenge.lean:L23677–L23681`, `L2775–L2781`)
`MainClauses.ArithmeticGeometry.Model.Geometric` (`L23677–L23681`) enforces **strictly three conditions** with zero hidden self-duality, oddness, regular Hodge–Tate weight, or potential automorphy constraints:
1. `continuous : Continuous ρ`
2. `ramified : {𝔭 : Ideal (𝓞 F) | ... ∃ g ∈ 𝔓.inertia Gal(AlgebraicClosure F/F), ρ g ≠ 1}.Finite`
3. `deRham : FontaineMazurTheory.IsDeRham ρ` (Fontaine $B_{\mathrm{dR}}$-admissibility at `L2775–L2781`: `Submodule.span (DeRhamPeriods ℓ) {d | ...} = ⊤`, equivalent to `Module.finrank E (FontaineDdR K ρ) = n * Module.finrank ℚ_[p] K` at `L27053`).

### 2.3 Arbitrary `[NumberField F]` & Rank `r : ℕ` Reciprocity (`L23711–L23730`, `L22460–L22477`, `L24287–L24288`)
- `Model.AdicReciprocity` (`L23721–L23730`), `IsobaricReciprocityFor` (`L22460–L22474`), and `Field.GeometricRepresentations` (`L24287–L24288`) quantify over arbitrary `[NumberField F]` and arbitrary rank `r : ℕ` with genuine `Gal(AlgebraicClosure F/F) →* GL (Fin r) (PadicAlgCl ℓ)`.
- Frobenius characteristic polynomial compatibility is enforced at cofinally many finite places via `Eigenvalues` (`L23683–L23685`) / `Matches` (`L19499–L19502`), and `LocalFactors` / `IsSerreFactors` (`L19544–L19572`) drill down to classical `Fld` (`L1008`), monic `HasCharpolyOn` (`L7685`, guaranteeing `Q ≠ 0`), `IsWeilDeligne` (`L9545`), and `InverseLFactor₂` (`L1241`).

### 2.4 Non-Degenerate Local Langlands Correspondence (`Challenge.lean:L8232–L8292`)
- `LocalCorrespondence.IsLocalLanglandsData a ε r := IsArt a ∧ IsEps a ε ∧ IsLocalLanglandsCorrespondence a ε r` (`L8273`).
- `IsEps` (`L8232–L8240`): Deligne non-vanishing (`ne`), additivity (`add`), inductivity in degree 0 (`ind`), and GL(1) Tate–Rankin–Selberg compatibility (`one`).
- `IsLocalLanglandsCorrespondence` (`L8244–L8257`): all 9 Harris–Taylor / Henniart axioms — bijection (`inj`, `surj`), central character (`cc`), determinant twist (`tw`), duality (`dual`), Rankin–Selberg pair $L$- and $\varepsilon$-factors (`pair`, `L8212–L8230`), supercuspidal ↔ irreducible (`sc`), Zelevinsky segments (`seg`), and Langlands classification (`lang`).
- `LLC` (`L8289–L8292`) proves `∃ a ε r, IsLocalLanglandsData a ε r`, uniqueness up to isomorphism, `HenniartUniqueness`, and `Natural`.

### 2.5 Exact Ramanujan Bound & Functoriality Scope (`L23632`, `L19852–L19857`, `L34993–L35004`)
- `Model.Ramanujan` (`L23632`) enforces global temperedness (`HasAlmostSquareIntegrableCoefficient` at all finite, real, and complex places at `L19853–L19854`) and the exact Satake bound `‖z‖ = 1` (no weakened exponent).
- `Results.functoriality_all_representations` (`L37658–L37659`) proves `LGroupGaloisRepresentationsTheorem` (`L25248`) and `SectionsAndComplements.Close.Gq.OtherForms` → `Forms.{global, transfer, trick, lift}` (`L34993–L35004`) for arbitrary continuous unitary $L$-group representations.

### 2.6 Corroboration of `IsVariety` vs. `IsSmoothProper` Scope Distinction
- `ReciprocityAllWeights.EtaleCohomologyOfVarieties.IsVariety` (`L9620–L9622`, `496` Stage 2 callers): strictly **smooth projective** (`SmoothOfRelativeDimension d f` + closed immersion into `Proj`), referenced by `Results.hasse_weil_smooth_proper`, `Results.automorphyOfMotives`, and `Results.riemannForMotives`.
- `MainClauses.ArithmeticGeometry.Proper.IsSmoothProper` (`L26086`, `192` Stage 2 callers): **general smooth proper** (`SmoothOfRelativeDimension d f ∧ IsProper f`), feeding `Proper.WeightMonodromyOverPadicFields` (`L26090`) and `Proper.GoodReduction` (`L26765–L26767`, conjunct of `Results.hasse_weil_smooth_proper` at `L37694`).

---

## 3. Technical Pitfalls for Automated `Challenge.lean` Auditors

1. **Constructive Witness Polarity Trap:** Counting incoming `dep_edges` on a predicate does *not* prove it is existentially inhabited—universally quantified hypotheses (`∀ a ε rec, IsLocalLanglandsData a ε rec → ...`) generate thousands of incoming references (`2,760` for `IsLocalLanglandsData`, `370` for `Datum.IsLanglands`). Confirming non-vacuity requires 1-hop `def` unfolding to explicit existential assertions (`Results.words → LLC` at `L8289`; `SatoTate → LanglandsGroup` at `L9894`).
2. **Unicode Subscripts, LIFO Scope Stacks & `_root_.` Prefixes:** Flat or ASCII-only regex parsers mis-resolve ~23% of `Challenge.lean` declarations against Stage 2 kernel names. Using a proper LIFO `namespace`/`section`/`end`/`new_file` stack with Unicode-safe identifiers and `_root_.` prefix stripping raises exact `Challenge.lean` ↔ Stage 2 matches from `72.3%` (`3,243 / 4,483`) to **`99.60%` (`4,465 / 4,483`)**. In particular, `class Smith` (`L11061`) resolves to **`GaussianFoundations.Places.Smith`** (`107` distinct Stage 2 callers, `206` edges; `Smith.toOrders` has `18,370` edges), not `GaussianFoundations.Smith`.

---

## 4. Reproducible DuckDB SQL Queries (via `lean4export-dag`)

Anyone running `lean4export-dag` against MIT's `Results-solution.ndjson.zst` can reproduce these checks directly on the `declarations` and `dep_edges` tables:

```sql
-- 1. Compare Stage 2 caller counts for IsVariety (smooth projective) vs IsSmoothProper (general)
SELECT d.decl_id, d.kind, COUNT(DISTINCT e.src_decl_id) AS s2_callers
FROM declarations d
JOIN dep_edges e
  ON e.dst_decl_id = d.decl_id
 AND e.edge_source = 'stage2_kernel_ndjson'
WHERE d.decl_id IN (
  'ReciprocityAllWeights.EtaleCohomologyOfVarieties.IsVariety',
  'MainClauses.ArithmeticGeometry.Proper.IsSmoothProper'
)
GROUP BY d.decl_id, d.kind;

-- 2. Verify graph-only transitive axioms for any Results.* theorem (type + value edges)
WITH RECURSIVE cone(decl_id, depth) AS (
    SELECT 'Results.automorphic_to_galois', 0
    UNION
    SELECT e.dst_decl_id, c.depth + 1
    FROM cone c
    JOIN dep_edges e
      ON e.src_decl_id = c.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE c.depth < 64
)
SELECT DISTINCT d.decl_id
FROM cone c
JOIN declarations d ON d.decl_id = c.decl_id
WHERE d.kind = 'axiom'
ORDER BY d.decl_id;
```
