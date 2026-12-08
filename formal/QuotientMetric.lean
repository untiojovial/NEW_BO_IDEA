import Rounds

/-! Pillar I formalization:
    1. SE(3)-Quotient Pseudometric Triangle Certificate (`quotient_triangle_certificate`
       and `quotient_bound_sharp`): without ground truth `tStar`, observing cross-arm
       quotient discrepancy `d(tCand, tInc) ≤ η` certifies `d(tCand, tStar) ≤ d(tInc, tStar) + η`.
    2. Bias Cancellation of Nominal-Centered GTF-ATE (`gtf_bias_cancellation`):
       comparing perturbed trajectories `T_ξ(θ)` only against their own nominal `T_0(θ)`
       cancels deterministic drift bias `bias(θ)` identically.
    3. Cap/Ceiling Blindness (`cap_ceiling_blindness`): any loss capped at `cap` assigns
       zero harm (`Safe`) whenever both arms exceed `cap`, unconditionally authorizing
       arbitrarily large candidate divergence `M`. -/

namespace Prism

/-- Any trajectory space equipped with an integer-scaled (e.g. micrometre/millimetre)
    quotient pseudometric `dist` modulo rigid alignment `SE(3)`. -/
structure QuotientPseudometric (T : Type) where
  dist : T → T → Nat
  self_zero : ∀ x, dist x x = 0
  symm : ∀ x y, dist x y = dist y x
  triangle : ∀ x y z, dist x z ≤ dist x y + dist y z

/-- Theorem 1 (Zero-Ground-Truth Quotient Triangle Certificate):
    If the observable alignment distance between candidate `tCand` and incumbent `tInc`
    is at most `η`, then for *every* unknown ground-truth trajectory `tStar`,
    the candidate's ATE cannot exceed the incumbent's ATE by more than `η`. -/
theorem quotient_triangle_certificate {T : Type} (M : QuotientPseudometric T)
    (tCand tInc tStar : T) (η : Nat) (hCross : M.dist tCand tInc ≤ η) :
    M.dist tCand tStar ≤ M.dist tInc tStar + η := by
  have tri := M.triangle tCand tInc tStar
  omega

/-- Sharpness of Theorem 1: without additional assumptions, `d(tCand, tInc)` is the
    tightest possible upper bound on `ATE(tCand, tStar) - ATE(tInc, tStar)`,
    attained when `tStar = tInc`. -/
theorem quotient_bound_sharp {T : Type} (M : QuotientPseudometric T) (tCand tInc : T) :
    ∃ tStar : T, M.dist tInc tStar = 0 ∧ M.dist tCand tStar = M.dist tCand tInc :=
  ⟨tInc, M.self_zero tInc, rfl⟩

/-- First-order perturbed trajectory model `T(θ, ξ) = tStar + bias(θ) + sens(θ, ξ)`
    on an integer coordinate lattice, with `sens(θ, 0) = 0` for the nominal run `ξ = 0`. -/
def trajModel (tStar : Int) (bias : Nat → Int) (sens : Nat → Int → Int)
    (θ : Nat) (ξ : Int) : Int :=
  tStar + bias θ + sens θ ξ

/-- Theorem 1b (Bias Cancellation in Fontán & Civera's Nominal-Centered GTF-ATE):
    The nominal-centered perturbation residual `T(θ, ξ) - T(θ, 0)` equals `sens(θ, ξ)`
    regardless of `bias(θ)`. Consequently, two configurations with identical perturbation
    sensitivity `sens` have identical GTF residuals even when candidate `θ₁` has
    arbitrarily large systematic drift `|bias θ₁| ≥ M` and `bias θ₀ = 0`. -/
theorem gtf_bias_cancellation (tStar : Int) (sens : Int → Int) (hZero : sens 0 = 0)
    (M : Nat) (ξ : Int) :
    let bias : Nat → Int := fun θ => if θ = 1 then Int.ofNat M else 0
    let f : Nat → Int → Int := fun θ z => trajModel tStar bias (fun _ w => sens w) θ z
    (f 1 ξ - f 1 0 = f 0 ξ - f 0 0) ∧
    ((f 1 0 - tStar) - (f 0 0 - tStar) = Int.ofNat M) := by
  dsimp [trajModel]
  rw [hZero]
  constructor <;> omega

/-- Capped loss `min(cap, raw)` in integer units. -/
def cappedLoss (cap raw : Int) : Int :=
  if cap ≤ raw then cap else raw

/-- Proposition 1a (Ceiling / Cap Blindness):
    When raw errors of both candidate (`cap + M`, for arbitrarily large `M ≥ 0`) and
    incumbent (`cap`) reach or exceed `cap`, the capped point panel with margin `eps ≥ 0`
    has *no* harmful edges and is unconditionally `Safe` for every `h` (even `h = 0`). -/
theorem cap_ceiling_blindness (n h : Nat) (cap M eps : Int)
    (hM : 0 ≤ M) (hEps : 0 ≤ eps) :
    let val : Vertex n → Int := fun v =>
      match v with
      | .inl _ => cappedLoss cap (cap + M)
      | .inr _ => cappedLoss cap cap
    let P := intervalPanel val val (fun _ => Int.le_refl _) eps
    let pt : Point P := fun v => ⟨val v, Int.le_refl _, Int.le_refl _⟩
    (cap + M) - cap = M ∧ Safe P h pt := by
  intro val P pt
  constructor
  · omega
  · rintro ⟨m, bad⟩
    have hlen := m.size_eq
    cases hm : m.edges with
    | nil => simp [hm] at hlen
    | cons p ps =>
      have hp : p ∈ m.edges := by rw [hm]; exact List.mem_cons_self ..
      have e := bad p hp
      change (pt (.inl p.1)).val - eps > (pt (.inr p.2)).val at e
      have hL : (pt (.inl p.1)).val = cap := by
        show cappedLoss cap (cap + M) = cap
        unfold cappedLoss
        have : cap ≤ cap + M := by omega
        simp [this]
      have hR : (pt (.inr p.2)).val = cap := by
        show cappedLoss cap cap = cap
        unfold cappedLoss
        simp
      rw [hL, hR] at e
      omega

end Prism
