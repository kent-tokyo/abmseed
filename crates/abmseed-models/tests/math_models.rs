//! Sandpile, epidemic and preferential attachment against exact results.
use abmseed_models::{Epidemic, Model, PreferentialAttachment, Sandpile};
use std::collections::HashSet;

#[test]
fn sandpile_recurrent_states_match_the_matrix_tree_count() {
    // Dhar: the recurrent states number det(Laplacian), 192 on a 2x2 table.
    let mut seen = HashSet::from([vec![3_u8; 4]]);
    let mut queue = vec![vec![3_u8; 4]];
    while let Some(state) = queue.pop() {
        for cell in 0..4 {
            let mut pile = Sandpile::from_heights(2, 2, state.clone(), 0).unwrap();
            pile.add_grain(cell).unwrap();
            if seen.insert(pile.snapshot()) {
                queue.push(pile.snapshot());
            }
        }
    }
    assert_eq!(seen.len(), 192);
}

#[test]
fn sandpile_is_abelian_and_conserves_grains() {
    let start: Vec<u8> = (0..30).map(|i| (i * 7 % 4) as u8).collect();
    let total: u64 = start.iter().map(|&h| u64::from(h)).sum();
    let cells = [0_u32, 7, 14, 14, 29, 3, 7, 7];
    let mut forward = Sandpile::from_heights(6, 5, start.clone(), 0).unwrap();
    let mut backward = Sandpile::from_heights(6, 5, start, 0).unwrap();
    for &cell in &cells {
        forward.add_grain(cell).unwrap();
    }
    for &cell in cells.iter().rev() {
        backward.add_grain(cell).unwrap();
    }
    assert_eq!(forward.snapshot(), backward.snapshot());
    let stats = forward.observe();
    assert_eq!(stats.grains + stats.lost, total + cells.len() as u64);
    assert!(forward.add_grain(30).is_err());
    assert!(Sandpile::new(0, 3, 0).is_err());
    assert!(Sandpile::from_heights(1, 1, vec![4], 0).is_err());
}

/// Mean topplings per grain in the stationary state: the average over the
/// added site of the row sums of the inverse Laplacian.
fn exact_mean_avalanche(width: usize, height: usize) -> f64 {
    let n = width * height;
    // Solve Laplacian * u = 1; the Laplacian is symmetric.
    let mut a = vec![vec![0.0_f64; n + 1]; n];
    for (i, row) in a.iter_mut().enumerate() {
        row[i] = 4.0;
        row[n] = 1.0;
        for (j, value) in row.iter_mut().take(n).enumerate() {
            let (dx, dy) = (
                (i % width).abs_diff(j % width),
                (i / width).abs_diff(j / width),
            );
            if dx + dy == 1 {
                *value = -1.0;
            }
        }
    }
    for column in 0..n {
        for row in 0..n {
            if row != column {
                let factor = a[row][column] / a[column][column];
                let pivot = a[column].clone();
                for (value, p) in a[row].iter_mut().zip(pivot).skip(column) {
                    *value -= factor * p;
                }
            }
        }
    }
    (0..n).map(|i| a[i][n] / a[i][i]).sum::<f64>() / n as f64
}

#[test]
fn sandpile_mean_avalanche_matches_dhar() {
    assert!((exact_mean_avalanche(2, 2) - 0.5).abs() < 1e-12);
    let mut pile = Sandpile::new(8, 8, 5).unwrap();
    pile.run(2_000);
    let rounds = 200_000;
    let mut total = 0;
    for _ in 0..rounds {
        pile.step();
        total += pile.observe().avalanche;
    }
    let mean = total as f64 / f64::from(rounds);
    let exact = exact_mean_avalanche(8, 8);
    assert!((mean / exact - 1.0).abs() < 0.02, "{mean} vs {exact}");
}

