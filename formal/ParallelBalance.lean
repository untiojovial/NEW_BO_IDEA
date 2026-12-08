import Balance

/-! Pillar II formalization: Parallel Batch & Learning-Augmented Primal-Dual Balance
    (`p-Balance` / `GP-p-Balance`).

    At an undecided pending list `U`, a wave executor may:
    1. (`charge`) Pick *any* valid refutation witness `W` (including speculative witnesses
       `W ⊆ U \ Q` formed by setting already-queued vertices `Q` to `P.fav`, proved valid
       in `optimistic_batch_witness`) and lower every balance in `W` equally by `δ`;
    2. (`dispatch`) Reveal in parallel *any* non-empty duplicate-free batch `Q ⊆ U`
       (ordered by an arbitrary GP surrogate priority from `axisforge_bo`) whose balances
       have reached zero (`r v = c v`), where every `v ∈ Q` is bounded by `ρ_cap` times
       the cheapest witness of `U`.

    Main machine-checked results (zero `sorry`, standard axioms only):
    * `optimistic_batch_witness`: a witness `W` avoiding a queued batch `Q` when `Q` is
      optimistically fixed to `P.fav` is a genuine `BWitness` of the true state `U`.
    * `p_balance_authorize`: for *any* GP priority, *any* worker count `p`, *any* `ρ_cap`,
      and *any* offline certificate `O`, total spending satisfies `sp ≤ 2 (h + 1) C*`.
    * `p_balance_refute_ratio`: for *any* true refutation `B`, total spending satisfies
      `sp ≤ 2 * n * ρ_cap * R*` (eliminating the unbounded `M + 1` blowup of `rounds`).
    * `p_balance_wave_bound`: when every parallel wave dispatches at least `b ≥ 1`
      queries, the number of waves `w` satisfies `b * w ≤ 2 * n`. -/

namespace Prism

theorem remaining_erase_eq (q : Vertex n) (qs : List (Vertex n)) :
    ∀ {U : List (Vertex n)}, U.Nodup →
      remaining (U.erase q) qs = remaining U (q :: qs)
  | [], _ => by simp [remaining]
  | a :: as, ndU => by
    have ⟨aNotInAs, ndAs⟩ := List.nodup_cons.mp ndU
    by_cases ha : a = q
    · subst ha
      rw [List.erase_cons_head]
      unfold remaining
      simp only [List.filter_cons, List.mem_cons, true_or, not_true_eq_false, decide_false,
        Bool.false_eq_true, ↓reduceIte]
      apply List.filter_congr
      intro x hx
      have xNeA : x ≠ a := fun e => aNotInAs (e ▸ hx)
      simp [xNeA]
    · have erTail : (a :: as).erase q = a :: as.erase q := by
        simp [List.erase_cons, beq_iff_eq, ha]
      rw [erTail]
      have ih := remaining_erase_eq q qs ndAs
      unfold remaining at ih ⊢
      rw [List.filter_cons, List.filter_cons]
      by_cases hqs : a ∈ qs
      · have h1 : decide (a ∉ qs) = false := decide_eq_false (fun hn => hn hqs)
        have h2 : decide (a ∉ q :: qs) = false :=
          decide_eq_false (fun hn => hn (List.mem_cons_of_mem q hqs))
        rw [h1, h2]
        exact ih
      · have h1 : decide (a ∉ qs) = true := decide_eq_true hqs
        have h2 : decide (a ∉ q :: qs) = true :=
          decide_eq_true (fun hm => (List.mem_cons.mp hm).elim ha hqs)
        rw [h1, h2]
        exact congrArg (a :: ·) ih

/-- Erasing a whole batch `Q` from `U` via `remaining U Q`. -/
theorem sumOn_remaining_add (f : Vertex n → Nat) :
    ∀ {U : List (Vertex n)} (Q : List (Vertex n)),
      U.Nodup → Q.Nodup → (∀ v ∈ Q, v ∈ U) →
      sumOn f (remaining U Q) + sumOn f Q = sumOn f U := by
  intro U Q ndU ndQ sub
  induction Q generalizing U with
  | nil =>
    have hrem : remaining U [] = U := by
      unfold remaining
      induction U with
      | nil => rfl
      | cons a as ih => simp [ih]
    simp [hrem, sumOn]
  | cons q qs ih =>
    have ⟨qNotInQs, ndQs⟩ := List.nodup_cons.mp ndQ
    have qInU : q ∈ U := sub q (List.mem_cons_self ..)
    have ndErase : (U.erase q).Nodup := ndU.erase q
    have subErase : ∀ v ∈ qs, v ∈ U.erase q := by
      intro v hv
      have ne : v ≠ q := fun e => qNotInQs (e ▸ hv)
      exact (List.mem_erase_of_ne ne).mpr (sub v (List.mem_cons_of_mem _ hv))
    have step := ih ndErase ndQs subErase
    rw [← remaining_erase_eq q qs ndU]
    have er := sumOn_erase f qInU
    simp only [sumOn]
    omega

