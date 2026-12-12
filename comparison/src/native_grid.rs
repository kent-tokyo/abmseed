//! Schelling rules implemented with krABMaga's own dense grid and scheduler.
use crate::draw_fixture::StepDraws;
use abmseed::{draw, sample};
use abmseed_models::{Model, Schelling, Stats};
use krabmaga::engine::{
    agent::Agent,
    fields::{dense_number_grid_2d::DenseNumberGrid2D, field::Field},
    location::Int2D,
    schedule::Schedule,
    state::State,
};
use std::{any::Any, cmp::Reverse};

struct Town {
    side: i32,
    threshold: u32,
    seed: u64,
    grid: DenseNumberGrid2D<u8>,
    positions: Vec<u32>,
    groups: Vec<u8>,
    vacant: Vec<u32>,
    winners: Vec<Option<usize>>,
    tick: u64,
    moves: u32,
    recorded: Option<StepDraws>,
}

impl Town {
    fn new(side: u32, cells: &[u8], seed: u64, threshold: u8) -> Self {
        let mut town = Self {
            side: side as i32,
            seed,
            threshold: u32::from(threshold),
            grid: DenseNumberGrid2D::new(side as i32, side as i32),
            positions: Vec::new(),
            groups: Vec::new(),
            vacant: Vec::new(),
            winners: vec![None; cells.len()],
            tick: 0,
            moves: 0,
            recorded: None,
        };
        for (cell, &group) in cells.iter().enumerate().filter(|&(_, &g)| g != 0) {
            town.positions.push(cell as u32);
            town.groups.push(group);
            town.grid
                .set_value_location(group, &town.point(cell as u32));
        }
        town.grid.lazy_update();
        town
    }
    fn point(&self, cell: u32) -> Int2D {
        Int2D {
            x: cell as i32 % self.side,
            y: cell as i32 / self.side,
        }
    }
    fn neighborhood(&self, cell: u32, group: u8) -> (u32, u32) {
        let p = self.point(cell);
        let (mut same, mut occupied) = (0, 0);
        for dy in -1..=1 {
            for dx in -1..=1 {
                if dx == 0 && dy == 0 {
                    continue;
                }
                let neighbor = Int2D {
                    x: (p.x + dx).rem_euclid(self.side),
                    y: (p.y + dy).rem_euclid(self.side),
                };
                if let Some(value) = self.grid.get_value(&neighbor) {
                    occupied += 1;
                    same += u32::from(value == group);
                }
            }
        }
        (same, occupied)
    }
    fn consider_move(
        &mut self,
        id: usize,
        choose: impl FnOnce(&Self) -> u32,
        priority: impl Fn(&Self, usize) -> u64,
    ) {
        let (same, occupied) = self.neighborhood(self.positions[id], self.groups[id]);
        if 100 * same >= self.threshold * occupied || self.vacant.is_empty() {
            return;
        }
        let target = self.vacant[choose(self) as usize] as usize;
        let rank = |i| (priority(self, i), Reverse(i));
        if self.winners[target].is_none_or(|other| rank(id) > rank(other)) {
            self.winners[target] = Some(id);
        }
    }
    fn assert_matches(&self, reference: &Schelling, tick: u64) {
        assert_eq!(reference.observe(), self.stats(), "tick {tick}");
        assert!(
            reference
                .snapshot()
                .iter()
                .enumerate()
                .all(|(cell, &group)| {
                    self.grid.get_value(&self.point(cell as u32)).unwrap_or(0) == group
                }),
            "grid mismatch at tick {tick}"
        );
        assert_eq!(
            reference.agent_positions(),
            self.positions,
            "position mismatch at tick {tick}"
        );
    }
    fn stats(&self) -> Stats {
        let (mut sum, mut count, mut unhappy) = (0.0, 0, 0);
        for (&cell, &group) in self.positions.iter().zip(&self.groups) {
            let (same, occupied) = self.neighborhood(cell, group);
            unhappy += u32::from(100 * same < self.threshold * occupied);
            if occupied != 0 {
                sum += f64::from(same) / f64::from(occupied);
                count += 1;
            }
        }
        Stats {
            tick: self.tick,
            moves: self.moves,
            unhappy_count: unhappy,
            population: self.positions.len() as u32,
            same_neighbor_share: (count != 0).then(|| sum / f64::from(count)),
        }
    }
}
#[derive(Clone)]
struct Resident(usize);

