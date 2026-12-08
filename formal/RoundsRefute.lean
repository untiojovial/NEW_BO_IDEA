import Balance

/-! Proposition 10e: buying the whole optimistic certificate is not competitive
    when refuting. With `n = 1`, `h = 0` and margin 0, the transferred row lies
    in `[1, 2]` with price `M` and true value 1, and the local row lies in
    `[0, 1]` with price 1 and true value 0. The cheapest refutation costs 1,
    while every legal first round of the rounds rule costs `M + 1`. -/

namespace Prism

def exLo : Vertex 1 → Int
  | .inl _ => 1
  | .inr _ => 0

def exHi : Vertex 1 → Int
  | .inl _ => 2
  | .inr _ => 1

theorem exBounds : ∀ v, exLo v ≤ exHi v := by
  intro v; cases v <;> simp [exLo, exHi]

def exPanel : Panel 1 := intervalPanel exLo exHi exBounds 0

def exLow : Point exPanel := fun v => ⟨exLo v, Int.le_refl _, exBounds v⟩
def exHigh : Point exPanel := fun v => ⟨exHi v, exBounds v, Int.le_refl _⟩

/-- The true values are the lower endpoints: 1 for the transferred row, 0 for the local one. -/
def exTruth : Point exPanel := exLow

def exPrice (M : Nat) : Vertex 1 → Nat
  | .inl _ => M
  | .inr _ => 1

def exMatching : Matching 1 0 where
  edges := [(0, 0)]
  size_eq := rfl
  left_unique := by simp
  right_unique := by simp

theorem ex_value_le (z : Point exPanel) (v : Vertex 1) : exLo v ≤ (z v).val ∧ (z v).val ≤ exHi v :=
  (z v).property

theorem ex_unsafe (z : Point exPanel)
    (gt : (z (.inr 0)).val < (z (.inl 0)).val) : ¬ Safe exPanel 0 z := by
  intro safe
  apply safe
  refine ⟨exMatching, ?_⟩
  intro p hp
  simp [exMatching] at hp
  subst hp
  show (z (.inl 0)).val - 0 > (z (.inr 0)).val
  omega

theorem ex_safe (z : Point exPanel)
    (le : (z (.inl 0)).val ≤ (z (.inr 0)).val) : Safe exPanel 0 z := by
  rintro ⟨m, bad⟩
  have len := m.size_eq
  match hm : m.edges, len with
  | [p], _ =>
    have e := bad p (by rw [hm]; exact List.mem_singleton_self _)
    have h1 : p.1 = 0 := Subsingleton.elim _ _
    have h2 : p.2 = 0 := Subsingleton.elim _ _
    rw [h1, h2] at e
    change (z (.inl 0)).val - 0 > (z (.inr 0)).val at e
    omega

theorem ex_vertices : vertices 1 = [.inl 0, .inr 0] := rfl

theorem ex_mem_vertices (v : Vertex 1) : v ∈ vertices 1 := mem_vertices v

/-- Every optimistic certificate of the initial state contains both rows. -/
theorem ex_optimistic_both {S : List (Vertex 1)}
    (cert : Optimistic exPanel 0 exTruth (vertices 1) S) : Vertex.inl 0 ∈ S ∧ Vertex.inr 0 ∈ S := by
  classical
  constructor
  · apply Classical.byContradiction
    intro out
    let y : Point exPanel := fun v => if v ∈ S then exPanel.fav v else exHigh v
    have safe := cert y (fun v hv => absurd (ex_mem_vertices v) hv) (fun v hv => by simp [y, hv])
    apply ex_unsafe y _ safe
    have a : (y (.inl 0)).val = 2 := by simp [y, out, exHigh, exHi]
    have b : (y (.inr 0)).val = 1 := by
      by_cases hr : Vertex.inr 0 ∈ S
      · simp [y, hr, exPanel, intervalPanel, exHi]
      · simp [y, hr, exHigh, exHi]
    omega
  · apply Classical.byContradiction
    intro out
    let y : Point exPanel := fun v => if v ∈ S then exPanel.fav v else exLow v
    have safe := cert y (fun v hv => absurd (ex_mem_vertices v) hv) (fun v hv => by simp [y, hv])
    apply ex_unsafe y _ safe
    have a : (y (.inl 0)).val = 1 := by
      by_cases hl : Vertex.inl 0 ∈ S
      · simp [y, hl, exPanel, intervalPanel, exLo]
      · simp [y, hl, exLow, exLo]
    have b : (y (.inr 0)).val = 0 := by simp [y, out, exLow, exLo]
    omega

