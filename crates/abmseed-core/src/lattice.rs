//! Integer-lattice building blocks: headings, boundaries, sparse grids,
//! scalar fields and recorded trajectories.
use std::collections::BTreeMap;

/// Compass heading on a row-major lattice; north points towards smaller `y`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Direction {
    North,
    East,
    South,
    West,
}

impl Direction {
    pub const ALL: [Self; 4] = [Self::North, Self::East, Self::South, Self::West];
    /// 0 north, 1 east, 2 south, 3 west.
    pub fn from_index(index: u8) -> Option<Self> {
        Self::ALL.get(usize::from(index)).copied()
    }
    pub fn index(self) -> u8 {
        self as u8
    }
    /// Turn clockwise by `quarters` right angles.
    pub fn turned(self, quarters: u8) -> Self {
        Self::ALL[usize::from((self.index() + quarters % 4) % 4)]
    }
    pub fn right(self) -> Self {
        self.turned(1)
    }
    pub fn left(self) -> Self {
        self.turned(3)
    }
    pub fn reverse(self) -> Self {
        self.turned(2)
    }
    /// Unit step (dx, dy).
    pub fn offset(self) -> (i64, i64) {
        [(0, -1), (1, 0), (0, 1), (-1, 0)][self as usize]
    }
}

/// What happens to a coordinate that leaves `0..len`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BoundaryCondition {
    /// Wrap around to the other side.
    Periodic,
    /// Stay on the edge cell.
    Fixed,
    /// Mirror back inside: -1 maps to 0 and `len` to `len - 1`.
    Reflective,
    /// Leave the lattice.
    Absorbing,
}

impl BoundaryCondition {
    /// Parse "periodic", "fixed", "reflective" or "absorbing".
    pub fn from_name(name: &str) -> Result<Self, &'static str> {
        match name {
            "periodic" => Ok(Self::Periodic),
            "fixed" => Ok(Self::Fixed),
            "reflective" => Ok(Self::Reflective),
            "absorbing" => Ok(Self::Absorbing),
            _ => Err("boundary must be periodic, fixed, reflective or absorbing"),
        }
    }
    /// Map a coordinate into `0..len`. `None` when the value is absorbed or
    /// `len` is zero.
    pub fn resolve(self, value: i64, len: u32) -> Option<u32> {
        let len = i64::from(len);
        if len == 0 {
            return None;
        }
        let inside = match self {
            Self::Periodic => value.rem_euclid(len),
            Self::Fixed => value.clamp(0, len - 1),
            Self::Reflective => {
                let folded = value.rem_euclid(2 * len);
                folded.min(2 * len - 1 - folded)
            }
            Self::Absorbing => {
                if !(0..len).contains(&value) {
                    return None;
                }
                value
            }
        };
        Some(inside as u32)
    }
}

/// An unbounded grid that stores only cells that differ from `T::default()`.
/// Iteration order is by `(x, y)`, so results are deterministic.
#[derive(Debug, Clone, Default)]
pub struct SparseGrid<T> {
    cells: BTreeMap<(i64, i64), T>,
}

impl<T: Copy + Default + PartialEq> SparseGrid<T> {
    pub fn new() -> Self {
        Self {
            cells: BTreeMap::new(),
        }
    }
    pub fn get(&self, x: i64, y: i64) -> T {
        self.cells.get(&(x, y)).copied().unwrap_or_default()
    }
    pub fn set(&mut self, x: i64, y: i64, value: T) {
        if value == T::default() {
            self.cells.remove(&(x, y));
        } else {
            self.cells.insert((x, y), value);
        }
    }
    /// Number of non-default cells.
    pub fn len(&self) -> usize {
        self.cells.len()
    }
    pub fn is_empty(&self) -> bool {
        self.cells.is_empty()
    }
    /// Non-default cells as `(x, y, value)` in `(x, y)` order.
    pub fn iter(&self) -> impl Iterator<Item = (i64, i64, T)> + '_ {
        self.cells.iter().map(|(&(x, y), &v)| (x, y, v))
    }
}

/// A scalar field (pheromone, resource, temperature) on a rectangle.
#[derive(Debug, Clone)]
pub struct Field2D {
    width: u32,
    height: u32,
    boundary: BoundaryCondition,
    values: Vec<f64>,
    /// Buffer reused by `diffuse` (empty until first used).
    scratch: Vec<f64>,
}

