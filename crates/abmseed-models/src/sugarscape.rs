//! A compact Sugarscape with a wealth tax and redistribution.
use abmseed_core::{Grid, Model, draw, sample};
use serde::Serialize;

/// Random streams: activation order, initial placement and traits, tie breaks.
const ORDER_STREAM: u32 = 17;
const INIT_STREAM: u32 = 117;
const TIE_STREAM: u32 = 217;
/// Largest number of cells.
const LIMIT: u32 = 1 << 20;
/// Sugar capacity at the two peaks.
const PEAK: u32 = 4;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct Citizen {
    pub cell: u32,
    pub wealth: u64,
    pub vision: u32,
    pub metabolism: u32,
}

#[derive(Debug, Clone)]
pub struct Sugarscape {
    grid: Grid,
    capacity: Vec<u32>,
    sugar: Vec<u32>,
    occupied: Vec<bool>,
    agents: Vec<Citizen>,
    tax: u8,
    redistribution: u8,
    treasury: u64,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct SugarStats {
    pub tick: u64,
    pub population: u32,
    pub total_wealth: u64,
    /// Tax collected but not paid back out.
    pub treasury: u64,
    pub gini: f64,
}

impl Sugarscape {
    /// `tax` percent of each agent's wealth is collected after every step, and
    /// `redistribution` percent of that step's revenue is shared equally.
    pub fn new(
        width: u32,
        height: u32,
        agents: u32,
        tax: u8,
        redistribution: u8,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > LIMIT || agents == 0 || agents > grid.area() {
            return Err("grid or agents out of range");
        }
        if tax > 100 || redistribution > 100 {
            return Err("percentages must be 0 to 100");
        }
        let (w, h) = (i64::from(width), i64::from(height));
        let radius = (w.max(h) / 2).max(1);
        let capacity: Vec<u32> = (0..grid.area())
            .map(|cell| {
                let (x, y) = (i64::from(cell % width), i64::from(cell / width));
                let nearest = [(w / 4, h * 3 / 4), (w * 3 / 4, h / 4)]
                    .iter()
                    .map(|&(px, py)| (x - px).abs() + (y - py).abs())
                    .min()
                    .unwrap_or(0);
                (i64::from(PEAK) - nearest * i64::from(PEAK) / radius).max(0) as u32
            })
            .collect();
        let mut cells: Vec<u32> = (0..grid.area()).collect();
        let agents: Vec<Citizen> = (0..agents)
            .map(|id| {
                let j = id + sample(seed, 0, id, INIT_STREAM, grid.area() - id);
                cells.swap(id as usize, j as usize);
                Citizen {
                    cell: cells[id as usize],
                    wealth: u64::from(5 + sample(seed, 1, id, INIT_STREAM, 21)),
                    vision: 1 + sample(seed, 2, id, INIT_STREAM, 6),
                    metabolism: 1 + sample(seed, 3, id, INIT_STREAM, 3),
                }
            })
            .collect();
        let mut occupied = vec![false; grid.area() as usize];
        agents.iter().for_each(|a| occupied[a.cell as usize] = true);
        Ok(Self {
            grid,
            sugar: capacity.clone(),
            capacity,
            occupied,
            agents,
            tax,
            redistribution,
            treasury: 0,
            seed,
            tick: 0,
        })
    }
    pub fn agents(&self) -> &[Citizen] {
        &self.agents
    }
    /// Sugar on each cell, row-major.
    pub fn sugar(&self) -> &[u32] {
        &self.sugar
    }

    /// The free cell with the most sugar within `vision` in the four
    /// directions, preferring nearer cells and breaking ties at random.
    fn best_cell(&self, id: u32, agent: Citizen, best: &mut Vec<u32>) -> u32 {
        let (w, h) = (self.grid.width(), self.grid.height());
        let (x, y) = (agent.cell % w, agent.cell / w);
        best.clear();
        best.push(agent.cell);
        let mut score = (self.sugar[agent.cell as usize], u32::MAX);
        for distance in 1..=agent.vision {
            let candidates = [
                y * w + (x + distance) % w,
                y * w + (x + w - distance % w) % w,
                (y + distance) % h * w + x,
                (y + h - distance % h) % h * w + x,
            ];
            for cell in candidates {
                if self.occupied[cell as usize] {
                    continue;
                }
                let found = (self.sugar[cell as usize], u32::MAX - distance);
                if found > score {
                    score = found;
                    best.clear();
                }
                if found == score {
                    best.push(cell);
                }
            }
        }
        best[sample(self.seed, self.tick, id, TIE_STREAM, best.len() as u32) as usize]
    }

    fn collect_tax(&mut self) {
        let mut revenue = 0;
        for agent in &mut self.agents {
            let due = (u128::from(agent.wealth) * u128::from(self.tax) / 100) as u64;
            agent.wealth -= due;
            revenue += due;
        }
        let pool = (u128::from(revenue) * u128::from(self.redistribution) / 100) as u64;
        let share = pool.checked_div(self.agents.len() as u64).unwrap_or(0);
        self.agents.iter_mut().for_each(|a| a.wealth += share);
        self.treasury += revenue - share * self.agents.len() as u64;
    }
}

impl Model for Sugarscape {
    type Output = SugarStats;
    fn step(&mut self) {
        for (sugar, &capacity) in self.sugar.iter_mut().zip(&self.capacity) {
            *sugar = (*sugar + 1).min(capacity);
        }
        let mut order: Vec<usize> = (0..self.agents.len()).collect();
        order.sort_by_cached_key(|&id| (draw(self.seed, self.tick, id as u32, ORDER_STREAM), id));
        let mut starved = vec![false; self.agents.len()];
        let mut best = Vec::new();
        for id in order {
            let mut agent = self.agents[id];
            let cell = self.best_cell(id as u32, agent, &mut best);
            self.occupied[agent.cell as usize] = false;
            agent.cell = cell;
            agent.wealth += u64::from(std::mem::take(&mut self.sugar[cell as usize]));
            match agent.wealth.checked_sub(u64::from(agent.metabolism)) {
                Some(rest) => {
                    agent.wealth = rest;
                    self.occupied[cell as usize] = true;
                }
                None => starved[id] = true,
            }
            self.agents[id] = agent;
        }
        let mut dead = starved.iter();
        self.agents
            .retain(|_| !dead.next().copied().unwrap_or(false));
        self.collect_tax();
        self.tick += 1;
    }
    fn observe(&self) -> SugarStats {
        let mut wealth: Vec<u64> = self.agents.iter().map(|a| a.wealth).collect();
        wealth.sort_unstable();
        let total: u64 = wealth.iter().sum();
        let n = wealth.len() as i128;
        let weighted: i128 = wealth
            .iter()
            .enumerate()
            .map(|(i, &w)| (2 * i as i128 + 1 - n) * i128::from(w))
            .sum();
        SugarStats {
            tick: self.tick,
            population: wealth.len() as u32,
            total_wealth: total,
            treasury: self.treasury,
            gini: if total == 0 {
                0.0
            } else {
                weighted as f64 / (n as f64 * total as f64)
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn tax_and_redistribution_conserve_wealth() {
        for (tax, back) in [(0, 0), (10, 100), (37, 60), (100, 0), (100, 100)] {
            let mut town = Sugarscape::new(20, 20, 80, tax, back, 5).unwrap();
            for _ in 0..30 {
                let before = town.observe();
                town.collect_tax();
                let after = town.observe();
                assert_eq!(
                    before.total_wealth + before.treasury,
                    after.total_wealth + after.treasury
                );
                town.step();
            }
        }
    }
}
