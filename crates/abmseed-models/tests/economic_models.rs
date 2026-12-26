//! Double auction, herding and the spatial dilemma against exact results.
use abmseed_models::{DoubleAuction, Herding, Model, SpatialDilemma};

/// Best total gain over every way of matching buyers to sellers.
fn best_matching(values: &[u32], costs: &[u32], used: u32) -> u64 {
    let Some((&value, rest)) = values.split_first() else {
        return 0;
    };
    let mut best = best_matching(rest, costs, used);
    for (i, &cost) in costs.iter().enumerate() {
        if used & (1 << i) == 0 && value > cost {
            best = best.max(u64::from(value - cost) + best_matching(rest, costs, used | (1 << i)));
        }
    }
    best
}

#[test]
fn auction_maximum_surplus_matches_exhaustive_matching() {
    for seed in 0..300 {
        let mut market = DoubleAuction::new(5, 4, 30, true, seed).unwrap();
        let exact = best_matching(market.values(), market.costs(), 0);
        let stats = market.run(2_000);
        assert_eq!(stats.max_surplus, exact);
        assert!(stats.surplus >= 0 && stats.surplus as u64 <= exact);
        assert!(market.prices().len() <= 4);
    }
}

#[test]
fn budget_constrained_zero_intelligence_traders_are_efficient() {
    // Gode and Sunder: the market institution alone yields most of the surplus
    // when traders cannot trade at a loss.
    let mean = |budget| {
        let runs = 200;
        (0..runs)
            .map(|seed| {
                let mut market = DoubleAuction::new(20, 20, 200, budget, seed).unwrap();
                market.run(20_000).efficiency
            })
            .sum::<f64>()
            / f64::from(runs as u32)
    };
    let (constrained, free) = (mean(true), mean(false));
    assert!(constrained > 0.9, "{constrained}");
    assert!(free < 0.5, "{free}");
    assert!(DoubleAuction::new(0, 1, 10, true, 0).is_err());
    assert!(DoubleAuction::new(1, 1, 0, true, 0).is_err());
    assert!(DoubleAuction::from_values(vec![11], vec![1], 10, true, 0).is_err());
}

#[test]
fn herding_follows_the_exact_birth_death_chain() {
    const N: usize = 10;
    let (spontaneous, imitation, steps) = (0.05, 0.9, 60);
    let mut law = [0.0_f64; N + 1];
    law[0] = 1.0;
    for _ in 0..steps {
        let mut next = [0.0; N + 1];
        for (k, &mass) in law.iter().enumerate() {
            // Chance to change for an agent whose opposite is held by `other`.
            let change = |other: usize| {
                spontaneous + (1.0 - spontaneous) * imitation * other as f64 / (N - 1) as f64
            };
            let up = (N - k) as f64 / N as f64 * change(k);
            let down = k as f64 / N as f64 * change(N - k);
            next[k] += mass * (1.0 - up - down);
            if k < N {
                next[k + 1] += mass * up;
            }
            if k > 0 {
                next[k - 1] += mass * down;
            }
        }
        law = next;
    }
    let runs = 40_000_u32;
    let mut counts = [0_u32; N + 1];
    for seed in 0..runs {
        let mut ants = Herding::new(N as u32, 0, spontaneous, imitation, u64::from(seed)).unwrap();
        counts[ants.run(steps).ones as usize] += 1;
    }
    for k in 0..=N {
        let estimate = f64::from(counts[k]) / f64::from(runs);
        let error = (law[k] * (1.0 - law[k]) / f64::from(runs)).sqrt();
        assert!(
            (estimate - law[k]).abs() <= 4.0 * error + 1e-12,
            "{k}: {estimate} vs {}",
            law[k]
        );
    }
    assert!(Herding::new(1, 0, 0.1, 0.1, 0).is_err());
    assert!(Herding::new(10, 11, 0.1, 0.1, 0).is_err());
    assert!(Herding::new(10, 5, -0.1, 0.1, 0).is_err());
}

/// The update written the slow way, with floating-point payoffs.
fn naive_dilemma(width: i64, height: i64, cells: &[u8], b: f64) -> Vec<u8> {
    let around = |i: i64| {
        let (x, y) = (i % width, i / width);
        (-1..=1).flat_map(move |dy| {
            (-1..=1).map(move |dx| {
                (((y + dy + height) % height) * width + (x + dx + width) % width) as usize
            })
        })
    };
    let scores: Vec<f64> = (0..width * height)
        .map(|i| {
            let c = around(i).filter(|&n| cells[n] == 0).count() as f64;
            if cells[i as usize] == 0 { c } else { c * b }
        })
        .collect();
    (0..width * height)
        .map(|i| {
            let best = |kind| {
                around(i)
                    .filter(|&n| cells[n] == kind)
                    .map(|n| scores[n])
                    .fold(-1.0, f64::max)
            };
            let (c, d) = (best(0), best(1));
            if c > d + 1e-9 {
                0
            } else if d > c + 1e-9 {
                1
            } else {
                cells[i as usize]
            }
        })
        .collect()
}

#[test]
fn dilemma_matches_the_reference_update() {
    for seed in 0..200 {
        let temptation = 100 + (seed as u32 % 21) * 5;
        let mut town = SpatialDilemma::new(7, 6, 70, temptation, seed).unwrap();
        for _ in 0..8 {
            let expected = naive_dilemma(7, 6, town.snapshot(), f64::from(temptation) / 100.0);
            town.step();
            assert_eq!(town.snapshot(), expected);
        }
    }
    assert!(SpatialDilemma::new(2, 3, 50, 150, 0).is_err());
    assert!(SpatialDilemma::new(3, 3, 101, 150, 0).is_err());
    assert!(SpatialDilemma::new(3, 3, 50, 99, 0).is_err());
    assert!(SpatialDilemma::from_strategies(3, 3, vec![2; 9], 150).is_err());
}

#[test]
fn dilemma_cooperation_settles_near_the_nowak_may_value() {
    // For 1.8 < b < 2 the share of cooperators approaches 12 ln 2 - 8.
    let mut town = SpatialDilemma::new(120, 120, 90, 190, 1).unwrap();
    town.run(200);
    let mut total = 0.0;
    for _ in 0..200 {
        town.step();
        total += town.observe().share;
    }
    let mean = total / 200.0;
    let expected = 12.0 * std::f64::consts::LN_2 - 8.0;
    assert!((mean - expected).abs() < 0.03, "{mean}");
}
