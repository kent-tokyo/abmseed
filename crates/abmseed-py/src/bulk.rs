//! Array operations for user-written models. The public API is `abmseed.bulk`.
//!
//! Inputs are NumPy arrays read with the GIL held, so no other Python thread
//! can change them while they are read. Functions that only need a copy of
//! their input release the GIL to compute; `_bulk_move` writes in place and
//! keeps it.
use super::{m, value};
use numpy::{
    PyArray1, PyArray2, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyReadwriteArray1,
    PyUntypedArrayMethods,
};
use pyo3::{exceptions::PyValueError, prelude::*};
use std::cmp::Reverse;

type Counts<'py> = (Bound<'py, PyArray2<u8>>, Bound<'py, PyArray2<u8>>);

fn error<T>(message: &'static str) -> PyResult<T> {
    Err(PyValueError::new_err(message))
}

/// The grid with a one-cell border: wrapped around if periodic, else zero.
fn padded(cells: &[u8], width: usize, height: usize, periodic: bool) -> Vec<u8> {
    let stride = width + 2;
    let mut out = vec![0; stride * (height + 2)];
    for y in 0..height {
        let row = &cells[y * width..(y + 1) * width];
        let start = (y + 1) * stride;
        out[start + 1..start + 1 + width].copy_from_slice(row);
        if periodic {
            out[start] = row[width - 1];
            out[start + width + 1] = row[0];
        }
    }
    if periodic {
        out.copy_within(height * stride..(height + 1) * stride, 0);
        out.copy_within(stride..2 * stride, (height + 1) * stride);
    }
    out
}

/// Sum `f(own, neighbor)` over the 8 (Moore) or 4 neighbors of every cell.
fn tally(pad: &[u8], width: usize, moore: bool, out: &mut [u8], f: impl Fn(u8, u8) -> bool + Copy) {
    let stride = width + 2;
    for (y, out) in out.chunks_exact_mut(width).enumerate() {
        let start = (y + 1) * stride;
        let above = &pad[start - stride..start];
        let row = &pad[start..start + stride];
        let below = &pad[start + stride..start + 2 * stride];
        for (x, out) in out.iter_mut().enumerate() {
            let own = row[x + 1];
            let n = |v: u8| u8::from(f(own, v));
            let mut sum = n(above[x + 1]) + n(row[x]) + n(row[x + 2]) + n(below[x + 1]);
            if moore {
                sum += n(above[x]) + n(above[x + 2]) + n(below[x]) + n(below[x + 2]);
            }
            *out = sum;
        }
    }
}

fn shape(grid: &PyReadonlyArray2<'_, u8>, periodic: bool) -> PyResult<(usize, usize)> {
    let (height, width) = (grid.shape()[0], grid.shape()[1]);
    let least = if periodic { 3 } else { 1 };
    if width < least || height < least {
        return error("grid is too small: periodic grids need at least 3 by 3 cells");
    }
    Ok((width, height))
}

/// `(same, occupied)` neighbor counts of every cell; 0 marks an empty cell.
#[pyfunction]
fn _bulk_neighbor_counts<'py>(
    py: Python<'py>,
    grid: PyReadonlyArray2<'py, u8>,
    periodic: bool,
    moore: bool,
) -> PyResult<Counts<'py>> {
    let (width, height) = shape(&grid, periodic)?;
    let pad = padded(grid.as_slice()?, width, height, periodic);
    let (same, occupied) = py.detach(|| {
        let mut same = vec![0; width * height];
        let mut occupied = vec![0; width * height];
        tally(&pad, width, moore, &mut same, |own, v| own != 0 && v == own);
        tally(&pad, width, moore, &mut occupied, |_, v| v != 0);
        (same, occupied)
    });
    Ok((
        PyArray1::from_vec(py, same).reshape([height, width])?,
        PyArray1::from_vec(py, occupied).reshape([height, width])?,
    ))
}

/// Neighbors of every cell equal to `state`, or nonzero when `state` is None.
#[pyfunction]
fn _bulk_count_neighbors<'py>(
    py: Python<'py>,
    grid: PyReadonlyArray2<'py, u8>,
    state: Option<u8>,
    periodic: bool,
    moore: bool,
) -> PyResult<Bound<'py, PyArray2<u8>>> {
    let (width, height) = shape(&grid, periodic)?;
    if state == Some(0) && !periodic {
        return error("state 0 needs a periodic grid: the border is filled with zeros");
    }
    let pad = padded(grid.as_slice()?, width, height, periodic);
    let out = py.detach(|| {
        let mut out = vec![0; width * height];
        match state {
            Some(state) => tally(&pad, width, moore, &mut out, |_, v| v == state),
            None => tally(&pad, width, moore, &mut out, |_, v| v != 0),
        }
        out
    });
    PyArray1::from_vec(py, out).reshape([height, width])
}

pub(crate) fn agent_ids(ids: &[i64]) -> PyResult<Vec<u32>> {
    ids.iter()
        .map(|&id| u32::try_from(id))
        .collect::<Result<_, _>>()
        .map_err(|_| PyValueError::new_err("agent IDs must be in 0..2**32"))
}

