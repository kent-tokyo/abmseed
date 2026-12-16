//! Large models: the parallel paths (feature `parallel`, at least 65,536
//! cells or agents) follow the same transitions as an independent serial
//! reference, and the size limits are enforced.
use abmseed_models::{
    Exchange, Ising, MAX_CELLS, Model, Percolation, RandomWalk, Schelling, Voter, draw, sample,
};

const W: u32 = 256;
const H: u32 = 288; // 73,728 cells: above the parallel threshold

fn moore(cell: u32) -> [u32; 8] {
    let (x, y) = (cell % W, cell / W);
    let mut out = [0; 8];
    let mut i = 0;
    for dy in [H - 1, 0, 1] {
        for dx in [W - 1, 0, 1] {
            if (dx, dy) != (0, 0) {
                out[i] = (y + dy) % H * W + (x + dx) % W;
                i += 1;
            }
        }
    }
    out
}

#[test]
fn large_voter_matches_reference() {
    let mut model = Voter::new(W, H, 50, 9).unwrap();
    let mut opinions = model.snapshot().to_vec();
    // The model's neighbour order is Grid::neighbors; check the reference agrees.
    let grid = abmseed_models::Grid::new(W, H).unwrap();
    assert_eq!(grid.neighbors(W + 1).unwrap(), moore(W + 1));
    for tick in 0..3u64 {
        opinions = (0..W * H)
            .map(|c| opinions[moore(c)[sample(9, tick, c, 11, 8) as usize] as usize])
            .collect();
        model.step();
        assert_eq!(model.snapshot(), &opinions[..], "tick {tick}");
    }
}

#[test]
fn large_ising_matches_reference() {
    let (t, h) = (2.3, 0.1);
    let mut model = Ising::new(W, H, t, h, 4).unwrap();
    let mut spins = model.snapshot().to_vec();
    let up = |sum: i32| 1.0 / (1.0 + (-2.0 * (f64::from(sum) + h) / t).exp());
    for tick in 0..3u64 {
        for parity in 0..2 {
            for c in 0..W * H {
                let (x, y) = (c % W, c / W);
                if (x + y) % 2 != parity {
                    continue;
                }
                let sum: i32 = [
                    (y + H - 1) % H * W + x,
                    y * W + (x + W - 1) % W,
                    y * W + (x + 1) % W,
                    (y + 1) % H * W + x,
                ]
                .iter()
                .map(|&j| i32::from(spins[j as usize]))
                .sum();
                let u = (draw(4, tick, c, 12) >> 11) as f64 / (1u64 << 53) as f64;
                spins[c as usize] = if u < up(sum) { 1 } else { -1 };
            }
        }
        model.step();
        assert_eq!(model.snapshot(), &spins[..], "tick {tick}");
    }
}

#[test]
fn large_random_walk_matches_reference() {
    let n = 70_000u32;
    let mut model = RandomWalk::new(n, 3, 2).unwrap();
    let mut pos = vec![0i64; (n * 3) as usize];
    for tick in 0..3u64 {
        for w in 0..n {
            let k = sample(2, tick, w, 10, 6) as usize;
            pos[w as usize * 3 + k / 2] += if k.is_multiple_of(2) { 1 } else { -1 };
        }
        model.step();
        assert_eq!(model.positions(), &pos[..], "tick {tick}");
    }
}

#[test]
fn large_exchange_matches_reference() {
    let n = 70_000u32;
    let mut model = Exchange::new(n, 2, 3).unwrap();
    let mut b = vec![10u64; n as usize];
    for tick in 0..12u64 {
        let mut incoming = vec![0u64; n as usize];
        for i in 0..n {
            if b[i as usize] >= 2 {
                let k = sample(3, tick, i, 4, n - 1);
                incoming[(k + u32::from(k >= i)) as usize] += 1;
                b[i as usize] -= 1;
            }
        }
        for (x, g) in b.iter_mut().zip(incoming) {
            *x += g;
        }
        model.step();
        assert_eq!(model.balances(), &b[..], "tick {tick}");
    }
    assert_eq!(model.balances().iter().sum::<u64>(), 10 * u64::from(n));
}

#[test]
fn limits_are_two_to_the_26() {
    assert_eq!(MAX_CELLS, 67_108_864);
    let over = (8192, 8193);
    assert!(Schelling::new(over.0, over.1, 50, 30, 0).is_err());
    assert!(Voter::new(over.0, over.1, 50, 0).is_err());
    assert!(Ising::new(8192, 8194, 2.0, 0.0, 0).is_err());
    assert!(Percolation::new(over.0, over.1, 0).is_err());
    assert!(RandomWalk::new(MAX_CELLS + 1, 1, 0).is_err());
    assert!(Exchange::new(MAX_CELLS + 1, 1, 0).is_err());
    // Sizes above the former 2^22 limit are accepted.
    assert!(RandomWalk::new((1 << 22) + 1, 1, 0).is_ok());
    assert!(Percolation::new(4096, 2048, 0).is_ok());
}