theorem length_remaining_add :
    ∀ {U : List (Vertex n)} (Q : List (Vertex n)),
      U.Nodup → Q.Nodup → (∀ v ∈ Q, v ∈ U) →
      (remaining U Q).length + Q.length = U.length := by
  intro U Q ndU ndQ sub
  have ones := sumOn_remaining_add (fun _ => 1) Q ndU ndQ sub
  have asLen : ∀ L : List (Vertex n), sumOn (fun _ => 1) L = L.length := by
    intro L
    induction L with
    | nil => rfl
    | cons _ _ ih => simp [sumOn, ih]; omega
  rw [asLen, asLen, asLen] at ones
  exact ones

theorem remaining_sublist (U Q : List (Vertex n)) : (remaining U Q).Sublist U :=
  List.filter_sublist

/-- Key Speculative Batching Lemma:
    Suppose `Q ⊆ U` is already queued in the current parallel wave (not yet revealed).
    If we optimistically set `Q` to `P.fav` (removing `Q` from the active uncertain set,
    i.e. looking at `remaining U Q` on a point `xFavQ` that equals `P.fav` on `Q` and
    `x` outside `U`), then ANY `BWitness P h xFavQ (remaining U Q) W` is *automatically*
    a genuine `BWitness P h x U W` of the true unrevealed state `(U, x)`! -/
theorem optimistic_batch_witness {P : Panel n} {h : Nat} {x : Point P}
    {U Q W : List (Vertex n)}
    (xFavQ : Point P)
    (hAgree : ∀ v, v ∉ U → xFavQ v = x v)
    (hFavQ : ∀ v ∈ Q, xFavQ v = P.fav v)
    (wSpec : BWitness P h xFavQ (remaining U Q) W) :
    BWitness P h x U W := by
  obtain ⟨ndW, pendRem, z, m, compRem, favRem, badZ, endsW⟩ := wSpec
  have pendU : ∀ v ∈ W, v ∈ U := fun v hv => (List.mem_filter.mp (pendRem v hv)).1
  have disjQW : ∀ v ∈ Q, v ∉ W := by
    intro v hvQ hvW
    have hm := List.mem_filter.mp (pendRem v hvW)
    have : v ∉ Q := by simpa using hm.2
    exact this hvQ
  refine ⟨ndW, pendU, z, m, ?_, ?_, badZ, endsW⟩
  · intro v hvNotU
    have hvNotRem : v ∉ remaining U Q := fun hm => hvNotU (List.mem_filter.mp hm).1
    rw [compRem v hvNotRem, hAgree v hvNotU]
  · intro v hvU hvNotW
    by_cases hvQ : v ∈ Q
    · have hvNotRem : v ∉ remaining U Q := by
        intro hm
        have : v ∉ Q := by simpa [remaining] using (List.mem_filter.mp hm).2
        exact this hvQ
      rw [compRem v hvNotRem, hFavQ v hvQ]
    · have hvRem : v ∈ remaining U Q := List.mem_filter.mpr ⟨hvU, by simpa using hvQ⟩
      exact favRem v hvRem hvNotW

/-- Multi-witness parallel wave execution (`p-Balance` / `GP-p-Balance`) with price cap
    factor `ρCap : Nat` (`ρCap = 0` disables the refute guard; `ρCap ≥ 1` enforces it).
    Indices: `(U : pending) → (r : accumulated reductions) → (sp : money spent) →
              (D : total dual decrement) → (k : revealed count) → (waves : wave count)`. -/
