use super::{NONE, Schelling};
#[cfg(test)]
use crate::Model;

/// Adapter for comparing external schedulers using identical model operations.
pub struct ScheduledTown {
    town: Schelling,
    pending: usize,
}
impl ScheduledTown {
    pub fn new(town: Schelling) -> Self {
        Self { town, pending: 0 }
    }
    pub fn town(&self) -> &Schelling {
        &self.town
    }
    pub fn population(&self) -> usize {
        self.town.positions.len()
    }
    pub fn begin(&mut self) {
        assert_eq!(self.pending, 0);
        self.town.prepare();
        self.pending = self.population();
        // Valid cell IDs and NONE never equal the unscheduled sentinel.
        self.town.proposals.fill(NONE - 1);
    }
    pub fn activate(&mut self, id: usize) {
        assert_eq!(self.town.proposals[id], NONE - 1, "duplicate activation");
        let mut proposal = [NONE];
        self.town.propose(id, &mut proposal);
        self.town.proposals[id] = proposal[0];
        self.pending -= 1;
    }
    pub fn finish(&mut self) {
        assert_eq!(self.pending, 0, "missing activation");
        self.town.resolve();
        self.town.apply();
    }
}
#[cfg(test)]
#[test]
fn activation_order_does_not_change_state() {
    let mut native = Schelling::new(11, 9, 80, 45, 17).unwrap();
    let mut adapter = ScheduledTown::new(native.clone());
    for _ in 0..100 {
        native.step();
        adapter.begin();
        for id in (0..adapter.population()).rev() {
            adapter.activate(id);
        }
        adapter.finish();
        assert_eq!(native.positions, adapter.town().positions);
        assert_eq!(native.snapshot(), adapter.town().snapshot());
    }
}

#[cfg(test)]
#[test]
#[should_panic(expected = "duplicate activation")]
fn scheduler_detects_duplicate_activation() {
    let mut adapter = ScheduledTown::new(Schelling::new(4, 4, 80, 40, 17).unwrap());
    adapter.begin();
    adapter.activate(0);
    adapter.activate(0);
}

#[cfg(test)]
#[test]
#[should_panic(expected = "missing activation")]
fn scheduler_detects_missing_activation() {
    let mut adapter = ScheduledTown::new(Schelling::new(4, 4, 80, 40, 17).unwrap());
    adapter.begin();
    adapter.finish();
}
