//! Nonperiodic, randomly activated model from the JuliaDynamics comparison.
use abmseed::sample;
use std::{hint::black_box, time::Instant};

#[derive(Clone, Copy)]
struct Agent {
    cell: usize,
    group: u8,
    happy: bool,
}

struct Town {
    seed: u64,
    side: usize,
    radius: usize,
    minimum: usize,
    agents: Vec<Agent>,
    occupants: Vec<u8>,
    vacancies: Vec<usize>,
    order: Vec<usize>,
}

fn shuffle(values: &mut [usize], seed: u64, tick: u64, stream: u32) {
    for index in (1..values.len()).rev() {
        let selected = sample(seed, tick, index as u32, stream, index as u32 + 1) as usize;
        values.swap(index, selected);
    }
}

impl Town {
    fn new(seed: u64, side: usize, population: usize, radius: usize, minimum: usize) -> Self {
        let mut occupants = vec![0; side * side];
        let mut vacancies: Vec<_> = (0..occupants.len()).collect();
        shuffle(&mut vacancies, seed, 0, 70);
        let agents = (0..population)
            .map(|id| {
                let cell = vacancies.pop().unwrap();
                let group = if id < population / 2 { 1 } else { 2 };
                occupants[cell] = group;
                Agent {
                    cell,
                    group,
                    happy: false,
                }
            })
            .collect();
        Self {
            seed,
            side,
            radius,
            minimum,
            agents,
            occupants,
            vacancies,
            order: (0..population).collect(),
        }
    }

    fn step(&mut self, tick: u64) {
        shuffle(&mut self.order, self.seed, tick, 71);
        for &id in &self.order {
            let agent = &mut self.agents[id];
            let x = agent.cell % self.side;
            let y = agent.cell / self.side;
            let left = x.saturating_sub(self.radius);
            let right = (x + self.radius).min(self.side - 1);
            let mut count = 0;
            for row in y.saturating_sub(self.radius)..=(y + self.radius).min(self.side - 1) {
                let offset = row * self.side;
                count += self.occupants[offset + left..=offset + right]
                    .iter()
                    .filter(|&&group| group == agent.group)
                    .count();
            }
            // The rectangle includes the agent itself.
            if count > self.minimum {
                agent.happy = true;
            } else {
                let slot =
                    sample(self.seed, tick, id as u32, 72, self.vacancies.len() as u32) as usize;
                let destination = self.vacancies[slot];
                self.vacancies[slot] = agent.cell;
                self.occupants[agent.cell] = 0;
                self.occupants[destination] = agent.group;
                agent.cell = destination;
            }
        }
    }

    fn verify(&self) {
        let mut occupancy = vec![0; self.occupants.len()];
        for agent in &self.agents {
            assert_eq!(occupancy[agent.cell], 0, "overlapping agents");
            occupancy[agent.cell] = agent.group;
        }
        assert_eq!(occupancy, self.occupants);
        for &cell in &self.vacancies {
            assert_eq!(occupancy[cell], 0, "vacancy overlaps agent");
            occupancy[cell] = 3;
        }
        assert!(!occupancy.contains(&0), "missing cell");
    }
}

fn main() {
    println!("case,sample,micros");
    for (name, side, population, radius, minimum) in
        [("small", 40, 1000, 1, 3), ("large", 100, 8000, 2, 8)]
    {
        let mut reference = Town::new(42, side, population, radius, minimum);
        for tick in 0..20 {
            reference.step(tick);
            reference.verify();
        }
        for seed in 1..=100 {
            let start = Instant::now();
            let mut town = Town::new(seed, side, population, radius, minimum);
            for tick in 0..20 {
                town.step(tick);
            }
            black_box(town);
            println!("{name},{seed},{}", start.elapsed().as_micros());
        }
    }
}