/// `abmseed.random_draw` for every ID.
#[pyfunction]
fn _bulk_draws<'py>(
    py: Python<'py>,
    seed: u64,
    tick: u64,
    ids: PyReadonlyArray1<'py, i64>,
    stream: u32,
) -> PyResult<Bound<'py, PyArray1<u64>>> {
    let ids = agent_ids(ids.as_slice()?)?;
    let draws = py.detach(|| m::draw_many(seed, tick, &ids, stream));
    Ok(PyArray1::from_vec(py, draws))
}

/// `abmseed.random_sample` for every ID.
#[pyfunction]
fn _bulk_samples<'py>(
    py: Python<'py>,
    seed: u64,
    tick: u64,
    ids: PyReadonlyArray1<'py, i64>,
    stream: u32,
    bound: u32,
) -> PyResult<Bound<'py, PyArray1<u32>>> {
    let ids = agent_ids(ids.as_slice()?)?;
    let samples = value(py.detach(|| m::sample_many(seed, tick, &ids, stream, bound)))?;
    Ok(PyArray1::from_vec(py, samples))
}

/// One winner per target: the highest priority, then the earliest agent.
/// A negative target means the agent does not move.
#[pyfunction]
fn _bulk_resolve<'py>(
    py: Python<'py>,
    targets: PyReadonlyArray1<'py, i64>,
    priorities: PyReadonlyArray1<'py, u64>,
) -> PyResult<Bound<'py, PyArray1<bool>>> {
    let (targets, priorities) = (targets.as_slice()?, priorities.as_slice()?);
    if targets.len() != priorities.len() {
        return error("targets and priorities must have the same length");
    }
    Ok(PyArray1::from_vec(py, resolve_winners(targets, priorities)))
}

/// Targets up to this index use a table instead of sorting (64 MiB at most).
const TABLE_TARGETS: i64 = 1 << 24;

fn resolve_winners(targets: &[i64], priorities: &[u64]) -> Vec<bool> {
    let mut winners = vec![false; targets.len()];
    let largest = targets.iter().copied().max().unwrap_or(-1);
    let movers = targets
        .iter()
        .enumerate()
        .filter(|(_, target)| **target >= 0);
    if largest < TABLE_TARGETS && targets.len() < u32::MAX as usize {
        let mut best = vec![u32::MAX; (largest + 1).max(0) as usize];
        for (agent, &target) in movers {
            let slot = &mut best[target as usize];
            if *slot == u32::MAX || priorities[agent] > priorities[*slot as usize] {
                *slot = agent as u32;
            }
        }
        for agent in best.into_iter().filter(|&a| a != u32::MAX) {
            winners[agent as usize] = true;
        }
    } else {
        let mut order: Vec<_> = movers
            .map(|(agent, &target)| (target, Reverse(priorities[agent]), agent))
            .collect();
        order.sort_unstable();
        let mut previous = -1;
        for (target, _, agent) in order {
            winners[agent] = target != previous;
            previous = target;
        }
    }
    winners
}

/// Move the winning agents' values from `positions` to `targets`, updating
/// both arrays. Every move is checked against the grid as it was before the
/// call, so the result does not depend on the order of the agents. Nothing
/// changes if anything is invalid.
#[pyfunction]
fn _bulk_move(
    mut cells: PyReadwriteArray1<'_, u8>,
    mut positions: PyReadwriteArray1<'_, i64>,
    targets: PyReadonlyArray1<'_, i64>,
    winners: PyReadonlyArray1<'_, bool>,
) -> PyResult<usize> {
    let (cells, positions) = (cells.as_slice_mut()?, positions.as_slice_mut()?);
    let (targets, winners) = (targets.as_slice()?, winners.as_slice()?);
    if targets.len() != positions.len() || winners.len() != positions.len() {
        return error("positions, targets and winners must have the same length");
    }
    let length = cells.len();
    let cell = |i: i64| usize::try_from(i).ok().filter(|&i| i < length);
    // Cells already claimed: by an agent standing there, or as a destination.
    let mut claimed = vec![false; length];
    for &position in positions.iter() {
        let Some(at) = cell(position) else {
            return error("a position is outside the grid");
        };
        if cells[at] == 0 || std::mem::replace(&mut claimed[at], true) {
            return error("every agent must be on its own occupied cell");
        }
    }
    let mut moves = Vec::new();
    for agent in (0..positions.len()).filter(|&a| winners[a]) {
        let Some(to) = cell(targets[agent]) else {
            return error("a target is outside the grid");
        };
        if cells[to] != 0 || std::mem::replace(&mut claimed[to], true) {
            return error("every move must go to a distinct cell that is empty before the call");
        }
        moves.push((agent, to));
    }
    for &(agent, to) in &moves {
        cells.swap(positions[agent] as usize, to);
        positions[agent] = to as i64;
    }
    Ok(moves.len())
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    for f in [
        wrap_pyfunction!(_bulk_neighbor_counts, module)?,
        wrap_pyfunction!(_bulk_count_neighbors, module)?,
        wrap_pyfunction!(_bulk_draws, module)?,
        wrap_pyfunction!(_bulk_samples, module)?,
        wrap_pyfunction!(_bulk_resolve, module)?,
        wrap_pyfunction!(_bulk_move, module)?,
    ] {
        module.add_function(f)?;
    }
    Ok(())
}