impl Field2D {
    pub fn new(width: u32, height: u32, boundary: BoundaryCondition) -> Result<Self, &'static str> {
        let area = width.checked_mul(height).filter(|&a| a > 0);
        let area = area.ok_or("invalid field dimensions")?;
        Ok(Self {
            width,
            height,
            boundary,
            values: vec![0.0; area as usize],
            scratch: Vec::new(),
        })
    }
    pub fn width(&self) -> u32 {
        self.width
    }
    pub fn height(&self) -> u32 {
        self.height
    }
    /// Row-major values.
    pub fn values(&self) -> &[f64] {
        &self.values
    }
    pub fn get(&self, x: u32, y: u32) -> Option<f64> {
        (x < self.width && y < self.height).then(|| self.values[(y * self.width + x) as usize])
    }
    /// Add a finite amount to one cell.
    pub fn add(&mut self, x: u32, y: u32, amount: f64) -> Result<(), &'static str> {
        if x >= self.width || y >= self.height || !amount.is_finite() {
            return Err("invalid field deposit");
        }
        self.values[(y * self.width + x) as usize] += amount;
        Ok(())
    }
    pub fn total(&self) -> f64 {
        self.values.iter().sum()
    }
    /// Every cell keeps `1 - rate` of its value and passes `rate / 4` to each
    /// of its four neighbors. The total is conserved except with
    /// [`BoundaryCondition::Absorbing`], where the share sent outside is lost.
    pub fn diffuse(&mut self, rate: f64) -> Result<(), &'static str> {
        check_rate(rate)?;
        let (w, h) = (self.width, self.height);
        let mut next = std::mem::take(&mut self.scratch);
        next.clear();
        next.resize(self.values.len(), 0.0);
        let values = &self.values[..];
        let (keep, stride) = (1.0 - rate, w as usize);
        let share = |value: f64| value * rate / 4.0;
        let edge = |x: u32, y: u32| x == 0 || y == 0 || x == w - 1 || y == h - 1;
        // Inner cells only receive from themselves and their four neighbors.
        // The terms are added in the order of the source cells, so the sums are
        // bit-identical to scattering every cell in row-major order.
        for y in 1..h.saturating_sub(1) {
            let row = y as usize * stride;
            for i in row + 1..row + stride.saturating_sub(1) {
                next[i] = 0.0
                    + share(values[i - stride])
                    + share(values[i - 1])
                    + values[i] * keep
                    + share(values[i + 1])
                    + share(values[i + stride]);
            }
        }
        // Edge cells depend on the boundary: scatter into them from the two
        // outermost rings, which hold every cell that can reach an edge.
        for y in 0..h {
            let inner_row = y >= 2 && y + 2 < h;
            let skip = if inner_row {
                2..w.saturating_sub(2)
            } else {
                0..0
            };
            let columns = (0..skip.start.min(w)).chain(skip.end.max(skip.start)..w);
            for x in columns {
                let value = values[(y * w + x) as usize];
                if edge(x, y) {
                    next[(y * w + x) as usize] += value * keep;
                }
                for direction in Direction::ALL {
                    let (dx, dy) = direction.offset();
                    let nx = self.boundary.resolve(i64::from(x) + dx, w);
                    let ny = self.boundary.resolve(i64::from(y) + dy, h);
                    if let (Some(nx), Some(ny)) = (nx, ny)
                        && edge(nx, ny)
                    {
                        next[(ny * w + nx) as usize] += share(value);
                    }
                }
            }
        }
        self.scratch = std::mem::replace(&mut self.values, next);
        Ok(())
    }
    /// Multiply every value by `1 - rate`.
    pub fn evaporate(&mut self, rate: f64) -> Result<(), &'static str> {
        check_rate(rate)?;
        self.values.iter_mut().for_each(|v| *v *= 1.0 - rate);
        Ok(())
    }
}

fn check_rate(rate: f64) -> Result<(), &'static str> {
    if !(0.0..=1.0).contains(&rate) {
        return Err("rate must be between 0 and 1");
    }
    Ok(())
}

/// A repeating movement pattern at the end of a trajectory.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Cycle {
    /// Index of the first position from which the moves repeat.
    pub start: usize,
    pub period: usize,
    /// Net displacement over one period.
    pub shift: (i64, i64),
}

/// Positions visited by one agent, in order.
#[derive(Debug, Clone, Default)]
pub struct Trajectory {
    points: Vec<(i64, i64)>,
}

