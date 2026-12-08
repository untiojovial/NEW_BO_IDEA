import Rounds

/-! The matching lower bound (Theorem 9) for deterministic exact policies.
    A query tree may adapt to every previous answer and may repeat queries. -/

namespace Prism

private theorem length_of_nodup_subset [DecidableEq A] {xs ys : List A}
    (nd : xs.Nodup) (sub : xs ⊆ ys) : xs.length ≤ ys.length := by
  induction xs generalizing ys with
  | nil => exact Nat.zero_le _
  | cons a xs ih =>
    obtain ⟨fresh, tail⟩ := List.nodup_cons.mp nd
    have ha := sub (List.mem_cons_self ..)
    have smaller : xs ⊆ ys.erase a := by
      intro b hb
      have ne : b ≠ a := fun e => fresh (e ▸ hb)
      exact (List.mem_erase_of_ne ne).mpr (sub (List.mem_cons_of_mem _ hb))
    have hlen := (List.perm_cons_erase ha).length_eq
    have htail := ih tail smaller
    simp only [List.length_cons] at hlen ⊢
    omega

private theorem covers_of_full {xs ys : List (Fin n)} (nd : xs.Nodup)
    (sub : xs ⊆ ys) (full : xs.length = ys.length) : ys ⊆ xs := by
  intro v hv
  apply Classical.byContradiction
  intro missed
  have longer := length_of_nodup_subset (List.nodup_cons.mpr ⟨missed, nd⟩)
    (ys := ys) (fun w hw => (List.mem_cons.mp hw).elim (fun e => e ▸ hv) (fun he => sub he))
  simp only [List.length_cons] at longer
  omega

def activeRows (fit : h + 1 ≤ n) : List (Fin n) :=
  List.ofFn (fun i : Fin (h+1) => i.castLE fit)

private theorem injective_list {f : Fin n → A} (inj : ∀ {i j}, f i = f j → i = j) :
    (List.ofFn f).Nodup := by
  apply List.pairwise_iff_getElem.mpr
  intro i j _ _ lt eq
  simp only [List.getElem_ofFn] at eq
  have same := congrArg Fin.val (inj eq)
  exact (Nat.ne_of_lt lt) same

private theorem active_nodup (fit : h + 1 ≤ n) : (activeRows fit).Nodup :=
  injective_list (fun eq => Fin.ext (congrArg (fun v : Fin n => v.val) eq))

def bothArms (rows : List (Fin n)) : List (Vertex n) :=
  rows.map Vertex.inl ++ rows.map Vertex.inr

private theorem both_nodup {rows : List (Fin n)} (nd : rows.Nodup) : (bothArms rows).Nodup := by
  apply List.pairwise_append.mpr
  refine ⟨List.pairwise_map.mpr (nd.imp (fun ne eq => ne (Vertex.inl.inj eq))),
          List.pairwise_map.mpr (nd.imp (fun ne eq => ne (Vertex.inr.inj eq))), ?_⟩
  intro a ha b hb
  obtain ⟨i, _, rfl⟩ := List.mem_map.mp ha
  obtain ⟨j, _, rfl⟩ := List.mem_map.mp hb
  simp

/-- False is the adverse answer in either arm. A favourable answer in an
    active row sets its loss to 0 on the left or to 1 on the right. -/
def binaryPanel (rows : List (Fin n)) : Panel n where
  Value _ := Bool
  fav _ := true
  edge i j a b := i ∈ rows ∧ j ∈ rows ∧ a = false ∧ b = false
  leftFav _ _ _ _ e := by simp at e
  rightFav _ _ _ _ e := by simp at e

theorem binary_edge_strict (rows : List (Fin n)) (i j : Fin n) (a b : Bool) :
    (binaryPanel rows).edge i j a b ↔
      (if i ∈ rows ∧ a = false then 1 else 0 : Nat) >
      (if j ∈ rows ∧ b = false then 0 else 1 : Nat) := by
  by_cases hi : i ∈ rows <;> by_cases hj : j ∈ rows <;> cases a <;> cases b <;>
    simp [binaryPanel, hi, hj]

/-- Every damaging matching of size h+1 covers *all* active rows on both sides.
    Conversely the adverse answers on those rows admit the diagonal matching. -/