inductive WaveRun (P : Panel n) (h : Nat) (x : Point P) (c : Vertex n → Nat)
    (ρCap : Nat) (U₀ : List (Vertex n)) :
    List (Vertex n) → (Vertex n → Nat) → Nat → Nat → Nat → Nat → Prop
  | start : WaveRun P h x c ρCap U₀ U₀ (fun _ => 0) 0 0 0 0
  | charge {U r sp D k waves W δ} :
      WaveRun P h x c ρCap U₀ U r sp D k waves →
      BWitness P h x U W →
      (∀ w ∈ W, r w + δ ≤ c w) →
      WaveRun P h x c ρCap U₀ U (fun u => if u ∈ W then r u + δ else r u)
        sp (D + δ) k waves
  | dispatch {U r sp D k waves Q} :
      WaveRun P h x c ρCap U₀ U r sp D k waves →
      Q ≠ [] →
      Q.Nodup →
      (∀ v ∈ Q, v ∈ U) →
      (∀ v ∈ Q, r v = c v) →
      (0 < ρCap → ∀ W', BWitness P h x U W' → ∀ v ∈ Q, c v ≤ ρCap * sumOn c W') →
      WaveRun P h x c ρCap U₀ (remaining U Q) r
        (sp + sumOn c Q) D (k + Q.length) (waves + 1)

section WaveInvariants
variable {P : Panel n} {h : Nat} {x : Point P} {c : Vertex n → Nat}
         {ρCap : Nat} {U₀ : List (Vertex n)}

theorem WaveRun.sublist (run : WaveRun P h x c ρCap U₀ U r sp D k waves) : U.Sublist U₀ := by
  induction run with
  | start => exact List.Sublist.refl _
  | charge _ _ _ ih => exact ih
  | dispatch _ _ _ _ _ _ ih => exact List.Sublist.trans (remaining_sublist _ _) ih

theorem WaveRun.bounded (run : WaveRun P h x c ρCap U₀ U r sp D k waves) : ∀ u, r u ≤ c u := by
  induction run with
  | start => intro u; exact Nat.zero_le _
  | @charge U r sp D k waves W δ _ _ fits ih =>
    intro u
    by_cases hu : u ∈ W
    · simpa [hu] using fits u hu
    · simpa [hu] using ih u
  | dispatch _ _ _ _ _ _ ih => exact ih

theorem sumOn_congr {f g : Vertex n → Nat} :
    ∀ {L : List (Vertex n)}, (∀ v ∈ L, f v = g v) → sumOn f L = sumOn g L
  | [], _ => rfl
  | v :: vs, hEq => by
    have hv := hEq v (List.mem_cons_self ..)
    have hvs := sumOn_congr (fun u hu => hEq u (List.mem_cons_of_mem _ hu))
    simp [sumOn, hv, hvs]

/-- Dual accounting invariant preserved across arbitrary parallel batch dispatches:
    `sp + sumOn r U ≤ 2 (h + 1) * D`. -/
theorem WaveRun.charge_le (nd : U₀.Nodup) (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    sp + sumOn r U ≤ 2 * (h + 1) * D := by
  induction run with
  | start =>
    have zeroSum : ∀ L : List (Vertex n), sumOn (fun _ => 0) L = 0 := by
      intro L; induction L with
      | nil => rfl
      | cons _ _ ih => simp [sumOn, ih]
    simp [zeroSum]
  | @charge U r sp D k waves W δ prev wit _ ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    have bump := sumOn_bump r W δ U
    have cnt : U.countP (fun u => decide (u ∈ W)) ≤ 2 * (h + 1) :=
      Nat.le_trans (countP_mem_le ndU) wit.length_le
    have mul : δ * U.countP (fun u => decide (u ∈ W)) ≤ δ * (2 * (h + 1)) :=
      Nat.mul_le_mul_left _ cnt
    rw [Nat.mul_add, Nat.mul_comm (2 * (h + 1)) δ]
    omega
  | @dispatch U r sp D k waves Q prev _ ndQ subQ zeroQ _ ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    have split := sumOn_remaining_add r Q ndU ndQ subQ
    have eqPay : sumOn r Q = sumOn c Q := sumOn_congr zeroQ
    omega

/-- Every witness reduction charges at least `δ` to the pending subset of any true
    offline certificate `O`. -/
theorem WaveRun.decrement_le (cert : Offline P h x O)
    (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    D ≤ sumOn r (U₀.filter (fun v => decide (v ∈ O))) := by
  induction run with
  | start => exact Nat.zero_le _
  | @charge U r sp D k waves W δ prev wit _ ih =>
    obtain ⟨w, hw, ho, hu⟩ := wit.hits cert
    have mem : w ∈ U₀.filter (fun v => decide (v ∈ O)) :=
      List.mem_filter.mpr ⟨prev.sublist.subset hu, by simpa using ho⟩
    have pos := countP_pos_of_mem mem hw
    have bump := sumOn_bump r W δ (U₀.filter (fun v => decide (v ∈ O)))
    have : δ ≤ δ * (U₀.filter (fun v => decide (v ∈ O))).countP (fun u => decide (u ∈ W)) :=
      Nat.le_mul_of_pos_right _ pos
    omega
  | dispatch _ _ _ _ _ _ ih => exact ih

theorem WaveRun.length_eq (nd : U₀.Nodup)
    (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    U.length + k = U₀.length := by
  induction run with
  | start => rfl
  | charge _ _ _ ih => exact ih
  | @dispatch U r sp D k waves Q prev _ ndQ subQ _ _ ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    have split := length_remaining_add Q ndU ndQ subQ
    omega

end WaveInvariants

/-- Main Authorize Theorem for Parallel & GP-Guided `p-Balance` (`GP-p-Balance`):
    For *every* offline certificate `O` (an optimal one gives `C*`), *every* worker
    budget, *every* `ρCap`, and *every* GP-surrogate priority over zeroed vertices,
    total work spent on any prefix is at most `2 (h + 1) * C*`. -/
theorem p_balance_authorize {P : Panel n} {h : Nat} {x : Point P}
    {c : Vertex n → Nat} {ρCap : Nat} {U₀ O : List (Vertex n)}
    (nd : U₀.Nodup) (cert : Offline P h x O)
    (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    sp ≤ 2 * (h + 1) * sumOn c (U₀.filter (fun v => decide (v ∈ O))) := by
  have a := run.charge_le nd
  have b := run.decrement_le cert
  have e := sumOn_mono run.bounded (U₀.filter (fun v => decide (v ∈ O)))
  have : 2 * (h + 1) * D ≤ 2 * (h + 1) * sumOn c (U₀.filter (fun v => decide (v ∈ O))) :=
    Nat.mul_le_mul_left _ (Nat.le_trans b e)
  omega

theorem sumOn_le_length_mul {f : Vertex n → Nat} {bound : Nat} :
    ∀ {Q : List (Vertex n)}, (∀ v ∈ Q, f v ≤ bound) → sumOn f Q ≤ Q.length * bound
  | [], _ => by simp [sumOn]
  | v :: vs, hB => by
    have hv := hB v (List.mem_cons_self ..)
    have hvs := sumOn_le_length_mul (fun u hu => hB u (List.mem_cons_of_mem _ hu))
    simp only [sumOn, List.length_cons, Nat.succ_mul]
    omega

/-- Refute Cost Bound per revealed query in `WaveRun` when `0 < ρCap`. -/
theorem WaveRun.refute_cost_le {P : Panel n} {h : Nat} {x : Point P}
    {c : Vertex n → Nat} {ρCap : Nat} {U₀ B : List (Vertex n)}
    (hPos : 0 < ρCap) (nd : U₀.Nodup) (ref : Refutation P h x B)
    (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    sp ≤ k * (ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B)))) := by
  induction run with
  | start => simp
  | charge _ _ _ ih => exact ih
  | @dispatch U r sp D k waves Q prev _ _ _ _ capGuard ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    obtain ⟨WB, witB, costB⟩ := refutation_witness c ndU ref
    have shrink : sumOn c (U.filter (fun v => decide (v ∈ B))) ≤
        sumOn c (U₀.filter (fun v => decide (v ∈ B))) :=
      sumOn_sublist c (List.Sublist.filter _ prev.sublist)
    have perVertex : ∀ v ∈ Q, c v ≤ ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B))) := by
      intro v hv
      have g := capGuard hPos WB witB v hv
      have m1 : ρCap * sumOn c WB ≤ ρCap * sumOn c (U.filter (fun v => decide (v ∈ B))) :=
        Nat.mul_le_mul_left _ costB
      have m2 : ρCap * sumOn c (U.filter (fun v => decide (v ∈ B))) ≤
          ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B))) :=
        Nat.mul_le_mul_left _ shrink
      exact Nat.le_trans g (Nat.le_trans m1 m2)
    have batchCost := sumOn_le_length_mul perVertex
    rw [Nat.add_mul]
    omega

