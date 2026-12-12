use abmseed_models::Schelling;

// Independent coordinate-based oracle for the periodic neighborhood.
fn counts(cells: &[u8], width: usize, height: usize, pos: usize) -> (u32, u32) {
    let (x, y) = (pos % width, pos / width);
    let mut same = 0;
    let mut occupied = 0;
    for dy in [-1isize, 0, 1] {
        for dx in [-1isize, 0, 1] {
            if dx == 0 && dy == 0 {
                continue;
            }
            let nx = (x as isize + dx).rem_euclid(width as isize) as usize;
            let ny = (y as isize + dy).rem_euclid(height as isize) as usize;
            let neighbor = cells[ny * width + nx];
            if neighbor != 0 {
                occupied += 1;
                same += u32::from(neighbor == cells[pos]);
            }
        }
    }
    (same, occupied)
}

#[test]
fn all_3_by_3_configurations_match_independent_neighbors() {
    for mut encoding in 0..3u32.pow(9) {
        let mut cells = vec![0; 9];
        for cell in &mut cells {
            *cell = (encoding % 3) as u8;
            encoding /= 3;
        }
        for threshold in [0, 20, 30, 50, 100] {
            let mut model = Schelling::from_cells(3, 3, cells.clone(), threshold, 17).unwrap();
            let decisions = model.step_traced();
            let positions: Vec<_> = cells
                .iter()
                .enumerate()
                .filter(|(_, c)| **c != 0)
                .map(|(i, _)| i)
                .collect();
            assert_eq!(decisions.len(), positions.len());
            for (decision, pos) in decisions.iter().zip(positions) {
                let (same, occupied) = counts(&cells, 3, 3, pos);
                assert_eq!(
                    (decision.from as usize, decision.same, decision.occupied),
                    (pos, same, occupied)
                );
                assert_eq!(
                    decision.unhappy,
                    100 * same < u32::from(threshold) * occupied
                );
            }
        }
    }
}

#[test]
fn rectangular_periodic_boundaries_match_independent_neighbors() {
    for (width, height) in [(3, 8), (9, 3), (5, 7)] {
        let cells: Vec<u8> = (0..width * height)
            .map(|i| ((i * 17 + i / width) % 3) as u8)
            .collect();
        let mut model =
            Schelling::from_cells(width as u32, height as u32, cells.clone(), 40, 2).unwrap();
        for decision in model.step_traced() {
            assert_eq!(
                (decision.same, decision.occupied),
                counts(&cells, width, height, decision.from as usize)
            );
        }
    }
}

// Reconstruct each transition from the public trace without using model internals.
#[test]
fn traced_moves_reconstruct_multiple_steps_and_preserve_ids() {
    for (width, height) in [(3, 8), (9, 3), (5, 7)] {
        for seed in 0..20 {
            let mut model = Schelling::new(width, height, 75, 60, seed).unwrap();
            let mut positions: Vec<usize> = model
                .snapshot()
                .iter()
                .enumerate()
                .filter_map(|(i, &cell)| (cell != 0).then_some(i))
                .collect();
            for _ in 0..30 {
                let before = model.snapshot().to_vec();
                let trace = model.step_traced();
                let mut expected = before.clone();
                let mut targets = std::collections::HashSet::new();
                for d in &trace {
                    assert_eq!(positions[d.id as usize], d.from as usize);
                    let (same, occupied) =
                        counts(&before, width as usize, height as usize, d.from as usize);
                    assert_eq!((d.same, d.occupied), (same, occupied));
                    if let Some(target) = d.target {
                        assert_eq!(before[target as usize], 0);
                        assert!(d.unhappy);
                    }
                    if d.moved {
                        let target = d.target.unwrap() as usize;
                        assert!(targets.insert(target));
                        expected[target] = before[d.from as usize];
                        expected[d.from as usize] = 0;
                        positions[d.id as usize] = target;
                    }
                }
                assert_eq!(model.snapshot(), expected);
            }
        }
    }
}