theorem binary_safe_iff (fit : h + 1 ≤ n) (x : Vertex n → Bool) :
    Safe (binaryPanel (activeRows fit)) h x ↔ ∃ v ∈ bothArms (activeRows fit), x v = true := by
  let rows := activeRows fit
  have len : rows.length = h+1 := by simp [rows, activeRows]
  constructor
  · intro good
    apply Classical.byContradiction
    intro no
    have zero (v) (hv : v ∈ bothArms rows) : x v = false := by
      cases eq : x v with
      | false => rfl
      | true => exact False.elim (no ⟨v, hv, eq⟩)
    let m : Matching n h := {
      edges := rows.map (fun i => (i,i))
      size_eq := by simpa using len
      left_unique := by simpa [List.map_map, Function.comp_def] using active_nodup fit
      right_unique := by simpa [List.map_map, Function.comp_def] using active_nodup fit }
    apply good
    refine ⟨m, ?_⟩
    intro pair hp
    obtain ⟨i, hi, rfl⟩ := List.mem_map.mp hp
    exact ⟨hi, hi, zero _ (List.mem_append_left _ (List.mem_map.mpr ⟨i, hi, rfl⟩)),
      zero _ (List.mem_append_right _ (List.mem_map.mpr ⟨i, hi, rfl⟩))⟩
  · rintro ⟨v, hv, bit⟩ ⟨m, bad⟩
    have left : m.edges.map Prod.fst ⊆ rows := by
      intro i hi
      obtain ⟨p, hp, rfl⟩ := List.mem_map.mp hi
      exact (bad p hp).1
    have right : m.edges.map Prod.snd ⊆ rows := by
      intro j hj
      obtain ⟨p, hp, rfl⟩ := List.mem_map.mp hj
      exact (bad p hp).2.1
    rcases List.mem_append.mp hv with hl | hr
    · obtain ⟨i, hi, rfl⟩ := List.mem_map.mp hl
      have all := covers_of_full m.left_unique left (by simp [m.size_eq, len])
      obtain ⟨p, hp, rfl⟩ := List.mem_map.mp (all hi)
      exact Bool.noConfusion (bit.symm.trans (bad p hp).2.2.1)
    · obtain ⟨j, hj, rfl⟩ := List.mem_map.mp hr
      have all := covers_of_full m.right_unique right (by simp [m.size_eq, len])
      obtain ⟨p, hp, rfl⟩ := List.mem_map.mp (all hj)
      exact Bool.noConfusion (bit.symm.trans (bad p hp).2.2.2)

inductive DecisionTree (V : Type) where
  | answer (accept : Bool)
  | ask (v : V) (onFalse onTrue : DecisionTree V)

def DecisionTree.answerOn (x : V → Bool) : DecisionTree V → Bool
  | .answer b => b
  | .ask v a b => if x v then b.answerOn x else a.answerOn x

def DecisionTree.queries (x : V → Bool) : DecisionTree V → List V
  | .answer _ => []
  | .ask v a b => v :: (if x v then b.queries x else a.queries x)

/-- A decision tree cannot distinguish two inputs before its first different answer. -/
private theorem same_answer (t : DecisionTree V) (x : V → Bool)
    (agree : ∀ v ∈ t.queries (fun _ => false), x v = false) :
    t.answerOn x = t.answerOn (fun _ => false) := by
  induction t with
  | answer => rfl
  | ask v a b ia _ =>
    have hv := agree v (by simp [DecisionTree.queries])
    simpa [DecisionTree.answerOn, hv] using
      ia (fun w hw => agree w (by simp [DecisionTree.queries, hw]))

private theorem must_query_next (t : DecisionTree V) (x : V → Bool) (k : Nat)
    (next : k < (t.queries (fun _ => false)).length)
    (agree : ∀ v ∈ (t.queries (fun _ => false)).take k, x v = false) :
    k < (t.queries x).length := by
  induction t generalizing k with
  | answer => simp [DecisionTree.queries] at next
  | ask v a b ia _ =>
    cases k with
    | zero => simp [DecisionTree.queries]
    | succ k =>
      have hv := agree v (by simp [DecisionTree.queries])
      have tail : k < (a.queries (fun _ => false)).length := by
        simpa [DecisionTree.queries] using next
      have ha := ia k tail (fun w hw => agree w (by simp [DecisionTree.queries, hw]))
      simpa [DecisionTree.queries, hv] using ha

def singleBit (v w : Vertex n) : Bool := decide (w = v)

private theorem vertices_nodup (n : Nat) : (vertices n).Nodup := by
  apply List.pairwise_append.mpr
  refine ⟨injective_list (fun e => Vertex.inl.inj e), injective_list (fun e => Vertex.inr.inj e), ?_⟩
  intro a ha b hb
  obtain ⟨i, rfl⟩ := List.mem_ofFn.mp ha
  obtain ⟨j, rfl⟩ := List.mem_ofFn.mp hb
  simp