theorem ex_bill_both {M : Nat} {S : List (Vertex 1)}
    (hl : Vertex.inl 0 ∈ S) (hr : Vertex.inr 0 ∈ S) : bill natCosts (exPrice M) S = M + 1 := by
  simp [bill, ex_vertices, billOn, hl, hr, natCosts, exPrice]

theorem ex_whole_optimistic : Optimistic exPanel 0 exTruth (vertices 1) (vertices 1) := by
  intro y _ fav
  apply ex_safe
  have a := fav (.inl 0) (ex_mem_vertices _)
  have b := fav (.inr 0) (ex_mem_vertices _)
  rw [a, b]
  simp [exPanel, intervalPanel, exLo, exHi]

/-- Proposition 10e. The single local row is a refutation of price 1, no
    refutation is cheaper, a legal first round exists, and every legal first
    round of the rounds rule costs `M + 1`. -/
theorem prop10e (M : Nat) :
    Refutation exPanel 0 exTruth [.inr 0] ∧
    bill natCosts (exPrice M) [.inr 0] = 1 ∧
    (∀ B, Refutation exPanel 0 exTruth B → 1 ≤ bill natCosts (exPrice M) B) ∧
    (∃ S, Round exPanel 0 exTruth natCosts (exPrice M) (vertices 1) S) ∧
    ∀ S, Round exPanel 0 exTruth natCosts (exPrice M) (vertices 1) S →
      bill natCosts (exPrice M) S = M + 1 := by
  classical
  refine ⟨?_, ?_, ?_, ?_, ?_⟩
  · intro y agree
    apply ex_unsafe
    have r := agree (.inr 0) (List.mem_singleton_self _)
    have l := (ex_value_le y (.inl 0)).1
    rw [r]
    simp [exTruth, exLow, exLo] at l ⊢
    omega
  · simp [bill, ex_vertices, billOn, natCosts, exPrice]
  · intro B ref
    by_cases hr : Vertex.inr 0 ∈ B
    · have : bill natCosts (exPrice M) B =
          (if Vertex.inl 0 ∈ B then M else 0) + 1 := by
        simp [bill, ex_vertices, billOn, hr, natCosts, exPrice]
      omega
    · exfalso
      let y : Point exPanel := fun v => if v ∈ B then exTruth v else exPanel.fav v
      apply ref y (fun v hv => by simp [y, hv])
      apply ex_safe
      have a : (y (.inl 0)).val = 1 := by
        by_cases hl : Vertex.inl 0 ∈ B
        · simp [y, hl, exTruth, exLow, exLo]
        · simp [y, hl, exPanel, intervalPanel, exLo]
      have b : (y (.inr 0)).val = 1 := by simp [y, hr, exPanel, intervalPanel, exHi]
      omega
  · refine ⟨vertices 1, ⟨?_, List.Sublist.refl _, ex_whole_optimistic, ?_⟩⟩
    · intro all
      apply ex_unsafe exTruth _ (all exTruth (fun _ _ => rfl))
      simp [exTruth, exLow, exLo]
    · intro T _ ok
      have ⟨hl, hr⟩ := ex_optimistic_both ok
      have e1 := ex_bill_both (M := M) hl hr
      have e2 := ex_bill_both (M := M) (S := vertices 1) (by simp [ex_vertices]) (by simp [ex_vertices])
      show bill natCosts (exPrice M) (vertices 1) ≤ bill natCosts (exPrice M) T
      omega
  · intro S r
    have ⟨hl, hr⟩ := ex_optimistic_both r.cert
    exact ex_bill_both hl hr

end Prism
