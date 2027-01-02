//! Deterministic primitives, the [`Model`] trait, experiments and statistics
//! shared by every abmseed crate, on native targets and wasm32.
//!
//! Applications normally depend on the `abmseed` crate, which re-exports this
//! one together with the optional model, market, calibration and housing crates.
#![forbid(unsafe_code)]
use std::collections::BTreeMap;
mod graph;
mod lattice;
mod traversal;
pub use graph::Graph;
pub use lattice::{BoundaryCondition, Cycle, Direction, Field2D, SparseGrid, Trajectory};
mod directed_graph;
pub use directed_graph::DirectedGraph;
mod space;
pub use space::PeriodicSpace2D;
mod calibration;
mod correlation;
pub mod diversity;
mod experiment;
pub mod inequality;
mod model;
mod online_statistics;
mod parameter_grid;
mod quantile;
mod ranking;
mod statistics;
mod t_interval;
pub mod timeseries;
mod wide;
pub use calibration::{ErrorMetrics, WeightedErrorMetrics, error_metrics, weighted_error_metrics};
pub use correlation::pearson_correlation;
pub use experiment::{
    ObservationPair, compare_interval, compare_models, paired_interval, sweep, sweep_parameters,
};
pub use model::Model;
pub use online_statistics::OnlineStatistics;
pub use parameter_grid::{
    GridSearchError, GridSearchResult, OneAtATime, ParameterGrid, grid_search,
};
pub use quantile::quantiles;
pub use ranking::{GridRanking, RankingError, ScoredParameters, rank_grid};
pub use statistics::{
    MeanInterval, PairedEffectSize, bootstrap_mean_interval, paired_bootstrap_interval,
    paired_effect_size,
};
pub use t_interval::{
    TInterval, f_p_value, mean_t_interval, paired_t_interval, student_t_critical, student_t_p_value,
};

/// SplitMix64 finalizer. The random stream is part of the replay format.
#[inline]
fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

/// One random stream at one tick, for drawing many IDs in a loop.
///
/// `RandomStream::new(seed, tick, stream).draw(id)` equals
/// `draw(seed, tick, id, stream)`, and likewise for `sample`; the part of the
/// computation that does not depend on the ID is done once.
#[derive(Clone, Copy, Debug)]
pub struct RandomStream {
    key: u64,
}

impl RandomStream {
    #[inline]
    pub fn new(seed: u64, tick: u64, stream: u32) -> Self {
        let key = mix(mix(seed ^ 0x9e3779b97f4a7c15) ^ tick);
        Self {
            key: key ^ (u64::from(stream) << 32),
        }
    }
    #[inline]
    pub fn draw(self, id: u32) -> u64 {
        mix(self.key ^ u64::from(id))
    }
    /// Uniform integer in 0..bound by rejection; bound must be positive.
    #[inline]
    pub fn sample(self, id: u32, bound: u32) -> u32 {
        assert!(bound > 0);
        let mut x = self.draw(id);
        loop {
            let m = u64::from(x as u32) * u64::from(bound);
            if (m as u32) >= bound || (m as u32) >= bound.wrapping_neg() % bound {
                return (m >> 32) as u32;
            }
            x = mix(x.wrapping_add(0x9e3779b97f4a7c15));
        }
    }
}

/// Stateless random access by seed, tick, object ID and purpose.
#[inline]
pub fn draw(seed: u64, tick: u64, id: u32, stream: u32) -> u64 {
    RandomStream::new(seed, tick, stream).draw(id)
}

/// Uniform integer in 0..bound by rejection; bound must be positive.
#[inline]
pub fn sample(seed: u64, tick: u64, id: u32, stream: u32, bound: u32) -> u32 {
    RandomStream::new(seed, tick, stream).sample(id, bound)
}

/// Draw one reproducible value for each ID, preserving order and duplicates.
pub fn draw_many(seed: u64, tick: u64, ids: &[u32], stream: u32) -> Vec<u64> {
    let random = RandomStream::new(seed, tick, stream);
    ids.iter().map(|&id| random.draw(id)).collect()
}

/// Sample a value after validating the bound.
pub fn sample_checked(
    seed: u64,
    tick: u64,
    id: u32,
    stream: u32,
    bound: u32,
) -> Result<u32, &'static str> {
    if bound == 0 {
        return Err("bound must be positive");
    }
    Ok(sample(seed, tick, id, stream, bound))
}

/// Sample one value for each ID, validating the bound even when IDs are empty.
pub fn sample_many(
    seed: u64,
    tick: u64,
    ids: &[u32],
    stream: u32,
    bound: u32,
) -> Result<Vec<u32>, &'static str> {
    if bound == 0 {
        return Err("bound must be positive");
    }
    let random = RandomStream::new(seed, tick, stream);
    Ok(ids.iter().map(|&id| random.sample(id, bound)).collect())
}

/// Row-major periodic grid. Dimensions below three would repeat neighbors.
#[derive(Clone, Copy, Debug)]
pub struct Grid {
    width: u32,
    height: u32,
}

