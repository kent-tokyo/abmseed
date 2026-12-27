//! Langton's ant on the unbounded plane.
use abmseed_core::{Direction, Model, SparseGrid};
use serde::Serialize;

/// The same rules as [`crate::LangtonsAnt`], but on a [`SparseGrid`], so ants
/// never wrap around. Memory grows with the number of colored cells.
#[derive(Debug, Clone)]
pub struct UnboundedAnt {
    turns: Vec<u8>,
    cells: SparseGrid<u8>,
    ants: Vec<(i64, i64, Direction)>,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct UnboundedAntStats {
    pub tick: u64,
    pub ants: u32,
    pub colored_cells: u32,
}

impl UnboundedAnt {
    /// `ants` are `(x, y, heading)` with heading 0 north, 1 east, 2 south and
    /// 3 west. Coordinates must lie within ±2^31.
    pub fn new(rule: &str, ants: &[(i64, i64, u8)]) -> Result<Self, &'static str> {
        let turns = crate::langton::turns(rule)?;
        if ants.is_empty() || ants.len() > 65_536 {
            return Err("ants must be between 1 and 65536");
        }
        let limit = 1_i64 << 31;
        let ants = ants
            .iter()
            .map(|&(x, y, heading)| {
                if !(-limit..=limit).contains(&x) || !(-limit..=limit).contains(&y) {
                    return Err("invalid ant");
                }
                Ok((x, y, Direction::from_index(heading).ok_or("invalid ant")?))
            })
            .collect::<Result<_, _>>()?;
        Ok(Self {
            turns,
            cells: SparseGrid::new(),
            ants,
            tick: 0,
        })
    }
    pub fn cells(&self) -> &SparseGrid<u8> {
        &self.cells
    }
    /// Current `(x, y, heading)` of every ant in ID order.
    pub fn ants(&self) -> Vec<(i64, i64, u8)> {
        self.ants
            .iter()
            .map(|&(x, y, d)| (x, y, d.index()))
            .collect()
    }
}

impl Model for UnboundedAnt {
    type Output = UnboundedAntStats;
    fn step(&mut self) {
        let colors = self.turns.len() as u8;
        for (x, y, heading) in &mut self.ants {
            let color = self.cells.get(*x, *y);
            *heading = heading.turned(self.turns[usize::from(color)]);
            self.cells.set(*x, *y, (color + 1) % colors);
            let (dx, dy) = heading.offset();
            *x += dx;
            *y += dy;
        }
        self.tick += 1;
    }
    fn observe(&self) -> UnboundedAntStats {
        UnboundedAntStats {
            tick: self.tick,
            ants: self.ants.len() as u32,
            colored_cells: self.cells.len() as u32,
        }
    }
}