// The oracle shares the documented random primitives, but independently selects
// vacancies, resolves competition, and applies all moves simultaneously.
#[test]
fn independent_transition_matches_full_trajectories() {
    use abmseed::{draw, sample};
    use std::cmp::Reverse;
    for (width, height) in [(3, 3), (3, 8), (9, 3), (5, 7)] {
        for density in [20, 75, 100] {
            for seed in 0..12 {
                let mut model = Schelling::new(width, height, density, 55, seed).unwrap();
                let mut cells = model.snapshot().to_vec();
                let mut positions: Vec<usize> = cells
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &v)| (v != 0).then_some(i))
                    .collect();
                for tick in 0..25 {
                    let vacant: Vec<usize> = cells
                        .iter()
                        .enumerate()
                        .filter_map(|(i, &v)| (v == 0).then_some(i))
                        .collect();
                    let mut candidates: Vec<Vec<usize>> = vec![Vec::new(); cells.len()];
                    for (id, &from) in positions.iter().enumerate() {
                        let (same, occupied) =
                            counts(&cells, width as usize, height as usize, from);
                        if 100 * same < 55 * occupied && !vacant.is_empty() {
                            let choice = sample(seed, tick, id as u32, 2, vacant.len() as u32);
                            candidates[vacant[choice as usize]].push(id);
                        }
                    }
                    let mut expected = cells.clone();
                    for (target, group) in candidates.iter().enumerate() {
                        if let Some(&winner) = group
                            .iter()
                            .max_by_key(|&&id| (draw(seed, tick, id as u32, 3), Reverse(id)))
                        {
                            let from = positions[winner];
                            expected[target] = cells[from];
                            expected[from] = 0;
                            positions[winner] = target;
                        }
                    }
                    let trace = model.step_traced();
                    assert_eq!(
                        model.snapshot(),
                        expected,
                        "{width}x{height}, seed={seed}, tick={tick}"
                    );
                    for decision in trace {
                        assert_eq!(
                            positions[decision.id as usize],
                            if decision.moved {
                                decision.target.unwrap() as usize
                            } else {
                                decision.from as usize
                            }
                        );
                    }
                    cells = expected;
                }
            }
        }
    }
}

#[test]
fn transfers_match_independent_balances_and_wealth_statistics() {
    use abmseed::sample;
    use abmseed_models::{Exchange, Model};

    const POPULATION: usize = 8;
    let seed = 73;
    for minimum in [1, 2] {
        let mut model = Exchange::new(POPULATION as u32, minimum, seed).unwrap();
        let mut balances = [10; POPULATION];
        for tick in 0..100 {
            let mut next = balances;
            for (sender, balance) in balances.into_iter().enumerate() {
                if balance >= minimum {
                    let receivers: Vec<_> = (0..POPULATION).filter(|&id| id != sender).collect();
                    let draw = sample(seed, tick, sender as u32, 4, receivers.len() as u32);
                    next[sender] -= 1;
                    next[receivers[draw as usize]] += 1;
                }
            }

            model.step();
            assert_eq!(model.balances(), next, "minimum={minimum}, tick={tick}");
            let total: u64 = next.iter().sum();
            let absolute_differences: u64 = next
                .iter()
                .flat_map(|&a| next.iter().map(move |&b| a.abs_diff(b)))
                .sum();
            let expected_gini =
                absolute_differences as f64 / (2.0 * POPULATION as f64 * total as f64);
            let statistics = model.observe();
            assert_eq!(statistics.tick, tick + 1);
            assert_eq!(statistics.total, total);
            assert_eq!(
                statistics.empty,
                next.iter().filter(|&&value| value == 0).count()
            );
            assert!((statistics.gini - expected_gini).abs() <= 1e-12);
            balances = next;
        }
    }
}

#[cfg(feature = "parallel")]
#[test]
fn large_parallel_vacancy_scan_preserves_trajectories() {
    use abmseed_models::Model;
    for density in [20, 80, 98] {
        let mut serial = Schelling::new(257, 256, density, 55, 91).unwrap();
        for threads in [1, 2, 4] {
            let mut parallel = serial.clone();
            parallel.set_parallel(true);
            let mut expected = serial.clone();
            rayon::ThreadPoolBuilder::new()
                .num_threads(threads)
                .build()
                .unwrap()
                .install(|| {
                    for _ in 0..8 {
                        expected.step();
                        parallel.step();
                        assert_eq!(expected.snapshot(), parallel.snapshot());
                        assert_eq!(expected.observe(), parallel.observe());
                    }
                });
        }
        serial.step();
    }
}
