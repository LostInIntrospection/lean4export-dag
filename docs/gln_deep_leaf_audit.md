# Deep 2–3 Hop Building-Block Audit of `constantterm/gln@2e2c0bfdd88e`

**Target Commit:** `constantterm/gln@2e2c0bfdd88ec0fd0bc137d3b503558aeb2d7474`  
**Source File:** `Challenge.lean` (`37,779` lines, LF SHA-256 `7192667d9446d5714487fb3907e57df3184e74b949f0810ab0477fc7f0b54e1d`)  
**Companion Document:** [`docs/gln_stratum3_audit.md`](./gln_stratum3_audit.md)

> **Purpose:** Top-level statement audits (1-hop) verify that headline theorems quantify over the right interfaces (`IsAut`, `IsDeRham`, `IsLocalLanglandsData`, `Model.Geometric`). To test whether a subtle placeholder or degeneracy hides **2–3 hops deeper**, this document extracts and inspects the 6 core mathematical building blocks sitting directly beneath Langlands reciprocity, automorphic forms, $p$-adic Hodge theory, and local Rankin–Selberg factors.

---

## Summary Table (6 Core Building Blocks)

| Building Block | `Challenge.lean` Lines | Role in Stack | Mathlib / Classical Anchor | Verdict |
|---|---|---|---|---|
| `DeRhamPeriods` → `PeriodRingTheory.BdR` | `L2768`, `L2675–L2681` | Beneath `FontaineMazurTheory.IsDeRham` (`L2775–L2781`) | `BdR := FractionRing (AdicCompletion (kerThetaP p R) (Localization.Away p))` (`WittVector`, `ℤ_[ℓ]`, `ℚ_[ℓ]`, `AdicCompletion`, `FractionRing`) | `faithful_to_classical` |
| `capelli` | `L4009–L4011` | Beneath `AutomorphicRepresentation.IsAut.centreFinite` (`L8623`) | Capelli determinant over `Equiv.Perm (Fin n)` and `elementaryLieDerivative` | `faithful_to_classical` |
| `Ad` / `G` / `AdelicFunction` | `L3937`, `L3941`, `L8595` | Beneath `AutomorphicRepresentation.Rep` (`L8638`) | `GL (Fin n) (AdeleRing (𝓞 F) F) → ℂ` | `faithful_to_classical` |
| `LocalCorrespondence.WD` | `L8061–L8067` | Beneath `IsLocalLanglandsCorrespondence` (`L8244`) | Smooth Frobenius-semisimple Weil–Deligne rep (`IsOpen`, `IsNilpotent N`, `ρ w * N = nrm 1 w • (N * ρ w)`, `Module.End.IsSemisimple`) | `faithful_to_classical` |
| `LocalCorrespondence.Irr` | `L8128–L8134` | Beneath `IsLocalLanglandsCorrespondence` (`L8244`) | Smooth irreducible complex representation of `GL (Fin n) x.K` (`Representation ℂ (x.G n) V`, `IsOpen`, `π.IsIrreducible`) | `faithful_to_classical` |
| `RankinSelbergIntegralLowerRank` / `EqualRank` | `L8205–L8210` | Beneath `HasLocalLAndEpsilonFactors` (`L8225`) & `IsLocalLanglandsCorrespondence.pair` (`L8251`) | Jacquet–Piatetski-Shapiro–Shalika local zeta integrals over `iwasawaIntegral₂ D` and `Measure.pi` with `‖h.val.det‖ ^ (s - (n - m)/2)` | `faithful_to_classical` |

---

## Verbatim `Challenge.lean` Excerpts

### 1. `DeRhamPeriods` (`L2768`) → `PeriodRingTheory.BdR` (`L2675–L2681`) — Fontaine's $B_{\mathrm{dR}}$
```lean
-- Challenge.lean:L2768
abbrev DeRhamPeriods : Type := PeriodRingTheory.BdR ℓ (PeriodRingTheory.AlgClosureIntegers ℤ_[ℓ] ℚ_[ℓ])

-- Challenge.lean:L2675-L2681 (unfolding PeriodRingTheory.BdR)
abbrev AinfP : Type := Localization.Away (p : Ainf p R)
def kerThetaP : Ideal (AinfP p R) := (kerTheta p R).map (algebraMap _ _)
abbrev DeRhamPeriodRingPlus₂ : Type := AdicCompletion (kerThetaP p R) (AinfP p R)
abbrev BdR : Type := FractionRing (DeRhamPeriodRingPlus₂ p R)
```
- **Check:** Unfolding `BdR` confirms Fontaine's textbook construction directly over Mathlib's `Localization.Away`, `AdicCompletion`, and `FractionRing`: $B_{\mathrm{dR}}^+ = \widehat{A_{\mathrm{inf}}[1/p]}_{(\ker \theta)}$ (`DeRhamPeriodRingPlus₂`) and $B_{\mathrm{dR}} = \mathrm{Frac}(B_{\mathrm{dR}}^+)$ (`BdR`), with `zp : ℤ_[p] →+* DeRhamPeriodRingPlus₂ p R` (`L2690`) built via `WittVector.map` and `WittVector.equiv`. *(The underlying `Ainf` / `kerTheta` / `PreTilt` definitions sit one hop deeper in `PeriodRingTheory` for specialist review.)*

