import QuotientMetric

/-! Extension for Open-Loop Dense RGB-D Odometry (Section VII -> Study E):
    Zero-Ground-Truth Forward--Backward Cycle Consistency (`CycleConsistency.lean`).

    1. `cycle_hysteresis_lower_bound`: In any `QuotientPseudometric T` (e.g., Kabsch
       `SE(3)`-aligned trajectory RMSE), comparing the forward nominal trajectory `tFwd`
       against the time-reversed backward nominal trajectory `tBwdRev` gives a
       ground-truth-free lower bound on true ATE: if `2 * δ ≤ d(tFwd, tBwdRev)`, then
       every possible ground truth `tStar` satisfies `δ ≤ d(tFwd, tStar) ∨ δ ≤ d(tBwdRev, tStar)`.
    2. `cycle_detects_smooth_drift`: Under smooth constant-velocity odometry bias `b(θ)`
       (where forward integration accumulates `Δ + b(θ) + sens(ξ)` and backward integration
       accumulates `-Δ + b(θ) + sens(ξ)`, so time-reversed backward displacement is
       `Δ - b(θ) - sens(ξ)`), nominal-centered GTF sensitivity cancels `b(θ)` identically,
       whereas the nominal forward--backward cycle residual equals `2 * b(θ) = 2 * M`. -/

namespace Prism

/-- Theorem 4a (Zero-Ground-Truth Forward--Backward Cycle Lower Bound):
    If observable forward-vs-reversed-backward quotient discrepancy is at least `2 * δ`,
    then for *every* unknown ground-truth trajectory `tStar`, at least one of the
    forward or backward nominal trajectories incurs true geometric error at least `δ`. -/
theorem cycle_hysteresis_lower_bound {T : Type} (M : QuotientPseudometric T)
    (tFwd tBwdRev tStar : T) (δ : Nat)
    (hCycle : 2 * δ ≤ M.dist tFwd tBwdRev) :
    δ ≤ M.dist tFwd tStar ∨ δ ≤ M.dist tBwdRev tStar := by
  have tri := M.triangle tFwd tStar tBwdRev
  have hSym := M.symm tStar tBwdRev
  rw [hSym] at tri
  omega

/-- Smooth directional odometry drift model:
    - Forward nominal + perturbed displacement: `Δ + bias(θ) + sens(ξ)`
    - Time-reversed backward nominal displacement (`ξ = 0`): `Δ - bias(θ)` -/
def fwdDisp (Δ : Int) (bias : Nat → Int) (sens : Int → Int) (θ : Nat) (ξ : Int) : Int :=
  Δ + bias θ + sens ξ

def bwdRevNomDisp (Δ : Int) (bias : Nat → Int) (θ : Nat) : Int :=
  Δ - bias θ

/-- Theorem 4b (Cycle Consistency Exposes Smooth Unlooped Drift Invisible to GTF-ATE):
    For arbitrarily large smooth drift `M : Nat` (`bias 1 = M`, `bias 0 = 0`) with
    `sens 0 = 0`, candidate `θ = 1` and unbiased incumbent `θ = 0` have identical
    nominal-centered GTF residuals, yet candidate's forward--backward cycle residual
    is `2 * M` while incumbent's cycle residual is `0`. -/
theorem cycle_detects_smooth_drift (Δ : Int) (sens : Int → Int) (hZero : sens 0 = 0)
    (M : Nat) (ξ : Int) :
    let bias : Nat → Int := fun θ => if θ = 1 then Int.ofNat M else 0
    let fFwd := fwdDisp Δ bias sens
    let fBwd := bwdRevNomDisp Δ bias
    (fFwd 1 ξ - fFwd 1 0 = fFwd 0 ξ - fFwd 0 0) ∧
    (fFwd 1 0 - fBwd 1 = 2 * Int.ofNat M) ∧
    (fFwd 0 0 - fBwd 0 = 0) := by
  dsimp [fwdDisp, bwdRevNomDisp]
  rw [hZero]
  refine ⟨?_, ?_, ?_⟩ <;> omega

end Prism

/-- info: 'Prism.cycle_hysteresis_lower_bound' depends on axioms: [propext, Quot.sound] -/
#guard_msgs in #print axioms Prism.cycle_hysteresis_lower_bound

/-- info: 'Prism.cycle_detects_smooth_drift' depends on axioms: [propext, Quot.sound] -/
#guard_msgs in #print axioms Prism.cycle_detects_smooth_drift
