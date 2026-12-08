import Std

/-! Competitive certification on a rectangular panel (Theorem 10c).
    Only the Lean standard library is needed. -/

namespace Prism

inductive Vertex (n : Nat) where
  | inl (row : Fin n)
  | inr (col : Fin n)
  deriving DecidableEq

/-- Each coordinate type can be the subtype of values in its own closed interval.
    A harmful edge depends only on its endpoints. At the favourable endpoint
    harm is hardest to produce (low on the left, high on the right). -/
structure Panel (n : Nat) where
  Value : Vertex n → Type
  fav : (v : Vertex n) → Value v
  edge : (i j : Fin n) → Value (.inl i) → Value (.inr j) → Prop
  leftFav : ∀ i j a b, edge i j (fav (.inl i)) b → edge i j a b
  rightFav : ∀ i j a b, edge i j a (fav (.inr j)) → edge i j a b

abbrev Point (P : Panel n) := (v : Vertex n) → P.Value v

structure Matching (n h : Nat) where
  edges : List (Fin n × Fin n)
  size_eq : edges.length = h + 1
  left_unique : (edges.map Prod.fst).Nodup
  right_unique : (edges.map Prod.snd).Nodup

def Matching.ends (m : Matching n h) : List (Vertex n) :=
  m.edges.map (fun p => .inl p.1) ++ m.edges.map (fun p => .inr p.2)

theorem Matching.ends_length (m : Matching n h) : m.ends.length = 2 * (h + 1) := by
  simp [Matching.ends, m.size_eq, Nat.two_mul]

def Damaging (P : Panel n) (m : Matching n h) (z : Point P) : Prop :=
  ∀ p ∈ m.edges, P.edge p.1 p.2 (z (.inl p.1)) (z (.inr p.2))

def Safe (P : Panel n) (h : Nat) (z : Point P) : Prop :=
  ¬ ∃ m : Matching n h, Damaging P m z

def Agrees {P : Panel n} (S : List (Vertex n)) (x y : Point P) : Prop := ∀ v ∈ S, x v = y v

theorem damaging_of_agrees {P : Panel n} {m : Matching n h} {z y : Point P}
    (bad : Damaging P m z) (same : Agrees m.ends y z) : Damaging P m y := by
  intro p hp
  have hl : Vertex.inl p.1 ∈ m.ends := List.mem_append_left _ (List.mem_map.mpr ⟨p, hp, rfl⟩)
  have hr : Vertex.inr p.2 ∈ m.ends := List.mem_append_right _ (List.mem_map.mpr ⟨p, hp, rfl⟩)
  rw [same _ hl, same _ hr]
  exact bad p hp

theorem favourable_preserves_safe {P : Panel n} {x y : Point P} (good : Safe P h x)
    (change : ∀ v, y v = x v ∨ y v = P.fav v) : Safe P h y := by
  rintro ⟨m, bad⟩
  apply good
  refine ⟨m, ?_⟩
  intro p hp
  have e := bad p hp
  have e' : P.edge p.1 p.2 (x (.inl p.1)) (y (.inr p.2)) := by
    rcases change (.inl p.1) with eq | fav
    · rwa [eq] at e
    · rw [fav] at e
      exact P.leftFav _ _ _ _ e
  rcases change (.inr p.2) with eq | fav
  · rwa [eq] at e'
  · rw [fav] at e'
    exact P.rightFav _ _ _ _ e'

/-- The order and addition laws used by the proof. This avoids discretizing
    nonnegative prices or dividing by a possibly zero optimum. -/
structure Costs (C : Type) where
  zero : C
  add : C → C → C
  le : C → C → Prop
  refl : ∀ a, le a a
  trans : ∀ {a b c}, le a b → le b c → le a c
  total : ∀ a b, le a b ∨ le b a
  nonneg : ∀ a, le zero a
  zero_add : ∀ a, add zero a = a
  add_mono : ∀ {a b c d}, le a b → le c d → le (add a c) (add b d)

def Costs.units (k : Costs C) (a : C) : Nat → C
  | 0 => k.zero
  | t + 1 => k.add a (k.units a t)

