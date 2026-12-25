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
