import Sharpness
import Balance
import RoundsRefute
import QuotientMetric
import ParallelBalance

/-! Axiom audit for BIFROST-BO (`NEW_BO_IDEA/formal`):
    Reject any proof that uses `sorry` or non-standard axioms across both the base PRISM
    theorems and the new Quotient-Metric, Bias-Cancellation, Cap-Blindness, and Parallel
    Learning-Augmented `p-Balance` theorems. -/

/-- info: 'Prism.theorem10c_upper' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.theorem10c_upper

/-- info: 'Prism.theorem9_lower' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.theorem9_lower

/-- info: 'Prism.balance_authorize' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.balance_authorize

/-- info: 'Prism.balance_refute_ratio' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.balance_refute_ratio

/-- info: 'Prism.prop10e' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.prop10e

/-- info: 'Prism.quotient_triangle_certificate' depends on axioms: [propext, Quot.sound] -/
#guard_msgs in
#print axioms Prism.quotient_triangle_certificate

/-- info: 'Prism.quotient_bound_sharp' does not depend on any axioms -/
#guard_msgs in
#print axioms Prism.quotient_bound_sharp

/-- info: 'Prism.gtf_bias_cancellation' depends on axioms: [propext, Quot.sound] -/
#guard_msgs in
#print axioms Prism.gtf_bias_cancellation

/-- info: 'Prism.cap_ceiling_blindness' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.cap_ceiling_blindness

/-- info: 'Prism.optimistic_batch_witness' depends on axioms: [propext] -/
#guard_msgs in
#print axioms Prism.optimistic_batch_witness

/-- info: 'Prism.p_balance_authorize' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.p_balance_authorize

/-- info: 'Prism.p_balance_refute_ratio' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.p_balance_refute_ratio

/-- info: 'Prism.p_balance_wave_bound' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Prism.p_balance_wave_bound