theorem Costs.units_mono (k : Costs C) (a : C) {i j : Nat} (h : i ≤ j) :
    k.le (k.units a i) (k.units a j) := by
  induction h with
  | refl => exact k.refl _
  | step h ih =>
    apply k.trans ih
    simpa [Costs.units, k.zero_add] using k.add_mono (k.nonneg a) (k.refl (k.units a _))

def vertices (n : Nat) : List (Vertex n) :=
  List.ofFn (fun i : Fin n => Vertex.inl i) ++ List.ofFn (fun j : Fin n => Vertex.inr j)

/-- Charge each coordinate in the panel once if it belongs to the query. -/
def billOn (k : Costs C) (price : Vertex n → C) (S : List (Vertex n)) :
    List (Vertex n) → C
  | [] => k.zero
  | v :: vs => k.add (if v ∈ S then price v else k.zero) (billOn k price S vs)

def bill (k : Costs C) (price : Vertex n → C) (S : List (Vertex n)) : C :=
  billOn k price S (vertices n)

theorem bill_mono (k : Costs C) (price : Vertex n → C)
    {A B : List (Vertex n)} (sub : A ⊆ B) : k.le (bill k price A) (bill k price B) := by
  unfold bill
  induction vertices n with
  | nil => exact k.refl _
  | cons v vs ih =>
    apply k.add_mono _ ih
    by_cases ha : v ∈ A
    · simp [ha, sub ha, k.refl]
    · simp only [ha, if_false]
      exact k.nonneg _

/-- U is the list of still unqueried vertices. -/
def Compatible {P : Panel n} (U : List (Vertex n)) (y x : Point P) : Prop := ∀ v, v ∉ U → y v = x v

def Offline (P : Panel n) (h : Nat) (x : Point P) (O : List (Vertex n)) : Prop :=
  ∀ y, Agrees O y x → Safe P h y

def Optimistic (P : Panel n) (h : Nat) (x : Point P) (U S : List (Vertex n)) : Prop :=
  ∀ y, Compatible U y x → Agrees S y P.fav → Safe P h y

def restrictTo (U O : List (Vertex n)) := U.filter (fun v => decide (v ∈ O))

def remaining (U S : List (Vertex n)) := U.filter (fun v => decide (v ∉ S))

theorem offline_remaining {P : Panel n} {x : Point P} {O : List (Vertex n)}
    (cert : Offline P h x O) (U : List (Vertex n)) :
    Optimistic P h x U (restrictTo U O) := by
  intro y past fav
  let z : Point P := fun v => if v ∈ O then x v else y v
  have good : Safe P h z := cert z (fun v hv => by simp [z, hv])
  apply favourable_preserves_safe good
  intro v
  by_cases ho : v ∈ O
  · by_cases hu : v ∈ U
    · exact Or.inr (fav v (by simp [restrictTo, hu, ho]))
    · exact Or.inl (by simpa [z, ho] using past v hu)
  · exact Or.inl (by simp [z, ho])

/-- Legal whole-certificate purchase with unlimited credit. The minimum may
    have arbitrary ties. Undecided means that stopping with acceptance is unsound. -/
structure Round (P : Panel n) (h : Nat) (x : Point P) (k : Costs C)
    (price : Vertex n → C) (U S : List (Vertex n)) : Prop where
  undecided : ¬ ∀ y, Compatible U y x → Safe P h y
  fresh : S.Sublist U
  cert : Optimistic P h x U S
  cheapest : ∀ T, T.Sublist U → Optimistic P h x U T → k.le (bill k price S) (bill k price T)