/-- Main Refute Theorem for Parallel & GP-Guided `p-Balance`:
    With `0 < ρCap` (e.g. `ρCap = 1` gives exact `2 n R*`), `WaveRun` spends at most
    `2 * n * ρCap * R*` when refuting, completely preventing the unbounded `M + 1`
    failure of whole-certificate `rounds` (Proposition 10e). -/
theorem p_balance_refute_ratio {P : Panel n} {h : Nat} {x : Point P}
    {c : Vertex n → Nat} {ρCap : Nat} {U₀ B : List (Vertex n)}
    (hPos : 0 < ρCap) (nd : U₀.Nodup) (ref : Refutation P h x B)
    (run : WaveRun P h x c ρCap U₀ U r sp D k waves) :
    sp ≤ 2 * n * ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B))) := by
  have cost := run.refute_cost_le hPos nd ref
  have lenEq := run.length_eq nd
  have kLeU0 : k ≤ U₀.length := by omega
  have u0Le2n : U₀.length ≤ 2 * n := by
    rw [← length_vertices n]
    exact length_le_of_nodup_subset nd (fun v _ => mem_vertices v)
  have kLe2n : k ≤ 2 * n := Nat.le_trans kLeU0 u0Le2n
  have mulLe : k * (ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B)))) ≤
      (2 * n) * (ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B)))) :=
    Nat.mul_le_mul_right _ kLe2n
  have assoc : (2 * n) * (ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B)))) =
      2 * n * ρCap * sumOn c (U₀.filter (fun v => decide (v ∈ B))) :=
    (Nat.mul_assoc (2 * n) ρCap (sumOn c (U₀.filter (fun v => decide (v ∈ B))))).symm
  rw [← assoc]
  exact Nat.le_trans cost mulLe