#[test]
fn epidemic_final_size_matches_reed_frost() {
    // On a 3x3 torus every pair is adjacent, so recovery 1 gives Reed-Frost.
    const P: f64 = 0.15;
    let choose = |n: usize, k: usize| (0..k).fold(1.0, |c, i| c * (n - i) as f64 / (i + 1) as f64);
    // probability[s][i] of s susceptible and i infected.
    let mut probability = [[0.0_f64; 10]; 10];
    probability[8][1] = 1.0;
    let mut exact = [0.0_f64; 10];
    for s in (0..=8_usize).rev() {
        for i in (1..=9 - s).rev() {
            let mass = probability[s][i];
            let infect = 1.0 - (1.0 - P).powi(i as i32);
            for k in 0..=s {
                let q = choose(s, k) * infect.powi(k as i32) * (1.0 - infect).powi((s - k) as i32);
                if k == 0 {
                    exact[9 - s] += mass * q;
                } else {
                    probability[s - k][k] += mass * q;
                }
            }
        }
    }
    let runs = 40_000_u32;
    let mut counts = [0_u32; 10];
    for seed in 0..runs {
        let mut town = Epidemic::new(3, 3, 1, P, 1.0, 0.0, u64::from(seed)).unwrap();
        while town.observe().infected > 0 {
            town.step();
        }
        counts[town.observe().recovered as usize] += 1;
    }
    for size in 1..10 {
        let estimate = f64::from(counts[size]) / f64::from(runs);
        let error = (exact[size] * (1.0 - exact[size]) / f64::from(runs)).sqrt();
        assert!(
            (estimate - exact[size]).abs() <= 4.0 * error + 1e-12,
            "size {size}: {estimate} vs {}",
            exact[size]
        );
    }
}

#[test]
fn epidemic_counts_and_waning_are_consistent() {
    let mut town = Epidemic::new(20, 15, 5, 0.3, 0.2, 0.05, 3).unwrap();
    for _ in 0..100 {
        let before = town.snapshot().to_vec();
        town.step();
        let stats = town.observe();
        assert_eq!(stats.susceptible + stats.infected + stats.recovered, 300);
        for (&old, &new) in before.iter().zip(town.snapshot()) {
            assert!(new == old || new == (old + 1) % 3);
        }
    }
    let mut still = Epidemic::new(5, 5, 3, 0.0, 0.0, 0.0, 1).unwrap();
    assert_eq!(still.run(10).infected, 3);
    assert!(Epidemic::new(5, 5, 26, 0.1, 0.1, 0.0, 0).is_err());
    assert!(Epidemic::new(5, 5, 1, 1.5, 0.1, 0.0, 0).is_err());
    assert!(Epidemic::from_states(3, 3, vec![3; 9], 0.1, 0.1, 0.0, 0).is_err());
}

#[test]
fn preferential_attachment_degrees_follow_the_exact_recursion() {
    // With one edge per newcomer the expected degree counts obey a linear recursion.
    const NODES: u32 = 12;
    let mut expected = [0.0_f64; NODES as usize];
    expected[1] = 2.0;
    for nodes in 2..NODES {
        let total = f64::from(2 * (nodes - 1));
        let mut next = expected;
        for k in 1..NODES as usize - 1 {
            let moved = expected[k] * k as f64 / total;
            next[k] -= moved;
            next[k + 1] += moved;
        }
        next[1] += 1.0;
        expected = next;
    }
    let runs = 20_000;
    let mut sum = [0.0_f64; NODES as usize];
    let mut squares = [0.0_f64; NODES as usize];
    for seed in 0..runs {
        let mut net = PreferentialAttachment::new(NODES, 1, seed).unwrap();
        net.run(NODES);
        let mut counts = [0.0_f64; NODES as usize];
        for &d in net.degrees() {
            counts[d as usize] += 1.0;
        }
        for k in 0..NODES as usize {
            sum[k] += counts[k];
            squares[k] += counts[k] * counts[k];
        }
    }
    for k in 1..6 {
        let mean = sum[k] / runs as f64;
        let error = ((squares[k] / runs as f64 - mean * mean) / runs as f64).sqrt();
        assert!(
            (mean - expected[k]).abs() < 4.0 * error,
            "degree {k}: {mean} vs {}",
            expected[k]
        );
    }
}

#[test]
fn preferential_attachment_builds_a_simple_graph() {
    let mut net = PreferentialAttachment::new(500, 3, 8).unwrap();
    let stats = net.run(1_000);
    assert_eq!((stats.nodes, stats.tick), (500, 496));
    assert_eq!(stats.edges, 6 + 3 * 496);
    let mut seen = HashSet::new();
    for edge in net.edges().as_chunks::<2>().0 {
        assert!(edge[0] != edge[1] && seen.insert((edge[0].min(edge[1]), edge[0].max(edge[1]))));
    }
    let total: u64 = net.degrees().iter().map(|&d| u64::from(d)).sum();
    assert_eq!(total, 2 * stats.edges);
    assert_eq!(stats.max_degree, *net.degrees().iter().max().unwrap());
    assert!(PreferentialAttachment::new(3, 3, 0).is_err());
    assert!(PreferentialAttachment::new(10, 0, 0).is_err());
}
