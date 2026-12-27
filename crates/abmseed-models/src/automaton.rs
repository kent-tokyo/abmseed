//! Synchronous outer-totalistic cellular automata such as Conway's Life.
use crate::MAX_CELLS;
use crate::rows::{around, columns, sum_rows_mut};
use abmseed_core::{BoundaryCondition, Grid, Model, sample};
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

    /// Live neighbors of a cell, resolving outside coordinates by the boundary.
    fn live_at_boundary(&self, x: u32, y: u32) -> u8 {
        let (w, h) = (self.grid.width(), self.grid.height());
        let mut count = 0;
        for dy in -1..=1 {
            for dx in -1..=1 {
                let nx = self.boundary.resolve(i64::from(x) + dx, w);
                let ny = self.boundary.resolve(i64::from(y) + dy, h);
                if (dx, dy) != (0, 0)
                    && let (Some(nx), Some(ny)) = (nx, ny)
                {
                    count += self.cells[(ny * w + nx) as usize];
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
        let (w, h) = (self.grid.width() as usize, self.grid.height() as usize);
        let periodic = self.boundary == BoundaryCondition::Periodic;
        let (births, deaths) = sum_rows_mut(&mut next, w, true, |y, out| {
            let [above, row, below] = around(&self.cells, w, y);
            let (mut births, mut deaths) = (0, 0);
            let mut set = |out: &mut u8, alive: u8, live: u8| {
                let rule = if alive == 1 {
                    self.survival
                } else {
                    self.birth
                };
                *out = u8::from(rule & (1 << live) != 0);
                births += u32::from(*out > alive);
                deaths += u32::from(*out < alive);
            };
            // Cells whose eight neighbors are the periodic ones.
            let wraps = periodic || (y > 0 && y + 1 < h);
            if wraps {
                let inner = out[1..w - 1]
                    .iter_mut()
                    .zip(above.windows(3))
                    .zip(row.windows(3))
                    .zip(below.windows(3));
                for (((out, a), r), b) in inner {
                    let live = a[0] + a[1] + a[2] + r[0] + r[2] + b[0] + b[1] + b[2];
                    set(out, r[1], live);
                }
            }
            let edges = [0, w - 1];
            let rest = if wraps { &edges[..] } else { &[] };
            let all = if wraps { 0..0 } else { 0..w };
            for x in rest.iter().copied().chain(all) {
                let live = if periodic {
                    let [left, _, right] = columns(x, w);
                    above[left]
                        + above[x]
                        + above[right]
                        + row[left]
                        + row[right]
                        + below[left]
                        + below[x]
                        + below[right]
                } else {
                    self.live_at_boundary(x as u32, y as u32)
                };
                set(&mut out[x], row[x], live);
            }
            (births, deaths)
        });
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
