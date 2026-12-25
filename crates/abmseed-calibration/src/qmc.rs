//! Scrambled Sobol sequences (Joe and Kuo 2008) with nested uniform
//! scrambling (Owen 1995).
use abmseed_core::draw;

use crate::sobol_directions::DIRECTIONS;

const STREAM_SCRAMBLE: u32 = 0x5153_0000;

/// Largest dimension of the sequence.
pub(crate) const MAX_DIMENSIONS: usize = DIRECTIONS.len();

fn direction_numbers(dimension: usize) -> [u32; 32] {
    let mut v = [0u32; 32];
    if dimension == 0 {
        for (j, v) in v.iter_mut().enumerate() {
            *v = 1 << (31 - j);
        }
        return v;
    }
    let (polynomial, initial) = DIRECTIONS[dimension];
    let degree = initial.len();
    let mut m = [0u32; 32];
    m[..degree].copy_from_slice(initial);
    for j in degree..32 {
        let mut next = m[j - degree] ^ (m[j - degree] << degree);
        for i in 1..degree {
            if polynomial >> (degree - i) & 1 == 1 {
                next ^= m[j - i] << i;
            }
        }
        m[j] = next;
    }
    for j in 0..32 {
        v[j] = m[j] << (31 - j);
    }
    v
}

/// The first `n` points of one coordinate, in Gray code order (the order of
/// `scipy.stats.qmc.Sobol`), as 32-bit binary fractions.
fn coordinate(dimension: usize, n: u32) -> impl Iterator<Item = u32> {
    let v = direction_numbers(dimension);
    let mut x = 0;
    (0..n).map(move |i| {
        if i > 0 {
            x ^= v[i.trailing_zeros() as usize];
        }
        x
    })
}

/// Flip every bit of `x` by a coin that depends on the bits above it, which
/// keeps the net structure and makes each point uniform.
fn scramble(x: u32, seed: u64, dimension: u32) -> u32 {
    (0..32).fold(x, |out, bit| {
        let prefix = u64::from(x) >> (bit + 1);
        let coin = draw(seed, prefix, dimension * 32 + bit, STREAM_SCRAMBLE) & 1;
        out ^ (coin as u32) << bit
    })
}

/// `n` scrambled points in `[0, 1)^dimensions`, one `Vec` per point.
/// `dimensions` must not exceed [`MAX_DIMENSIONS`].
pub(crate) fn scrambled_points(dimensions: usize, n: u32, seed: u64) -> Vec<Vec<f64>> {
    let mut points = vec![Vec::with_capacity(dimensions); n as usize];
    for d in 0..dimensions {
        for (point, x) in points.iter_mut().zip(coordinate(d, n)) {
            let y = scramble(x, seed, d as u32);
            point.push((f64::from(y) + 0.5) / 4_294_967_296.0);
        }
    }
    points
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Reference values from `scipy.stats.qmc.Sobol(d=64, scramble=False,
    /// bits=32).random(1024)` times 2^32.
    #[test]
    fn unscrambled_points_match_scipy() {
        for (dimension, expected, checksum) in [
            (
                0,
                [
                    0, 2147483648, 3221225472, 1073741824, 1610612736, 3758096384, 2684354560,
                    536870912,
                ],
                1126448588914688,
            ),
            (
                1,
                [
                    0, 2147483648, 1073741824, 3221225472, 1610612736, 3758096384, 536870912,
                    2684354560,
                ],
                1127548100542464,
            ),
            (
                2,
                [
                    0, 2147483648, 1073741824, 3221225472, 2684354560, 536870912, 3758096384,
                    1610612736,
                ],
                1126998344728576,
            ),
            (
                7,
                [
                    0, 2147483648, 3221225472, 1073741824, 3758096384, 1610612736, 536870912,
                    2684354560,
                ],
                1126448588914688,
            ),
            (
                31,
                [
                    0, 2147483648, 1073741824, 3221225472, 536870912, 2684354560, 1610612736,
                    3758096384,
                ],
                1126448588914688,
            ),
            (
                63,
                [
                    0, 2147483648, 3221225472, 1073741824, 536870912, 2684354560, 3758096384,
                    1610612736,
                ],
                1126448588914688,
            ),
        ] {
            let points: Vec<u32> = coordinate(dimension, 1024).collect();
            assert_eq!(&points[..8], &expected, "dimension {dimension}");
            let sum = points.iter().enumerate().fold(0u64, |h, (i, &x)| {
                h.wrapping_add(u64::from(x).wrapping_mul(i as u64 + 1))
            });
            assert_eq!(sum, checksum, "dimension {dimension}");
        }
    }

    #[test]
    fn scrambling_keeps_every_coordinate_stratified() {
        let points = scrambled_points(MAX_DIMENSIONS, 256, 5);
        for d in 0..MAX_DIMENSIONS {
            let mut bins: Vec<usize> = points.iter().map(|p| (p[d] * 256.0) as usize).collect();
            bins.sort_unstable();
            assert_eq!(bins, (0..256).collect::<Vec<_>>(), "dimension {d}");
        }
        assert_ne!(points, scrambled_points(MAX_DIMENSIONS, 256, 6));
    }
}