impl Agent for Resident {
    fn step(&mut self, state: &mut dyn State) {
        let town = state.as_any_mut().downcast_mut::<Town>().unwrap();
        let id = self.0;
        town.consider_move(
            id,
            |town| sample(town.seed, town.tick, id as u32, 2, town.vacant.len() as u32),
            |town, id| draw(town.seed, town.tick, id as u32, 3),
        );
    }
}

#[derive(Clone)]
struct RecordedResident(usize);

impl Agent for RecordedResident {
    fn step(&mut self, state: &mut dyn State) {
        let town = state.as_any_mut().downcast_mut::<Town>().unwrap();
        town.consider_move(
            self.0,
            |town| town.recorded.as_ref().unwrap().vacancy_indices[self.0],
            |town, id| town.recorded.as_ref().unwrap().priorities[id],
        );
    }
}

impl State for Town {
    fn init(&mut self, schedule: &mut Schedule) {
        for id in 0..self.positions.len() {
            schedule.schedule_repeating(Box::new(Resident(id)), 0.0, 0);
        }
    }
    fn as_any_mut(&mut self) -> &mut dyn Any {
        self
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
    fn as_state_mut(&mut self) -> &mut dyn State {
        self
    }
    fn as_state(&self) -> &dyn State {
        self
    }
    fn reset(&mut self) {
        let side = self.side as u32;
        let initial = Schelling::new(side, side, 80, self.threshold as u8, self.seed).unwrap();
        *self = Self::new(side, initial.snapshot(), self.seed, self.threshold as u8);
    }
    fn update(&mut self, _step: u64) {}
    fn before_step(&mut self, _: &mut Schedule) {
        self.vacant.clear();
        for cell in 0..self.winners.len() as u32 {
            if self.grid.get_value(&self.point(cell)).is_none() {
                self.vacant.push(cell);
            }
        }
    }
    fn after_step(&mut self, _: &mut Schedule) {
        self.moves = 0;
        for &cell in &self.vacant {
            if let Some(id) = self.winners[cell as usize].take() {
                self.positions[id] = cell;
                self.moves += 1;
            }
        }
        for (&cell, &group) in self.positions.iter().zip(&self.groups) {
            self.grid.set_value_location(group, &self.point(cell));
        }
        self.grid.lazy_update();
        self.tick += 1;
    }
}

pub fn run(side: u32, verify: bool) -> Stats {
    run_condition(side, 17, 40, verify)
}

pub fn run_condition(side: u32, seed: u64, threshold: u8, verify: bool) -> Stats {
    run_with_schedule(side, seed, threshold, verify, super::schedule(1), 100)
}

pub fn run_with_schedule(
    side: u32,
    seed: u64,
    threshold: u8,
    verify: bool,
    mut schedule: Schedule,
    steps: u32,
) -> Stats {
    let initial = Schelling::new(side, side, 80, threshold, seed).unwrap();
    let mut town = Town::new(side, initial.snapshot(), seed, threshold);
    let mut reference = verify.then_some(initial);
    town.init(&mut schedule);
    for tick in 1..=steps {
        schedule.step(&mut town);
        if let Some(reference) = &mut reference {
            reference.step();
            town.assert_matches(reference, u64::from(tick));
        }
    }
    town.stats()
}

pub(super) fn verify_recorded(
    side: u32,
    cells: Vec<u8>,
    threshold: u8,
    steps: Vec<StepDraws>,
) -> Result<(), String> {
    let mut reference = Schelling::from_cells(side, side, cells, threshold, 0)?;
    let mut town = Town::new(side, reference.snapshot(), 0, threshold);
    let mut schedule = super::schedule(1);
    for id in 0..town.positions.len() {
        schedule.schedule_repeating(Box::new(RecordedResident(id)), 0.0, 0);
    }
    for (index, step) in steps.into_iter().enumerate() {
        let tick = index as u64 + 1;
        reference
            .step_with_draws(&step.vacancy_indices, &step.priorities)
            .map_err(|err| format!("step {tick}: {err}"))?;
        if reference.agent_positions() != step.expected_positions {
            return Err(format!("step {tick}: positions differ from the fixture"));
        }
        town.recorded = Some(step);
        schedule.step(&mut town);
        town.assert_matches(&reference, tick);
    }
    Ok(())
}
