//! Synchronous outer-totalistic cellular automata such as Conway's Life.
use crate::MAX_CELLS;
use abmseed::{BoundaryCondition, Grid, Model, sample};
use serde::Serialize;

/// Random stream used to place the initial live cells.
const INIT_STREAM: u32 = 14;

/// Two states with a birth/survival rule over the eight Moore neighbors.
#[derive(Debug, Clone)]
pub struct CellularAutomaton {
    grid: Grid,
    boundary: BoundaryCondition,
    /// Bit `n` set: a dead cell with `n` live neighbors is born.
    birth: u16,
    /// Bit `n` set: a live cell with `n` live neighbors survives.
    survival: u16,
    cells: Vec<u8>,
    next: Vec<u8>,
    tick: u64,
    births: u32,
    deaths: u32,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct CellStats {
    pub tick: u64,
    pub live: u32,
    /// Cells born in the latest step.
    pub births: u32,
    /// Cells that died in the latest step.
    pub deaths: u32,
}

fn parse(rule: &str) -> Result<(u16, u16), &'static str> {
    let bits = |part: &str, prefix: char| {
        let digits = part
            .strip_prefix(prefix)
            .ok_or("rule must look like B3/S23")?;
        digits
            .chars()
            .try_fold(0_u16, |mask, c| match c.to_digit(10) {
                Some(n) if n <= 8 => Ok(mask | 1 << n),
                _ => Err("neighbor counts must be 0 to 8"),
            })
    };
    let (born, survive) = rule.split_once('/').ok_or("rule must look like B3/S23")?;
    Ok((bits(born, 'B')?, bits(survive, 'S')?))
}

impl CellularAutomaton {
    /// `cells` are 0 or 1 in row-major order. Outside neighbors follow
    /// `boundary`; with [`BoundaryCondition::Absorbing`] they are always dead.
    pub fn new(
        width: u32,
        height: u32,
        rule: &str,
        cells: Vec<u8>,
        boundary: BoundaryCondition,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS {
            return Err("grid out of range");
        }
        if cells.len() != grid.area() as usize || cells.iter().any(|&c| c > 1) {
            return Err("invalid cell data");
        }
        let (birth, survival) = parse(rule)?;
        Ok(Self {
            grid,
            boundary,
            birth,
            survival,
            next: cells.clone(),
            cells,
            tick: 0,
            births: 0,
            deaths: 0,
        })
    }

    /// Each cell is alive with probability `density` percent.
    pub fn random(
        width: u32,
        height: u32,
        rule: &str,
        density: u8,
        boundary: BoundaryCondition,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let area = Grid::new(width, height)?.area();
        if area > MAX_CELLS || density > 100 {
            return Err("grid or percentage out of range");
        }
        let cells = (0..area)
            .map(|i| u8::from(sample(seed, 0, i, INIT_STREAM, 100) < u32::from(density)))
            .collect();
        Self::new(width, height, rule, cells, boundary)
    }

    pub fn snapshot(&self) -> &[u8] {
        &self.cells
    }

    fn live_neighbors(&self, cell: u32) -> u32 {
        let (w, h) = (self.grid.width(), self.grid.height());
        let (x, y) = (cell % w, cell / w);
        // Interior and periodic cells use the precomputed periodic neighbors.
        let interior = x > 0 && y > 0 && x + 1 < w && y + 1 < h;
        if interior || self.boundary == BoundaryCondition::Periodic {
            return self
                .grid
                .neighbors(cell)
                .expect("cell is on the grid")
                .iter()
                .map(|&n| u32::from(self.cells[n as usize]))
                .sum();
        }
        let mut count = 0;
        for dy in -1..=1 {
            for dx in -1..=1 {
                let nx = self.boundary.resolve(i64::from(x) + dx, w);
                let ny = self.boundary.resolve(i64::from(y) + dy, h);
                if (dx, dy) != (0, 0)
                    && let (Some(nx), Some(ny)) = (nx, ny)
                {
                    count += u32::from(self.cells[(ny * w + nx) as usize]);
                }
            }
        }
        count
    }
}

impl Model for CellularAutomaton {
    type Output = CellStats;
    fn step(&mut self) {
        let mut next = std::mem::take(&mut self.next);
        let (mut births, mut deaths) = (0, 0);
        for (cell, out) in next.iter_mut().enumerate() {
            let alive = self.cells[cell];
            let rule = if alive == 1 {
                self.survival
            } else {
                self.birth
            };
            *out = u8::from(rule & (1 << self.live_neighbors(cell as u32)) != 0);
            births += u32::from(*out > alive);
            deaths += u32::from(*out < alive);
        }
        self.next = std::mem::replace(&mut self.cells, next);
        (self.births, self.deaths) = (births, deaths);
        self.tick += 1;
    }
    fn observe(&self) -> CellStats {
        CellStats {
            tick: self.tick,
            live: self.cells.iter().map(|&c| u32::from(c)).sum(),
            births: self.births,
            deaths: self.deaths,
        }
    }
}