impl Grid {
    pub fn new(width: u32, height: u32) -> Result<Self, &'static str> {
        if width < 3 || height < 3 || width.checked_mul(height).is_none() {
            return Err("invalid grid dimensions");
        }
        Ok(Self { width, height })
    }
    #[inline]
    pub fn area(self) -> u32 {
        self.width * self.height
    }
    /// Convert in-bounds coordinates to a row-major cell index.
    pub fn index(self, x: u32, y: u32) -> Option<u32> {
        if x >= self.width || y >= self.height {
            return None;
        }
        Some(y * self.width + x)
    }
    /// Convert a row-major cell index to in-bounds coordinates.
    pub fn coordinates(self, cell: u32) -> Option<(u32, u32)> {
        if cell >= self.area() {
            return None;
        }
        Some((cell % self.width, cell / self.width))
    }
    #[inline]
    pub fn width(self) -> u32 {
        self.width
    }
    #[inline]
    pub fn height(self) -> u32 {
        self.height
    }
    /// Returns None for an invalid cell.
    #[inline]
    pub fn neighbors(self, cell: u32) -> Option<[u32; 8]> {
        if cell >= self.area() {
            return None;
        }
        let w = self.width;
        let x = cell % w;
        let row = cell - x;
        let up = if row == 0 { self.area() - w } else { row - w };
        let down = if row == self.area() - w { 0 } else { row + w };
        let left = if x == 0 { w - 1 } else { x - 1 };
        let right = if x == w - 1 { 0 } else { x + 1 };
        Some([
            up + left,
            up + x,
            up + right,
            row + left,
            row + right,
            down + left,
            down + x,
            down + right,
        ])
    }
}

/// Order is time, ascending priority, then FIFO within a priority.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Ticket(u64, u16, u64);

pub struct Schedule<T> {
    now: u64,
    serial: u64,
    events: BTreeMap<Ticket, T>,
}
impl<T> Default for Schedule<T> {
    fn default() -> Self {
        Self {
            now: 0,
            serial: 0,
            events: BTreeMap::new(),
        }
    }
}
impl<T> Schedule<T> {
    pub fn now(&self) -> u64 {
        self.now
    }
    /// Number of currently scheduled events.
    pub fn len(&self) -> usize {
        self.events.len()
    }
    pub fn is_empty(&self) -> bool {
        self.events.is_empty()
    }
    /// Inspect the next event without advancing time or removing it.
    pub fn peek(&self) -> Option<(u64, u16, &T)> {
        self.events
            .first_key_value()
            .map(|(ticket, event)| (ticket.0, ticket.1, event))
    }
    pub fn schedule(&mut self, at: u64, priority: u16, event: T) -> Result<Ticket, &'static str> {
        if at < self.now {
            return Err("cannot schedule in the past");
        }
        let key = Ticket(at, priority, self.serial);
        self.serial = self.serial.checked_add(1).ok_or("ticket overflow")?;
        self.events.insert(key, event);
        Ok(key)
    }
    pub fn cancel(&mut self, key: Ticket) -> Option<T> {
        self.events.remove(&key)
    }
    /// Move the clock forward to `to` without processing anything.
    ///
    /// Fails if `to` is in the past or if an event is still scheduled before `to`.
    pub fn advance(&mut self, to: u64) -> Result<(), &'static str> {
        if to < self.now {
            return Err("cannot advance into the past");
        }
        if self.peek().is_some_and(|(at, _, _)| at < to) {
            return Err("cannot advance past a scheduled event");
        }
        self.now = to;
        Ok(())
    }
    pub fn pop(&mut self) -> Option<(u64, T)> {
        let (key, event) = self.events.pop_first()?;
        self.now = key.0;
        Some((self.now, event))
    }
}

mod graph_invariants;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn time_priority_fifo_and_cancel() {
        let mut q = Schedule::default();
        assert!(q.is_empty());
        assert_eq!(q.peek(), None);
        q.schedule(5, 1, "a").unwrap();
        let id = q.schedule(4, 0, "cancel").unwrap();
        q.schedule(5, 0, "stock").unwrap();
        q.schedule(5, 1, "b").unwrap();
        assert_eq!(q.len(), 4);
        assert_eq!(q.peek(), Some((4, 0, &"cancel")));
        assert_eq!(q.now(), 0);
        assert_eq!(q.cancel(id), Some("cancel"));
        assert_eq!(q.len(), 3);
        assert_eq!(q.peek(), Some((5, 0, &"stock")));
        assert_eq!(q.cancel(id), None);
        assert_eq!(q.pop(), Some((5, "stock")));
        assert!(q.schedule(4, 0, "past").is_err());
        assert_eq!(q.pop(), Some((5, "a")));
        assert_eq!(q.pop(), Some((5, "b")));
        assert_eq!(q.pop(), None);
        assert!(q.is_empty());
        assert_eq!(q.peek(), None);
        q.schedule(9, 0, "later").unwrap();
        assert!(q.advance(4).is_err());
        assert!(q.advance(10).is_err());
        q.advance(9).unwrap();
        assert_eq!(q.now(), 9);
        assert_eq!(q.pop(), Some((9, "later")));
        q.advance(u64::MAX).unwrap();
        assert!(q.schedule(9, 0, "past").is_err());
    }
    #[test]
    fn edges() {
        let g = Grid::new(4, 3).unwrap();
        assert_eq!(g.neighbors(0), Some([11, 8, 9, 3, 1, 7, 4, 5]));
        assert_eq!(g.neighbors(12), None);
        assert!(Grid::new(u32::MAX, 3).is_err());
    }
    #[test]
    fn grid_coordinates_round_trip_and_reject_out_of_bounds() {
        let grid = Grid::new(4, 3).unwrap();
        for y in 0..3 {
            for x in 0..4 {
                let index = grid.index(x, y).unwrap();
                assert_eq!(grid.coordinates(index), Some((x, y)));
            }
        }
        assert_eq!(grid.index(4, 0), None);
        assert_eq!(grid.index(0, 3), None);
        assert_eq!(grid.coordinates(12), None);
    }
}
