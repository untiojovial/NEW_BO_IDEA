import Rounds

/-! Proposition 10f: the two-sided balance (local-ratio) rule.

    Every vertex carries a balance, initially its natural-number price. At each
    undecided state the rule picks a possible refutation witness `W` (pending
    endpoints of a harmful matching in a compatible point that is favourable on
    the other pending vertices), lowers every balance in `W` by the same amount
    and reveals a vertex of `W` whose balance reaches zero.

    * Authorize side: for every offline certificate `O`, the spending of any
      prefix is at most `2 (h + 1)` times the price of the pending part of `O`.
    * Refute side: if each witness is cheapest by original price, every
      purchase costs at most the pending price of any true refutation `B`, and
      there are at most `2 n` purchases.

    The run below allows any decrement that keeps balances nonnegative and any
    revealed vertex of `W` whose balance reaches zero, so it covers the rule
    `run_policy(rule="balance")` of `prism/policy.py` with integer prices. -/

namespace Prism

/-- Sum of `f` over a list, as a plain recursion to keep rewriting explicit. -/
def sumOn (f : Vertex n → Nat) : List (Vertex n) → Nat
  | [] => 0
  | v :: vs => f v + sumOn f vs

theorem sumOn_mono {f g : Vertex n → Nat} (le : ∀ v, f v ≤ g v) :
    ∀ l : List (Vertex n), sumOn f l ≤ sumOn g l
  | [] => Nat.le_refl _
  | v :: vs => Nat.add_le_add (le v) (sumOn_mono le vs)

theorem sumOn_sublist (f : Vertex n → Nat) {l₁ l₂ : List (Vertex n)} (s : l₁.Sublist l₂) :
    sumOn f l₁ ≤ sumOn f l₂ := by
  induction s with
  | slnil => exact Nat.le_refl _
  | cons a _ ih => simp only [sumOn]; omega
  | cons₂ a _ ih => simp only [sumOn]; omega

theorem sumOn_erase (f : Vertex n → Nat) {a : Vertex n} :
    ∀ {l : List (Vertex n)}, a ∈ l → sumOn f (l.erase a) + f a = sumOn f l
  | [], h => (List.not_mem_nil h).elim
  | b :: bs, h => by
    by_cases hb : b = a
    · subst hb; simp [sumOn, List.erase_cons_head]; omega
    · have ha : a ∈ bs := by
        rcases List.mem_cons.mp h with e | e
        · exact absurd e.symm hb
        · exact e
      have ih := sumOn_erase f ha
      have : (b :: bs).erase a = b :: bs.erase a := by
        simp [List.erase_cons, beq_iff_eq, hb]
      rw [this]; simp only [sumOn]; omega

/-- Adding `d` on the members of `W` adds `d` once per listed member. -/
theorem sumOn_bump (r : Vertex n → Nat) (W : List (Vertex n)) (d : Nat) :
    ∀ l : List (Vertex n),
      sumOn (fun u => if u ∈ W then r u + d else r u) l = sumOn r l + d * l.countP (fun u => decide (u ∈ W))
  | [] => by simp [sumOn]
  | v :: vs => by
    have ih := sumOn_bump r W d vs
    by_cases hv : v ∈ W
    · simp only [sumOn, hv, if_true, List.countP_cons_of_pos (p := fun u => decide (u ∈ W)) (by simpa using hv)]
      rw [ih, Nat.mul_add]; omega
    · simp only [sumOn, hv, if_false, List.countP_cons_of_neg (p := fun u => decide (u ∈ W)) (by simpa using hv)]
      rw [ih]; omega