private theorem singleton_price (v : Vertex n) :
    bill natCosts (fun _ => 1) [v] = 1 := by
  have aux (vs : List (Vertex n)) (unique : vs.Nodup) :
      billOn natCosts (fun _ => 1) [v] vs = if v ∈ vs then 1 else 0 := by
    induction vs with
    | nil => simp [billOn, natCosts]
    | cons w ws ih =>
      have nd := List.nodup_cons.mp unique
      by_cases eq : w = v
      · subst w
        simp only [billOn, ih nd.2]
        simp [natCosts, nd.1]
      · simp only [billOn, ih nd.2]
        simp [natCosts, eq, Ne.symm eq]
  simpa [bill, mem_vertices] using aux (vertices n) (vertices_nodup _)

private theorem zero_unsafe (fit : h+1 ≤ n) :
    ¬ Safe (binaryPanel (activeRows fit)) h (fun _ => false) := by
  simp [binary_safe_iff fit]

private theorem single_optimal (fit : h+1 ≤ n) (v : Vertex n) (hv : v ∈ bothArms (activeRows fit)) :
    Optimal (binaryPanel (activeRows fit)) h (singleBit v) natCosts (fun _ => 1) [v] := by
  constructor
  · intro y eq
    apply (binary_safe_iff fit y).mpr
    exact ⟨v, hv, by simpa [singleBit] using eq v (by simp)⟩
  · intro T cert
    have needed : v ∈ T := by
      apply Classical.byContradiction
      intro miss
      apply zero_unsafe fit
      apply cert
      intro w hw
      have ne : w ≠ v := fun e => miss (e ▸ hw)
      simp [singleBit, ne]
    apply bill_mono
    simpa using needed

/-- For each n ≥ h+1 and every correct deterministic binary query tree, some
    accepted panel has offline optimum 1 and requires at least 2(h+1) queries. -/
theorem theorem9_lower (fit : h+1 ≤ n) (t : DecisionTree (Vertex n))
    (correct : ∀ x, t.answerOn x = true ↔ Safe (binaryPanel (activeRows fit)) h x) :
    ∃ v, t.answerOn (singleBit v) = true ∧
      Optimal (binaryPanel (activeRows fit)) h (singleBit v) natCosts (fun _ => 1) [v] ∧
      bill natCosts (fun _ => 1) [v] = 1 ∧
      2 * (h + 1) ≤ (t.queries (singleBit v)).length := by
  classical
  let A := bothArms (activeRows fit)
  let path := t.queries (fun _ => false)
  let k := 2 * (h+1) - 1
  have lengthA : A.length = 2 * (h+1) := by simp [A, bothArms, activeRows, Nat.two_mul]; omega
  have nd : A.Nodup := both_nodup (active_nodup fit)
  have accepts (v : Vertex n) (hv : v ∈ A) : t.answerOn (singleBit v) = true :=
    (correct _).mpr ((binary_safe_iff fit _).mpr ⟨v, hv, by simp [singleBit]⟩)
  have all : A ⊆ path := by
    intro v hv
    apply Classical.byContradiction
    intro miss
    have eq := same_answer t (singleBit v) (fun w hw => by
      have ne : w ≠ v := fun e => miss (e ▸ hw)
      simp [singleBit, ne])
    exact zero_unsafe fit ((correct _).mp (eq ▸ accepts v hv))
  have full := length_of_nodup_subset nd all
  have short : k < path.length := by dsimp [k]; omega
  have missed : ∃ v ∈ A, v ∉ path.take k := by
    apply Classical.byContradiction
    intro no
    have sub : A ⊆ path.take k := fun v hv =>
      Classical.byContradiction (fun hm => no ⟨v, hv, hm⟩)
    have impossible := length_of_nodup_subset nd sub
    have atMost := List.length_take_le k path
    have tooShort : k < A.length := by dsimp [k]; omega
    omega
  obtain ⟨v, hv, miss⟩ := missed
  have next := must_query_next t (singleBit v) k short (fun w hw => by
    have ne : w ≠ v := fun e => miss (e ▸ hw)
    simp [singleBit, ne])
  refine ⟨v, accepts v hv, single_optimal fit v hv, singleton_price v, ?_⟩
  dsimp [k] at next
  omega

end Prism
