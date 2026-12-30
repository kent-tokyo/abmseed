//! Neighbor search and sampling for `abmseed.bulk`.
//! Inputs are copied with the GIL held; the work runs without it.
use super::m;
use numpy::{PyArray1, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

fn invalid(message: &'static str) -> PyErr {
    PyValueError::new_err(message)
}

/// The most neighbor pairs returned (1 GiB of indices).
const MAX_PAIRS: usize = 1 << 27;

struct Cells {
    count: [usize; 2],
    low: [f64; 2],
    scale: [f64; 2],
}

impl Cells {
    fn of(&self, point: &[f64]) -> [usize; 2] {
        [0, 1].map(|a| (((point[a] - self.low[a]) * self.scale[a]) as usize).min(self.count[a] - 1))
    }
}

fn neighbors(
    points: &[f64],
    radius: f64,
    period: Option<[f64; 2]>,
) -> Result<(Vec<i64>, Vec<i64>), &'static str> {
    let n = points.len() / 2;
    let mut low = [0.0; 2];
    let mut span = [0.0; 2];
    for a in 0..2 {
        match period {
            Some(period) => span[a] = period[a],
            None => {
                let values = points.iter().skip(a).step_by(2);
                low[a] = values.clone().fold(f64::INFINITY, |m, &v| m.min(v));
                span[a] = values.fold(f64::NEG_INFINITY, |m, &v| m.max(v)) - low[a];
                if n == 0 {
                    (low[a], span[a]) = (0.0, 0.0);
                }
            }
        }
    }
    // Cells at least `radius` wide, and not many more cells than points.
    let most = (n as f64).sqrt().ceil().max(1.0);
    let count = [0, 1].map(|a| (span[a] / radius).floor().clamp(1.0, most) as usize);
    let scale = [0, 1].map(|a| {
        if span[a] > 0.0 {
            count[a] as f64 / span[a]
        } else {
            0.0
        }
    });
    let cells = Cells { count, low, scale };
    let wrapped: Vec<f64> = match period {
        Some(p) => points
            .iter()
            .enumerate()
            .map(|(i, v)| v.rem_euclid(p[i % 2]))
            .collect(),
        None => points.to_vec(),
    };
    let cell_of: Vec<usize> = wrapped
        .as_chunks::<2>()
        .0
        .iter()
        .map(|p| {
            let [x, y] = cells.of(p);
            y * count[0] + x
        })
        .collect();
    // Points sorted by cell (counting sort).
    let mut start = vec![0; count[0] * count[1] + 1];
    cell_of.iter().for_each(|&c| start[c + 1] += 1);
    for i in 1..start.len() {
        start[i] += start[i - 1];
    }
    let mut next = start.clone();
    let mut order = vec![0; n];
    for (i, &c) in cell_of.iter().enumerate() {
        order[next[c]] = i;
        next[c] += 1;
    }
    // The cell and its neighbors along one axis, each once.
    let around = |at: usize, axis: usize| {
        let size = count[axis];
        let mut out: Vec<usize> = match period {
            Some(_) => vec![(at + size - 1) % size, at, (at + 1) % size],
            None => (at.saturating_sub(1)..=(at + 1).min(size - 1)).collect(),
        };
        out.sort_unstable();
        out.dedup();
        out
    };
    let limit = radius * radius;
    let mut offsets = Vec::with_capacity(n + 1);
    offsets.push(0);
    let mut indices: Vec<i64> = Vec::new();
    for (i, point) in wrapped.as_chunks::<2>().0.iter().enumerate() {
        let [cx, cy] = cells.of(point);
        let first = indices.len();
        let columns = around(cx, 0);
        for y in around(cy, 1) {
            for &x in &columns {
                let c = y * count[0] + x;
                for &j in &order[start[c]..start[c + 1]] {
                    let mut distance = 0.0;
                    for a in 0..2 {
                        let mut d = (wrapped[2 * j + a] - point[a]).abs();
                        if let Some(p) = period {
                            d = d.min(p[a] - d);
                        }
                        distance += d * d;
                    }
                    if j != i && distance <= limit {
                        indices.push(j as i64);
                    }
                }
            }
        }
        if indices.len() > MAX_PAIRS {
            return Err("more than 2**27 neighbor pairs; use a smaller radius");
        }
        indices[first..].sort_unstable();
        offsets.push(indices.len() as i64);
    }
    Ok((offsets, indices))
}

type Pairs<'py> = (Bound<'py, PyArray1<i64>>, Bound<'py, PyArray1<i64>>);