/-- Pigeonhole for lists: a duplicate-free list inside `W` is no longer than `W`. -/
theorem length_le_of_nodup_subset :
    ∀ {l W : List (Vertex n)}, l.Nodup → (∀ v ∈ l, v ∈ W) → l.length ≤ W.length
  | [], _, _, _ => Nat.zero_le _
  | a :: l, W, nd, sub => by
    have ⟨notMem, nd'⟩ := List.nodup_cons.mp nd
    have aW : a ∈ W := sub a (List.mem_cons_self ..)
    have sub' : ∀ v ∈ l, v ∈ W.erase a := by
      intro v hv
      have ne : v ≠ a := fun e => notMem (e ▸ hv)
      exact (List.mem_erase_of_ne ne).mpr (sub v (List.mem_cons_of_mem _ hv))
    have ih := length_le_of_nodup_subset nd' sub'
    rw [List.length_erase_of_mem aW] at ih
    have pos : 0 < W.length := List.length_pos_of_mem aW
    simp only [List.length_cons]; omega

theorem countP_mem_le {U W : List (Vertex n)} (nd : U.Nodup) :
    U.countP (fun u => decide (u ∈ W)) ≤ W.length := by
  rw [List.countP_eq_length_filter]
  apply length_le_of_nodup_subset (List.Nodup.sublist List.filter_sublist nd)
  intro v hv
  simpa using (List.mem_filter.mp hv).2

theorem countP_pos_of_mem {l W : List (Vertex n)} {v : Vertex n} (hl : v ∈ l) (hw : v ∈ W) :
    0 < l.countP (fun u => decide (u ∈ W)) :=
  List.countP_pos_iff.mpr ⟨v, hl, by simpa using hw⟩

/-- A possible refutation witness at the pending list `U`. -/
structure BWitness (P : Panel n) (h : Nat) (x : Point P) (U W : List (Vertex n)) : Prop where
  nodup : W.Nodup
  pending : ∀ v ∈ W, v ∈ U
  point : ∃ (z : Point P) (m : Matching n h), Compatible U z x ∧
    (∀ v ∈ U, v ∉ W → z v = P.fav v) ∧ Damaging P m z ∧ ∀ v ∈ W, v ∈ m.ends

theorem BWitness.length_le {P : Panel n} {x : Point P} {U W : List (Vertex n)}
    (w : BWitness P h x U W) : W.length ≤ 2 * (h + 1) := by
  obtain ⟨_, m, _, _, _, ends⟩ := w.point
  rw [← m.ends_length]
  exact length_le_of_nodup_subset w.nodup ends

/-- Every witness meets the pending part of every offline certificate. -/
theorem BWitness.hits {P : Panel n} {x : Point P} {U W O : List (Vertex n)}
    (w : BWitness P h x U W) (cert : Offline P h x O) : ∃ v ∈ W, v ∈ O ∧ v ∈ U := by
  classical
  obtain ⟨z, m, past, fav, bad, _⟩ := w.point
  apply Classical.byContradiction
  intro miss
  let y : Point P := fun v => if v ∈ O then x v else z v
  have good : Safe P h y := cert y (fun v hv => by simp [y, hv])
  have zgood : Safe P h z := by
    apply favourable_preserves_safe good
    intro v
    by_cases ho : v ∈ O
    · by_cases hu : v ∈ U
      · have hw : v ∉ W := fun hw => miss ⟨v, hw, ho, hu⟩
        exact Or.inr (fav v hu hw)
      · exact Or.inl (by simpa [y, ho] using past v hu)
    · exact Or.inl (by simp [y, ho])
  exact zgood ⟨m, bad⟩

/-- Reachable states of the balance rule from the pending list `U₀`:
    pending list, accumulated reductions `r` (balance = price - r), money spent
    and total decrement `D`. Each step may also require the witness to be the
    cheapest by original price (`cheap`), used only for the refute side. -/