### 2. `capelli` (`L4009–L4011`) — Center of the Universal Enveloping Algebra $\mathfrak{Z}(\mathfrak{g})$
```lean
def capelli (u : ℂ) (φ : H → ℂ) (g : H) : ℂ := ∑ σ : Equiv.Perm (Fin n), (σ.sign : ℤ) *
  (List.finRange n).foldr
    (fun b f x => elementaryLieDerivative j (σ b) b f x + if σ b = b then (u + ((n : ℂ) - 1) / 2 - b.val) * f x else 0) φ g
```
- **Check:** Exact column-determinant Capelli operator $\sum_{\sigma \in S_n} \mathrm{sgn}(\sigma) \prod_{b} (E_{\sigma(b), b} + \delta_{\sigma(b), b}(u + \frac{n-1}{2} - b))$, which generates $\mathfrak{Z}(\mathfrak{gl}_n)$.

### 3. `Ad`, `G`, and `AdelicFunction` (`L3937`, `L3941`, `L8595`) — Adelic $\mathrm{GL}_n(\mathbb{A}_F)$
```lean
abbrev Ad := AdeleRing (𝓞 F) F
abbrev G (n : ℕ) := GL (Fin n) (Ad F)
abbrev AdelicFunction := G F n → ℂ
```
- **Check:** Uses Mathlib's canonical `AdeleRing (𝓞 F) F` and `GL (Fin n)` with zero custom stand-ins.

### 4. `LocalCorrespondence.WD` & `WD.Irr` (`L8061–L8073`) — Weil–Deligne Representations
```lean
structure WD (x : LF) (n : ℕ) where
  ρ : x.W →* Mat n
  N : Mat n
  smooth : IsOpen {w | ρ w = 1}
  nil : IsNilpotent N
  rel : ∀ w, ρ w * N = nrm 1 w • (N * ρ w)
  ss : ∀ w, Module.End.IsSemisimple (ρ w).mulVecLin

def Irr (V : WD x n) : Prop := 0 < n ∧ ∀ S : Submodule ℂ (Fin n → ℂ), (∀ w, ∀ a ∈ S, V.ρ w *ᵥ a ∈ S) → S = ⊥ ∨ S = ⊤
```
- **Check:** Exact classical Deligne definition: open kernel (`smooth`), nilpotent monodromy operator `N` (`nil`), commutation relation $\rho(w) N \rho(w)^{-1} = \|w\| N$ (`rel`), and Frobenius semisimplicity (`ss`).

### 5. `LocalCorrespondence.Irr` (`L8128–L8134`) — Smooth Irreducible $\mathrm{GL}_n(K)$-Representations
```lean
structure Irr (x : LF) (n : ℕ) where
  V : Type
  [addCommGroup₂ : AddCommGroup V]
  [mod : Module ℂ V]
  π : Representation ℂ (x.G n) V
  smooth : ∀ a, IsOpen {g | π g a = a}
  irr : π.IsIrreducible
```
- **Check:** Uses Mathlib's `Representation ℂ (GL (Fin n) x.K) V`, open stabilizer smoothness for every vector `a`, and `π.IsIrreducible`.

### 6. `RankinSelbergIntegralLowerRank` & `RankinSelbergIntegralEqualRank` (`L8205–L8210`)
```lean
def RankinSelbergIntegralLowerRank (j : ℕ) (W : x.G n → ℂ) (W' : x.G m → ℂ) (s : ℂ) : ℂ := iwasawaIntegral₂ D fun h =>
  (∫ u : Fin j × Fin m → x.K, ev W (blk n h u) ∂Measure.pi fun _ => D.dx) * W' h *
    (‖h.val.det‖ : ℂ) ^ (s - ((n : ℂ) - m) / 2)

def RankinSelbergIntegralEqualRank (W W' : x.G (n + 1) → ℂ) (φ : (Fin (n + 1) → x.K) → ℂ) (s : ℂ) : ℂ :=
  iwasawaIntegral₂ D fun g => W g * W' g * φ (g.val (Fin.last n)) * (‖g.val.det‖ : ℂ) ^ s
```
- **Check:** Genuine Jacquet–Piatetski-Shapiro–Shalika local Rankin–Selberg integrals for both $m < n$ (with unipotent integration over `Fin j × Fin m → x.K` and determinant shift $s - (n - m)/2$) and $m = n$ (with Schwartz–Bruhat function $\varphi$ evaluated on the bottom row `g.val (Fin.last n)`).
