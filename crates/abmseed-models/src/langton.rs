//! Langton's ant on a periodic grid, with multiple ants and `RL`-style rules.
use crate::MAX_CELLS;
use abmseed_core::{Grid, Model};
use serde::{Deserialize, Serialize};

/// Longest rule string, and therefore the largest number of cell colors.
const MAX_COLORS: usize = 16;

/// Heading 0 faces north (towards row 0), then 1 east, 2 south and 3 west.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Ant {
    pub x: u32,
    pub y: u32,
    pub heading: u8,
}

/// Deterministic turmite: no random numbers are used.
///
/// Every cell starts at color 0. In each step the ants act one after another in
/// ID order: an ant reads the color under it, turns as the rule says for that
/// color, advances the color by one (modulo the rule length) and moves forward
/// one cell. Several ants may share a cell.
#[derive(Debug, Clone)]
pub struct LangtonsAnt {
    grid: Grid,
    /// Quarter turns clockwise for each color.
    turns: Vec<u8>,
    cells: Vec<u8>,
    ants: Vec<Ant>,
    colored: u32,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct AntStats {
    pub tick: u64,
    pub ants: u32,
    /// Cells whose color is not 0.
    pub colored_cells: u32,
}

/// Quarter turns clockwise for each letter of a rule.
pub(crate) fn turns(rule: &str) -> Result<Vec<u8>, &'static str> {
    let turns = rule
        .bytes()
        .map(|letter| match letter {
            b'N' => Ok(0),
            b'R' => Ok(1),
            b'U' => Ok(2),
            b'L' => Ok(3),
            _ => Err("rule letters must be R, L, N or U"),
        })
        .collect::<Result<Vec<u8>, _>>()?;
    if !(2..=MAX_COLORS).contains(&turns.len()) {
        return Err("rule must have 2 to 16 letters");
    }
    Ok(turns)
}

impl LangtonsAnt {
    /// One ant in the middle of a blank grid, facing north.
    pub fn new(width: u32, height: u32, rule: &str) -> Result<Self, &'static str> {
        let center = Ant {
            x: width / 2,
            y: height / 2,
            heading: 0,
        };
        Self::with_ants(width, height, rule, vec![center])
    }

    /// A blank grid with the given ants. `rule` has one letter per color:
    /// `R` right, `L` left, `N` straight on and `U` turn back. `RL` is the
    /// classic ant.
    pub fn with_ants(
        width: u32,
        height: u32,
        rule: &str,
        ants: Vec<Ant>,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS {
            return Err("grid out of range");
        }
        let turns = turns(rule)?;
        if ants.is_empty() || ants.len() > grid.area() as usize {
            return Err("ants must be between 1 and the number of cells");
        }
        if ants
            .iter()
            .any(|a| a.x >= width || a.y >= height || a.heading > 3)
        {
            return Err("invalid ant");
        }
        Ok(Self {
            grid,
            turns,
            cells: vec![0; grid.area() as usize],
            ants,
            colored: 0,
            tick: 0,
        })
    }

    /// Cell colors in row-major order.
    pub fn snapshot(&self) -> &[u8] {
        &self.cells
    }
    /// Ants in ID order.
    pub fn ants(&self) -> &[Ant] {
        &self.ants
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.grid.width(), self.grid.height())
    }
}

impl Model for LangtonsAnt {
    type Output = AntStats;
    fn step(&mut self) {
        let (width, height) = self.dimensions();
        let colors = self.turns.len() as u8;
        for ant in &mut self.ants {
            let cell = (ant.y * width + ant.x) as usize;
            let color = self.cells[cell];
            let next = (color + 1) % colors;
            ant.heading = (ant.heading + self.turns[color as usize]) % 4;
            self.cells[cell] = next;
            if color == 0 {
                self.colored += 1;
            } else if next == 0 {
                self.colored -= 1;
            }
            match ant.heading {
                0 => ant.y = if ant.y == 0 { height - 1 } else { ant.y - 1 },
                1 => ant.x = if ant.x + 1 == width { 0 } else { ant.x + 1 },
                2 => ant.y = if ant.y + 1 == height { 0 } else { ant.y + 1 },
                _ => ant.x = if ant.x == 0 { width - 1 } else { ant.x - 1 },
            }
        }
        self.tick += 1;
    }
    fn observe(&self) -> AntStats {
        AntStats {
            tick: self.tick,
            ants: self.ants.len() as u32,
            colored_cells: self.colored,
        }
    }
}