inductive BRun (P : Panel n) (h : Nat) (x : Point P) (c : Vertex n → Nat)
    (cheap : Bool) (U₀ : List (Vertex n)) :
    List (Vertex n) → (Vertex n → Nat) → Nat → Nat → Nat → Prop
  | start : BRun P h x c cheap U₀ U₀ (fun _ => 0) 0 0 0
  | step {U r sp D k W δ v} :
      BRun P h x c cheap U₀ U r sp D k →
      BWitness P h x U W →
      (cheap = true → ∀ W', BWitness P h x U W' → sumOn c W ≤ sumOn c W') →
      (∀ w ∈ W, r w + δ ≤ c w) →
      v ∈ W → r v + δ = c v →
      BRun P h x c cheap U₀ (U.erase v) (fun u => if u ∈ W then r u + δ else r u)
        (sp + c v) (D + δ) (k + 1)

section Invariants
variable {P : Panel n} {x : Point P} {c : Vertex n → Nat} {cheap : Bool} {U₀ : List (Vertex n)}

theorem BRun.sublist (run : BRun P h x c cheap U₀ U r sp D k) : U.Sublist U₀ := by
  induction run with
  | start => exact List.Sublist.refl _
  | step _ _ _ _ _ _ ih => exact List.Sublist.trans List.erase_sublist ih

theorem BRun.bounded (run : BRun P h x c cheap U₀ U r sp D k) : ∀ u, r u ≤ c u := by
  induction run with
  | start => intro u; exact Nat.zero_le _
  | @step U r sp D k W δ v _ _ _ fits _ _ ih =>
    intro u
    by_cases hu : u ∈ W
    · simpa [hu] using fits u hu
    · simpa [hu] using ih u

/-- Spending plus the reductions still held by pending vertices never exceeds
    `2 (h + 1)` times the total decrement. -/
theorem BRun.charge (nd : U₀.Nodup) (run : BRun P h x c cheap U₀ U r sp D k) :
    sp + sumOn r U ≤ 2 * (h + 1) * D := by
  induction run with
  | start =>
    simp only [Nat.mul_zero]
    have : ∀ l : List (Vertex n), sumOn (fun _ => 0) l = 0 := by
      intro l; induction l with
      | nil => rfl
      | cons _ _ ih => simp [sumOn, ih]
    simp [this]
  | @step U r sp D k W δ v prev wit _ _ hv hz ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    have vU : v ∈ U := wit.pending v hv
    have erase := sumOn_erase (fun u => if u ∈ W then r u + δ else r u) vU
    simp only [hv, if_true, hz] at erase
    have bump := sumOn_bump r W δ U
    have cnt : U.countP (fun u => decide (u ∈ W)) ≤ 2 * (h + 1) :=
      Nat.le_trans (countP_mem_le ndU) wit.length_le
    have mul : δ * U.countP (fun u => decide (u ∈ W)) ≤ δ * (2 * (h + 1)) :=
      Nat.mul_le_mul_left _ cnt
    rw [Nat.mul_add, Nat.mul_comm (2 * (h + 1)) δ]
    omega

/-- The total decrement is paid for by the pending part of any offline certificate. -/
theorem BRun.decrement (cert : Offline P h x O) (run : BRun P h x c cheap U₀ U r sp D k) :
    D ≤ sumOn r (U₀.filter (fun v => decide (v ∈ O))) := by
  induction run with
  | start => exact Nat.zero_le _
  | @step U r sp D k W δ v prev wit _ _ _ _ ih =>
    obtain ⟨w, hw, ho, hu⟩ := wit.hits cert
    have mem : w ∈ U₀.filter (fun v => decide (v ∈ O)) :=
      List.mem_filter.mpr ⟨prev.sublist.subset hu, by simpa using ho⟩
    have pos := countP_pos_of_mem mem hw
    have bump := sumOn_bump r W δ (U₀.filter (fun v => decide (v ∈ O)))
    have : δ ≤ δ * (U₀.filter (fun v => decide (v ∈ O))).countP (fun u => decide (u ∈ W)) :=
      Nat.le_mul_of_pos_right _ pos
    omega

end Invariants

/-- Proposition 10f, authorize side: with `O` any offline certificate (an
    optimal one gives `C*`), the balance rule spends at most `2 (h + 1)` times
    the price of the pending part of `O`, on every prefix of the audit. -/
theorem balance_authorize {P : Panel n} {x : Point P} {c : Vertex n → Nat} {cheap : Bool}
    {U₀ O : List (Vertex n)} (nd : U₀.Nodup) (cert : Offline P h x O)
    (run : BRun P h x c cheap U₀ U r sp D k) :
    sp ≤ 2 * (h + 1) * sumOn c (U₀.filter (fun v => decide (v ∈ O))) := by
  have a := run.charge nd
  have b := run.decrement cert
  have e := sumOn_mono run.bounded (U₀.filter (fun v => decide (v ∈ O)))
  have : 2 * (h + 1) * D ≤ 2 * (h + 1) * sumOn c (U₀.filter (fun v => decide (v ∈ O))) :=
    Nat.mul_le_mul_left _ (Nat.le_trans b e)
  omega

/-- A true refutation: revealing `B` at its true values forces a decline. -/
def Refutation (P : Panel n) (h : Nat) (x : Point P) (B : List (Vertex n)) : Prop :=
  ∀ y, Agrees B y x → ¬ Safe P h y

theorem sumOn_filter_le (f : Vertex n → Nat) {p q : Vertex n → Bool}
    (imp : ∀ v, q v = true → p v = true) :
    ∀ l : List (Vertex n), sumOn f (l.filter q) ≤ sumOn f (l.filter p)
  | [] => Nat.le_refl _
  | v :: vs => by
    have ih := sumOn_filter_le f imp vs
    by_cases hq : q v = true
    · simp [List.filter_cons, hq, imp v hq, sumOn]; omega
    · by_cases hp : p v = true
      · simp [List.filter_cons, hq, hp, sumOn]; omega
      · simp [List.filter_cons, hq, hp]; exact ih

theorem le_sumOn_of_mem (f : Vertex n → Nat) {v : Vertex n} :
    ∀ {l : List (Vertex n)}, v ∈ l → f v ≤ sumOn f l
  | [], h => (List.not_mem_nil h).elim
  | b :: bs, h => by
    rcases List.mem_cons.mp h with e | e
    · subst e; simp only [sumOn]; omega
    · have := le_sumOn_of_mem f e; simp only [sumOn]; omega

/-- At every state, the pending part of a refutation contains a witness. -/
theorem refutation_witness {P : Panel n} {x : Point P} {U B : List (Vertex n)}
    (c : Vertex n → Nat) (nd : U.Nodup) (ref : Refutation P h x B) :
    ∃ W, BWitness P h x U W ∧ sumOn c W ≤ sumOn c (U.filter (fun v => decide (v ∈ B))) := by
  classical
  let z : Point P := fun v => if v ∈ U ∧ v ∉ B then P.fav v else x v
  have bad : ¬ Safe P h z := ref z (fun v hv => by simp [z, hv])
  obtain ⟨m, dm⟩ := Classical.not_not.mp bad
  let W := U.filter (fun v => decide (v ∈ B ∧ v ∈ m.ends))
  let z' : Point P := fun v => if v ∈ U ∧ v ∉ W then P.fav v else z v
  refine ⟨W, ⟨List.Nodup.sublist List.filter_sublist nd, fun v hv => (List.mem_filter.mp hv).1,
      z', m, ?_, ?_, ?_, ?_⟩, ?_⟩
  · intro v hu; simp [z', z, hu]
  · intro v hu hw; simp [z', hu, hw]
  · apply damaging_of_agrees dm
    intro v hv
    by_cases hu : v ∈ U
    · by_cases hb : v ∈ B
      · have : v ∈ W := List.mem_filter.mpr ⟨hu, by simp [hb, hv]⟩
        simp [z', this]
      · have : v ∉ W := by
          intro hw
          have hh : v ∈ B ∧ v ∈ m.ends := by simpa [W] using (List.mem_filter.mp hw).2
          exact hb hh.1
        simp [z', z, hu, hb, this]
    · simp [z', hu]
  · intro v hv
    have hh : v ∈ B ∧ v ∈ m.ends := by simpa [W] using (List.mem_filter.mp hv).2
    exact hh.2
  · apply sumOn_filter_le
    intro v hv
    simp only [decide_eq_true_eq] at hv ⊢
    exact hv.1

theorem BRun.length {P : Panel n} {x : Point P} {c : Vertex n → Nat} {cheap : Bool}
    {U₀ : List (Vertex n)} (run : BRun P h x c cheap U₀ U r sp D k) : U.length + k = U₀.length := by
  induction run with
  | start => rfl
  | @step U r sp D k W δ v _ wit _ _ hv _ ih =>
    have := List.length_erase_of_mem (wit.pending v hv)
    have pos : 0 < U.length := List.length_pos_of_mem (wit.pending v hv)
    omega

/-- Proposition 10f, refute side: when every witness is cheapest by original
    price, each purchase costs at most the pending price of any true refutation
    `B` (an optimal one gives `R*`), and there are at most `|U₀| ≤ 2 n` purchases. -/
theorem BRun.refute_cost {P : Panel n} {x : Point P} {c : Vertex n → Nat}
    {U₀ B : List (Vertex n)} (nd : U₀.Nodup) (ref : Refutation P h x B)
    (run : BRun P h x c true U₀ U r sp D k) :
    sp ≤ k * sumOn c (U₀.filter (fun v => decide (v ∈ B))) := by
  induction run with
  | start => simp
  | @step U r sp D k W δ v prev wit cheapest _ hv _ ih =>
    have ndU : U.Nodup := List.Nodup.sublist prev.sublist nd
    obtain ⟨WB, witB, costB⟩ := refutation_witness c ndU ref
    have pay : c v ≤ sumOn c W := le_sumOn_of_mem c hv
    have best : sumOn c W ≤ sumOn c WB := cheapest rfl WB witB
    have shrink : sumOn c (U.filter (fun v => decide (v ∈ B))) ≤
        sumOn c (U₀.filter (fun v => decide (v ∈ B))) :=
      sumOn_sublist c (List.Sublist.filter _ prev.sublist)
    rw [Nat.succ_mul]
    omega

/-- Proposition 10f, refute side: when every witness is cheapest by original
    price, each purchase costs at most the pending price of any true refutation
    `B` (an optimal one gives `R*`), and there are at most `|U₀|` purchases. -/
theorem balance_refute {P : Panel n} {x : Point P} {c : Vertex n → Nat}
    {U₀ B : List (Vertex n)} (nd : U₀.Nodup) (ref : Refutation P h x B)
    (run : BRun P h x c true U₀ U r sp D k) :
    sp ≤ k * sumOn c (U₀.filter (fun v => decide (v ∈ B))) ∧ k ≤ U₀.length := by
  have len := run.length
  exact ⟨run.refute_cost nd ref, by omega⟩

theorem length_vertices (n : Nat) : (vertices n).length = 2 * n := by
  simp [vertices, List.length_append, List.length_ofFn]; omega

/-- With all `2 n` vertices initially pending at most, the refute-side ratio is `2 n`. -/
theorem balance_refute_ratio {P : Panel n} {x : Point P} {c : Vertex n → Nat}
    {U₀ B : List (Vertex n)} (nd : U₀.Nodup) (ref : Refutation P h x B)
    (run : BRun P h x c true U₀ U r sp D k) :
    sp ≤ 2 * n * sumOn c (U₀.filter (fun v => decide (v ∈ B))) := by
  have ⟨cost, steps⟩ := balance_refute nd ref run
  have few : U₀.length ≤ 2 * n := by
    rw [← length_vertices n]
    exact length_le_of_nodup_subset nd (fun v _ => mem_vertices v)
  exact Nat.le_trans cost (Nat.mul_le_mul_right _ (Nat.le_trans steps few))

end Prism