/-- Parallel Wave-Depth Speedup Theorem:
    Whenever every dispatched parallel wave has batch size at least `b ≥ 1`,
    a trace of `waves` parallel waves reveals at least `b * waves` distinct vertices,
    so `b * waves ≤ 2 * n` (cutting sequential query depth by factor `b`). -/
inductive MinBatchWaveRun (P : Panel n) (h : Nat) (x : Point P) (c : Vertex n → Nat)
    (b : Nat) (U₀ : List (Vertex n)) :
    List (Vertex n) → (Vertex n → Nat) → Nat → Nat → Prop
  | start : MinBatchWaveRun P h x c b U₀ U₀ (fun _ => 0) 0 0
  | charge {U r k waves W δ} :
      MinBatchWaveRun P h x c b U₀ U r k waves →
      BWitness P h x U W →
      (∀ w ∈ W, r w + δ ≤ c w) →
      MinBatchWaveRun P h x c b U₀ U (fun u => if u ∈ W then r u + δ else r u) k waves
  | dispatch {U r k waves Q} :
      MinBatchWaveRun P h x c b U₀ U r k waves →
      b ≤ Q.length →
      Q.Nodup →
      (∀ v ∈ Q, v ∈ U) →
      MinBatchWaveRun P h x c b U₀ (remaining U Q) r (k + Q.length) (waves + 1)

theorem MinBatchWaveRun.sublist (run : MinBatchWaveRun P h x c b U₀ U r k waves) :
    U.Sublist U₀ := by
  induction run with
  | start => exact List.Sublist.refl _
  | charge _ _ _ ih => exact ih
  | dispatch _ _ _ _ ih => exact List.Sublist.trans (remaining_sublist _ _) ih

theorem MinBatchWaveRun.progress (nd : U₀.Nodup)
    (run : MinBatchWaveRun P h x c b U₀ U r k waves) :
    b * waves ≤ k ∧ U.length + k = U₀.length := by
  induction run with
  | start => simp
  | charge _ _ _ ih => exact ih
  | @dispatch U r k waves Q prev hb ndQ subQ ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    have split := length_remaining_add Q ndU ndQ subQ
    rw [Nat.mul_add, Nat.mul_one]
    constructor <;> omega

theorem p_balance_wave_bound {P : Panel n} {h : Nat} {x : Point P}
    {c : Vertex n → Nat} {b : Nat} {U₀ : List (Vertex n)}
    (nd : U₀.Nodup) (run : MinBatchWaveRun P h x c b U₀ U r k waves) :
    b * waves ≤ 2 * n := by
  have ⟨bwLeK, lenEq⟩ := run.progress nd
  have u0Le2n : U₀.length ≤ 2 * n := by
    rw [← length_vertices n]
    exact length_le_of_nodup_subset nd (fun v _ => mem_vertices v)
  omega

end Prism