impl Trajectory {
    pub fn new() -> Self {
        Self::default()
    }
    pub fn push(&mut self, x: i64, y: i64) {
        self.points.push((x, y));
    }
    pub fn points(&self) -> &[(i64, i64)] {
        &self.points
    }
    pub fn len(&self) -> usize {
        self.points.len()
    }
    pub fn is_empty(&self) -> bool {
        self.points.is_empty()
    }
    /// Last position minus first position.
    pub fn displacement(&self) -> (i64, i64) {
        match (self.points.first(), self.points.last()) {
            (Some(a), Some(b)) => (b.0 - a.0, b.1 - a.1),
            _ => (0, 0),
        }
    }
    /// The shortest period, up to `max_period`, with which the moves at the end
    /// of the trajectory repeat at least three times. This describes the
    /// recorded positions only; it does not predict later behavior.
    pub fn cycle(&self, max_period: usize) -> Option<Cycle> {
        let moves: Vec<_> = self
            .points
            .windows(2)
            .map(|p| (p[1].0 - p[0].0, p[1].1 - p[0].1))
            .collect();
        let n = moves.len();
        (1..=max_period.min(n / 3)).find_map(|period| {
            let repeats = (period..n)
                .rev()
                .take_while(|&i| moves[i] == moves[i - period])
                .count();
            let start = n - repeats - period;
            (repeats >= 2 * period).then(|| Cycle {
                start,
                period,
                shift: (
                    self.points[n].0 - self.points[n - period].0,
                    self.points[n].1 - self.points[n - period].1,
                ),
            })
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn headings_and_boundaries() {
        for d in Direction::ALL {
            assert_eq!(d.right().left(), d);
            assert_eq!(d.reverse().reverse(), d);
            assert_eq!(Direction::from_index(d.index()), Some(d));
        }
        assert_eq!(Direction::from_index(4), None);
        use BoundaryCondition::*;
        let map = |b: BoundaryCondition| [-4, -1, 0, 2, 3, 7].map(|v| b.resolve(v, 3));
        assert_eq!(map(Periodic), [2, 2, 0, 2, 0, 1].map(Some));
        assert_eq!(map(Fixed), [0, 0, 0, 2, 2, 2].map(Some));
        assert_eq!(map(Reflective), [2, 0, 0, 2, 2, 1].map(Some));
        assert_eq!(map(Absorbing), [None, None, Some(0), Some(2), None, None]);
        assert_eq!(Periodic.resolve(0, 0), None);
        for (name, b) in ["periodic", "fixed", "reflective", "absorbing"]
            .into_iter()
            .zip([Periodic, Fixed, Reflective, Absorbing])
        {
            assert_eq!(BoundaryCondition::from_name(name), Ok(b));
        }
        assert!(BoundaryCondition::from_name("open").is_err());
    }

    #[test]
    fn sparse_grid_drops_default_cells() {
        let mut g = SparseGrid::<u8>::new();
        g.set(i64::MIN, 5, 2);
        g.set(1, 1, 3);
        assert_eq!(g.get(1, 1), 3);
        assert_eq!(g.get(9, 9), 0);
        assert_eq!(g.iter().next(), Some((i64::MIN, 5, 2)));
        g.set(1, 1, 0);
        assert_eq!(g.len(), 1);
        assert!(!g.is_empty());
    }

    #[test]
    fn diffusion_conserves_except_when_absorbing() {
        use BoundaryCondition::*;
        for boundary in [Periodic, Fixed, Reflective, Absorbing] {
            let mut f = Field2D::new(5, 4, boundary).unwrap();
            f.add(0, 0, 100.0).unwrap();
            for _ in 0..20 {
                f.diffuse(0.8).unwrap();
            }
            assert!(f.values().iter().all(|&v| v >= 0.0));
            if boundary == Absorbing {
                assert!(f.total() < 99.0);
            } else {
                assert!((f.total() - 100.0).abs() < 1e-9, "{boundary:?}");
            }
            let before = f.total();
            f.evaporate(0.25).unwrap();
            assert!((f.total() - 0.75 * before).abs() < 1e-9);
        }
        let mut f = Field2D::new(2, 2, Periodic).unwrap();
        assert!(f.diffuse(1.5).is_err());
        assert!(f.evaporate(f64::NAN).is_err());
        assert!(f.add(2, 0, 1.0).is_err());
        assert!(Field2D::new(0, 2, Periodic).is_err());
        assert_eq!(f.get(2, 0), None);
    }

    #[test]
    fn cycle_is_found_after_a_prefix() {
        let mut t = Trajectory::new();
        let (mut x, mut y) = (0, 0);
        t.push(x, y);
        for (dx, dy) in [(-1, 0), (-1, 0), (0, -1)]
            .into_iter()
            .chain([(1, 0), (0, 1)].into_iter().cycle().take(10))
        {
            x += dx;
            y += dy;
            t.push(x, y);
        }
        assert_eq!(
            t.cycle(10),
            Some(Cycle {
                start: 3,
                period: 2,
                shift: (1, 1)
            })
        );
        assert_eq!(t.cycle(1), None);
        assert_eq!(t.displacement(), (3, 4));
        assert_eq!(Trajectory::new().cycle(5), None);
    }
}
