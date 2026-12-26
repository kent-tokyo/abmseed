import Abmseed

/-! Prints the axioms each main theorem depends on. CI fails if any axiom other than
`propext`, `Classical.choice` and `Quot.sound` (for example `sorryAx`) appears. -/

#print axioms Abmseed.Exchange.total_conserved
#print axioms Abmseed.Exchange.lower_bound
#print axioms Abmseed.Schelling.unhappy_iff_ratio
#print axioms Abmseed.Schelling.isolated_satisfied
#print axioms Abmseed.Schelling.equal_ratio_satisfied
#print axioms Abmseed.Schelling.count_applyMoves
#print axioms Abmseed.Schelling.winner_unique
#print axioms Abmseed.Schelling.resolve_spec
#print axioms Abmseed.Schelling.winner_single_target
#print axioms Abmseed.Market.inventory_conserved
#print axioms Abmseed.Price.posted_bounds
#print axioms Abmseed.Price.bargain_bounds
#print axioms Abmseed.Price.bargain_none_iff
#print axioms Abmseed.Price.bargain_antitone
#print axioms Abmseed.Price.markdown_bounds
#print axioms Abmseed.Price.markdown_stops_at_reference
#print axioms Abmseed.Price.raise_bounds
#print axioms Abmseed.Voter.ones_martingale
#print axioms Abmseed.Voter.consensus_absorbing
#print axioms Abmseed.Sample.accept_iff
#print axioms Abmseed.Sample.result_lt
#print axioms Abmseed.Sample.uniform
#print axioms Abmseed.Sample.uniform_window
#print axioms Abmseed.Finance.discount_lt_one
#print axioms Abmseed.Finance.interest_le_annuity
#print axioms Abmseed.Finance.Loan.covers_new
#print axioms Abmseed.Finance.Loan.pay_balance
#print axioms Abmseed.Finance.Loan.covers_pay
#print axioms Abmseed.Finance.Loan.due_eq_paid
#print axioms Abmseed.Finance.Loan.repaid_after_term
#print axioms Abmseed.Finance.loan_within_limits
#print axioms Abmseed.Traffic.speed_le_gap
#print axioms Abmseed.Traffic.speed_le_max
#print axioms Abmseed.Traffic.total_gap
#print axioms Abmseed.Traffic.positions_follow
#print axioms Abmseed.Lattice.resolve_range
#print axioms Abmseed.Lattice.neighbors_range
#print axioms Abmseed.Lattice.neighbors_nodup
#print axioms Abmseed.Lattice.neighbors_symm
#print axioms Abmseed.Lattice.unstep_step