theorem Round.cost_le {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    {U S O : List (Vertex n)} (r : Round P h x k p U S) (cert : Offline P h x O) :
    k.le (bill k p S) (bill k p O) := by
  apply k.trans (r.cheapest (restrictTo U O) List.filter_sublist (offline_remaining cert U))
  apply bill_mono
  intro v hv
  simpa [restrictTo] using (List.mem_filter.mp hv).2

theorem Round.hits {P : Panel n} {x z : Point P} {k : Costs C} {p : Vertex n → C}
    {U S : List (Vertex n)} {m : Matching n h} (r : Round P h x k p U S)
    (past : Compatible U z x) (bad : Damaging P m z) : ∃ v ∈ m.ends, v ∈ S := by
  classical
  apply Classical.byContradiction
  intro noHit
  have disjoint : ∀ v ∈ m.ends, v ∉ S := fun v hv hs => noHit ⟨v, hv, hs⟩
  let y : Point P := fun v => if v ∈ S then P.fav v else z v
  have good := r.cert y (fun v hu => by
    have hs : v ∉ S := fun hv => hu (r.fresh.subset hv)
    simpa [y, hs] using past v hu) (fun v hs => by simp [y, hs])
  apply good
  exact ⟨m, damaging_of_agrees bad (fun v hv => by simp [y, disjoint v hv])⟩

/-- A nonempty prefix of the audit. The final index is the pending list just
    before its last purchase, not the state after the last purchase. -/
inductive Trace (P : Panel n) (h : Nat) (x : Point P) (k : Costs C) (p : Vertex n → C) :
    List (Vertex n) → List (List (Vertex n)) → List (Vertex n) → Prop
  | last (r : Round P h x k p U S) : Trace P h x k p U [S] U
  | step (r : Round P h x k p U S) (tail : Trace P h x k p (remaining U S) bs F) :
      Trace P h x k p U (S :: bs) F

theorem Trace.last_subset {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (t : Trace P h x k p U bs F) : F ⊆ U := by
  induction t with
  | last => exact fun _ hv => hv
  | step _ _ ih => exact fun _ hv => (List.mem_filter.mp (ih hv)).1

theorem Trace.last_bad {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (t : Trace P h x k p U bs F) :
    ∃ (z : Point P) (m : Matching n h), Compatible F z x ∧ Damaging P m z := by
  induction t with
  | step _ _ ih => exact ih
  | last r =>
    apply Classical.byContradiction
    intro no
    apply r.undecided
    intro z past
    rintro ⟨m, bad⟩
    exact no ⟨z, m, past, bad⟩

private theorem restrict_remaining (W U S : List (Vertex n)) :
    restrictTo W (remaining U S) = remaining (restrictTo W U) S := by
  unfold restrictTo remaining
  rw [List.filter_filter]
  apply List.filter_congr
  intro v _
  by_cases hu : v ∈ U <;> by_cases hs : v ∈ S <;> simp [hu, hs]

private theorem drops_witness {W U S : List (Vertex n)} (sub : S ⊆ U)
    (hit : ∃ v ∈ W, v ∈ S) :
    (restrictTo W (remaining U S)).length < (restrictTo W U).length := by
  rw [restrict_remaining]
  apply List.length_filter_lt_length_iff_exists.mpr
  obtain ⟨v, hw, hs⟩ := hit
  exact ⟨v, by simp [restrictTo, hw, sub hs], by simp [hs]⟩

theorem Trace.count_with_witness {P : Panel n} {x : Point P} {k : Costs C}
    {p : Vertex n → C} (t : Trace P h x k p U bs F) {m : Matching n h} {z : Point P}
    (past : Compatible F z x) (bad : Damaging P m z) :
    bs.length ≤ (restrictTo m.ends U).length := by
  induction t with
  | last r =>
    have lt := drops_witness r.fresh.subset (r.hits past bad)
    simp only [List.length_cons, List.length_nil]
    omega
  | step r tail ih =>
    have current : Compatible _ z x := fun v hv =>
      past v (fun hf => hv (List.mem_filter.mp (tail.last_subset hf)).1)
    have lt := drops_witness r.fresh.subset (r.hits current bad)
    have rest := ih past
    simp only [List.length_cons]
    omega

def spent (k : Costs C) (p : Vertex n → C) : List (List (Vertex n)) → C
  | [] => k.zero
  | S :: bs => k.add (bill k p S) (spent k p bs)

theorem Trace.spent_le {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (t : Trace P h x k p U bs F) (cert : Offline P h x O) :
    k.le (spent k p bs) (k.units (bill k p O) bs.length) := by
  induction t with
  | last r => exact k.add_mono (r.cost_le cert) (k.refl _)
  | step r _ ih => exact k.add_mono (r.cost_le cert) ih

/-- The upper bound holds for every finite prefix, including ties and free
    queries, relative to every true certificate (hence also a cheapest one). -/
theorem rounds_competitive {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    {U bs F O} (t : Trace P h x k p U bs F) (cert : Offline P h x O) :
    bs.length ≤ 2 * (h + 1) ∧ k.le (spent k p bs) (k.units (bill k p O) (2 * (h + 1))) := by
  obtain ⟨z, m, past, bad⟩ := t.last_bad
  have count := t.count_with_witness past bad
  have bound : bs.length ≤ 2 * (h + 1) :=
    m.ends_length ▸ Nat.le_trans count (List.length_filter_le _ _)
  exact ⟨bound, k.trans (t.spent_le cert) (k.units_mono _ bound)⟩

private def subsets (xs : List V) : List (List V) :=
  xs.foldr (fun v acc => acc ++ acc.map (v :: ·)) [[]]

private theorem mem_subsets {T U : List V} : T ∈ subsets U ↔ T.Sublist U := by
  induction U generalizing T with
  | nil => simp [subsets]
  | cons v vs ih =>
    change T ∈ subsets vs ++ (subsets vs).map (v :: ·) ↔ _
    rw [List.mem_append, List.mem_map, List.sublist_cons_iff, ih]
    constructor
    · rintro (a | ⟨q, hq, rfl⟩)
      · exact Or.inl a
      · exact Or.inr ⟨q, rfl, ih.mp hq⟩
    · rintro (a | ⟨q, rfl, hq⟩)
      · exact Or.inl a
      · exact Or.inr ⟨q, ih.mpr hq, rfl⟩

private theorem list_minimum (k : Costs C) (cost : A → C) (xs : List A) (hn : xs ≠ []) :
    ∃ b ∈ xs, ∀ a ∈ xs, k.le (cost b) (cost a) := by
  induction xs with
  | nil => contradiction
  | cons x xs ih =>
    by_cases empty : xs = []
    · subst xs
      exact ⟨x, by simp, by simp [k.refl]⟩
    obtain ⟨b, hb, min⟩ := ih empty
    rcases k.total (cost x) (cost b) with h | h
    · refine ⟨x, by simp, ?_⟩
      intro a ha
      rcases List.mem_cons.mp ha with rfl | ha
      · exact k.refl _
      · exact k.trans h (min a ha)
    · refine ⟨b, List.mem_cons_of_mem _ hb, ?_⟩
      intro a ha
      rcases List.mem_cons.mp ha with rfl | ha
      · exact h
      · exact min a ha

theorem exists_round {P : Panel n} {x : Point P} (k : Costs C) (p : Vertex n → C)
    (cert : Offline P h x O) (U) (pending : ¬ ∀ y, Compatible U y x → Safe P h y) :
    ∃ S, Round P h x k p U S := by
  classical
  let opts := (subsets U).filter (fun T => decide (Optimistic P h x U T))
  have mem (T) : T ∈ opts ↔ T.Sublist U ∧ Optimistic P h x U T := by
    simp [opts, mem_subsets]
  have present := (mem (restrictTo U O)).mpr ⟨List.filter_sublist, offline_remaining cert U⟩
  have hn : opts ≠ [] := fun he => by simp [he] at present
  obtain ⟨b, hb, min⟩ := list_minimum k (bill k p) opts hn
  exact ⟨b, pending, ((mem b).mp hb).1, ((mem b).mp hb).2,
         fun T sub ok => min T ((mem T).mpr ⟨sub, ok⟩)⟩

/-- Ties can be resolved deterministically from the public history.
    This selector is a mathematical function even for noncomputable exact prices. -/
private noncomputable def pick (eligible : A → Prop) : Option A := by
  classical
  exact if ex : ∃ a, eligible a then some (Classical.choose ex) else none

noncomputable def nextBatch (P : Panel n) (h : Nat) (x : Point P) (k : Costs C)
    (p : Vertex n → C) (U : List (Vertex n)) :=
  pick (Round P h x k p U)

theorem nextBatch_uses_only_history {P : Panel n} (h : Nat) (k : Costs C) (p : Vertex n → C)
    {x x' : Point P} (hist : Compatible U x x') :
    nextBatch P h x k p U = nextBatch P h x' k p U := by
  apply congrArg pick
  funext S
  apply propext
  have compat (y : Point P) : Compatible U y x ↔ Compatible U y x' :=
    ⟨fun a v hv => (a v hv).trans (hist v hv), fun a v hv => (a v hv).trans (hist v hv).symm⟩
  have opt (T) : Optimistic P h x U T ↔ Optimistic P h x' U T :=
    ⟨fun a y c => a y ((compat y).mpr c), fun a y c => a y ((compat y).mp c)⟩
  constructor
  · intro r
    exact ⟨fun done => r.undecided (fun y c => done y ((compat y).mp c)), r.fresh,
      (opt S).mp r.cert, fun T sub c => r.cheapest T sub ((opt T).mpr c)⟩
  · intro r
    exact ⟨fun done => r.undecided (fun y c => done y ((compat y).mpr c)), r.fresh,
      (opt S).mpr r.cert, fun T sub c => r.cheapest T sub ((opt T).mp c)⟩

theorem nextBatch_legal {P : Panel n} {x : Point P} (k : Costs C) (p : Vertex n → C)
    (cert : Offline P h x O) (U) (undecided : ¬ ∀ y, Compatible U y x → Safe P h y) :
    ∃ S, nextBatch P h x k p U = some S ∧ Round P h x k p U S := by
  classical
  have ex := exists_round k p cert U undecided
  exact ⟨Classical.choose ex, by simp [nextBatch, pick, ex], Classical.choose_spec ex⟩

/-- An accepted run also covers immediate authorization with no purchases. -/
inductive Audit (P : Panel n) (h : Nat) (x : Point P) (k : Costs C) (p : Vertex n → C) :
    List (Vertex n) → List (List (Vertex n)) → Prop
  | accept (done : ∀ y, Compatible U y x → Safe P h y) : Audit P h x k p U []
  | buy (r : Round P h x k p U S) (tail : Audit P h x k p (remaining U S) bs) :
      Audit P h x k p U (S :: bs)

theorem Round.progress {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (r : Round P h x k p U S) : (remaining U S).length < U.length := by
  cases S with
  | nil =>
    exact False.elim (r.undecided (fun y past => r.cert y past (by simp [Agrees])))
  | cons v vs =>
    have hv : v ∈ U := r.fresh.subset (List.mem_cons_self ..)
    exact List.length_filter_lt_length_iff_exists.mpr ⟨v, hv, by simp⟩

theorem can_finish {P : Panel n} {x : Point P} (k : Costs C) (p : Vertex n → C)
    (cert : Offline P h x O) (U) : ∃ bs, Audit P h x k p U bs := by
  classical
  by_cases done : ∀ y, Compatible U y x → Safe P h y
  · exact ⟨[], .accept done⟩
  · obtain ⟨S, r⟩ := exists_round k p cert U done
    have smaller := r.progress
    obtain ⟨bs, a⟩ := can_finish k p cert (remaining U S)
    exact ⟨S :: bs, .buy r a⟩
termination_by U.length

private theorem Audit.empty_or_trace {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (a : Audit P h x k p U bs) : bs = [] ∨ ∃ F, Trace P h x k p U bs F := by
  induction a with
  | accept => exact Or.inl rfl
  | buy r _ ih =>
    rcases ih with rfl | ⟨F, t⟩
    · exact Or.inr ⟨_, .last r⟩
    · exact Or.inr ⟨F, .step r t⟩

theorem audit_competitive {P : Panel n} {x : Point P} {k : Costs C} {p : Vertex n → C}
    (a : Audit P h x k p U bs) (cert : Offline P h x O) :
    bs.length ≤ 2 * (h + 1) ∧ k.le (spent k p bs) (k.units (bill k p O) (2 * (h + 1))) := by
  rcases a.empty_or_trace with rfl | ⟨F, t⟩
  · exact ⟨Nat.zero_le _, k.nonneg _⟩
  · exact rounds_competitive t cert

theorem mem_vertices (v : Vertex n) : v ∈ vertices n := by
  cases v with
  | inl i => exact List.mem_append_left _ (List.mem_ofFn.mpr ⟨i, rfl⟩)
  | inr j => exact List.mem_append_right _ (List.mem_ofFn.mpr ⟨j, rfl⟩)

def Optimal (P : Panel n) (h : Nat) (x : Point P) (k : Costs C) (p : Vertex n → C)
    (O : List (Vertex n)) : Prop :=
  Offline P h x O ∧ ∀ T, Offline P h x T → k.le (bill k p O) (bill k p T)

theorem exists_optimal {P : Panel n} {x : Point P} (good : Safe P h x)
    (k : Costs C) (p : Vertex n → C) : ∃ O, Optimal P h x k p O := by
  classical
  let U := vertices n
  let opts := (subsets U).filter (fun T => decide (Offline P h x T))
  have mem (T) : T ∈ opts ↔ T.Sublist U ∧ Offline P h x T := by simp [opts, mem_subsets]
  have present : U ∈ opts := (mem U).mpr ⟨.refl _, fun y eq => by
    have same : y = x := funext (fun v => eq v (mem_vertices v))
    simpa [same] using good⟩
  have hn : opts ≠ [] := fun he => by simp [he] at present
  obtain ⟨O, ho, min⟩ := list_minimum k (bill k p) opts hn
  refine ⟨O, ((mem O).mp ho).2, ?_⟩
  intro T ok
  have residual : Offline P h x (restrictTo U T) := fun y eq =>
    ok y (fun v hv => eq v (by simp [restrictTo, U, mem_vertices, hv]))
  apply k.trans (min _ ((mem _).mpr ⟨List.filter_sublist, residual⟩))
  apply bill_mono
  intro v hv
  simpa [restrictTo] using (List.mem_filter.mp hv).2

/-- Starting with the whole panel unseen, a cheapest offline certificate exists,
    the audit can finish, and all its legal accepting traces obey the bound. -/
theorem theorem10c_upper {P : Panel n} {x : Point P} (good : Safe P h x)
    (k : Costs C) (p : Vertex n → C) :
    ∃ O, Optimal P h x k p O ∧ (∃ bs, Audit P h x k p (vertices n) bs) ∧
      ∀ bs, Audit P h x k p (vertices n) bs →
        bs.length ≤ 2 * (h + 1) ∧ k.le (spent k p bs) (k.units (bill k p O) (2 * (h + 1))) := by
  obtain ⟨O, opt⟩ := exists_optimal good k p
  exact ⟨O, opt, can_finish k p opt.1 _, fun _ a => audit_competitive a opt.1⟩

def natCosts : Costs Nat where
  zero := 0
  add := (· + ·)
  le := (· ≤ ·)
  refl := Nat.le_refl
  trans := Nat.le_trans
  total := Nat.le_total
  nonneg := Nat.zero_le
  zero_add := Nat.zero_add
  add_mono := Nat.add_le_add

theorem nat_units (a t : Nat) : natCosts.units a t = t * a := by
  induction t with
  | zero => simp [Costs.units, natCosts]
  | succ t ih => simpa [Costs.units, natCosts, Nat.succ_mul, Nat.add_comm] using congrArg (a + ·) ih

/-- A concrete instance using closed signed integer intervals and strict harm. -/
def intervalPanel (lo hi : Vertex n → Int) (bounds : ∀ v, lo v ≤ hi v) (margin : Int) : Panel n where
  Value v := {a : Int // lo v ≤ a ∧ a ≤ hi v}
  fav
    | .inl i => ⟨lo (.inl i), Int.le_refl _, bounds _⟩
    | .inr j => ⟨hi (.inr j), bounds _, Int.le_refl _⟩
  edge _ _ a b := a.val - margin > b.val
  leftFav _ _ a _ he := by have := a.property.1; dsimp at he ⊢; omega
  rightFav _ _ _ b he := by have := b.property.2; dsimp at he ⊢; omega

end Prism