/// Indices of the points within `radius` of each point.
#[pyfunction]
fn _bulk_radius_neighbors<'py>(
    py: Python<'py>,
    points: PyReadonlyArray2<'py, f64>,
    radius: f64,
    period: Option<[f64; 2]>,
) -> PyResult<Pairs<'py>> {
    if points.shape()[1] != 2 || points.shape()[0] > 1 << 26 {
        return Err(invalid(
            "points must have shape (n, 2) with n at most 2**26",
        ));
    }
    let points = points.as_slice()?.to_vec();
    if !points.iter().all(|v| v.is_finite()) || !(radius.is_finite() && radius > 0.0) {
        return Err(invalid("points must be finite and radius positive"));
    }
    if period.is_some_and(|p| p.iter().any(|&v| !(v.is_finite() && v >= 2.0 * radius))) {
        return Err(invalid(
            "periodic sizes must be finite and at least twice the radius",
        ));
    }
    let (offsets, indices) = py
        .detach(|| neighbors(&points, radius, period))
        .map_err(invalid)?;
    Ok((
        PyArray1::from_vec(py, offsets),
        PyArray1::from_vec(py, indices),
    ))
}

/// Running totals of non-negative numbers.
fn accumulate(values: &mut [f64]) -> PyResult<f64> {
    let mut total = 0.0;
    for value in values.iter_mut() {
        if value.is_nan() || *value < 0.0 {
            return Err(invalid("probabilities and weights must be non-negative"));
        }
        total += *value;
        *value = total;
    }
    Ok(total)
}

/// The first index whose running total exceeds a uniform draw.
fn pick(cumulative: &[f64], draw: u64) -> i64 {
    let total = cumulative[cumulative.len() - 1];
    // Uniform in [0, total) from the top 53 bits; rounding can reach the total,
    // which goes to the last entry that adds anything.
    let u = (draw >> 11) as f64 / (1u64 << 53) as f64 * total;
    let at = cumulative.partition_point(|&c| c <= u);
    if at < cumulative.len() {
        at as i64
    } else {
        cumulative.partition_point(|&c| c < total) as i64
    }
}

/// An index drawn in proportion to the weights, one for each ID.
#[pyfunction]
fn _bulk_weighted_samples<'py>(
    py: Python<'py>,
    weights: PyReadonlyArray1<'py, f64>,
    seed: u64,
    tick: u64,
    ids: PyReadonlyArray1<'py, i64>,
    stream: u32,
) -> PyResult<Bound<'py, PyArray1<i64>>> {
    let mut cumulative = weights.as_slice()?.to_vec();
    let total = accumulate(&mut cumulative)?;
    if total <= 0.0 || !total.is_finite() {
        return Err(invalid("weights must have a positive finite sum"));
    }
    let ids = super::bulk::agent_ids(ids.as_slice()?)?;
    let out = py.detach(|| {
        m::draw_many(seed, tick, &ids, stream)
            .into_iter()
            .map(|draw| pick(&cumulative, draw))
            .collect()
    });
    Ok(PyArray1::from_vec(py, out))
}

/// The next state of each agent, drawn from the row of its current state.
#[pyfunction]
fn _bulk_transition<'py>(
    py: Python<'py>,
    states: PyReadonlyArray1<'py, i64>,
    matrix: PyReadonlyArray2<'py, f64>,
    seed: u64,
    tick: u64,
    ids: PyReadonlyArray1<'py, i64>,
    stream: u32,
) -> PyResult<Bound<'py, PyArray1<i64>>> {
    let size = matrix.shape()[0];
    if size == 0 || matrix.shape()[1] != size || size > 4096 {
        return Err(invalid("matrix must be square with 1 to 4096 states"));
    }
    let mut cumulative = matrix.as_slice()?.to_vec();
    for row in cumulative.chunks_exact_mut(size) {
        let total = accumulate(row)?;
        if total.is_nan() || (total - 1.0).abs() > 1e-9 {
            return Err(invalid("every row must sum to 1"));
        }
    }
    let states = states.as_slice()?.to_vec();
    let ids = super::bulk::agent_ids(ids.as_slice()?)?;
    if states.len() != ids.len() || states.iter().any(|&s| s < 0 || s >= size as i64) {
        return Err(invalid("give one state in [0, len(matrix)) per ID"));
    }
    let out = py.detach(|| {
        let draws = m::draw_many(seed, tick, &ids, stream);
        states
            .iter()
            .zip(draws)
            .map(|(&state, draw)| pick(&cumulative[state as usize * size..][..size], draw))
            .collect()
    });
    Ok(PyArray1::from_vec(py, out))
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    for f in [
        wrap_pyfunction!(_bulk_weighted_samples, module)?,
        wrap_pyfunction!(_bulk_radius_neighbors, module)?,
        wrap_pyfunction!(_bulk_transition, module)?,
    ] {
        module.add_function(f)?;
    }
    Ok(())
}
