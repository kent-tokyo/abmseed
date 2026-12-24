//! Row-wise traversal of row-major grids, parallel for large grids.

/// Call `f(y, row)` for every row and add up what it returns. With the
/// `parallel` feature, large grids use the rayon thread pool; `f` must depend
/// only on `y` and shared state, so results do not depend on the threads.
pub(crate) fn sum_rows_mut<T: Send>(
    cells: &mut [T],
    width: usize,
    parallel: bool,
    f: impl Fn(usize, &mut [T]) -> (u32, u32) + Sync + Send,
) -> (u32, u32) {
    let add = |a: (u32, u32), b: (u32, u32)| (a.0 + b.0, a.1 + b.1);
    #[cfg(feature = "parallel")]
    if parallel && cells.len() >= crate::PARALLEL_MIN {
        use rayon::prelude::*;
        return cells
            .par_chunks_mut(width)
            .enumerate()
            .map(|(y, row)| f(y, row))
            .reduce(|| (0, 0), add);
    }
    #[cfg(not(feature = "parallel"))]
    let _ = parallel;
    cells
        .chunks_mut(width)
        .enumerate()
        .map(|(y, row)| f(y, row))
        .fold((0, 0), add)
}

/// The rows above, at and below `y` on a torus of `cells.len() / width` rows.
#[inline]
pub(crate) fn around<T>(cells: &[T], width: usize, y: usize) -> [&[T]; 3] {
    let height = cells.len() / width;
    let row = |y: usize| &cells[y * width..(y + 1) * width];
    [
        row(if y == 0 { height - 1 } else { y - 1 }),
        row(y),
        row(if y + 1 == height { 0 } else { y + 1 }),
    ]
}

/// The columns left of, at and right of `x` on a torus of `width` columns.
#[inline]
pub(crate) fn columns(x: usize, width: usize) -> [usize; 3] {
    [
        if x == 0 { width - 1 } else { x - 1 },
        x,
        if x + 1 == width { 0 } else { x + 1 },
    ]
}
