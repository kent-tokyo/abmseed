//! Exhaustive check of the Schelling satisfaction rule.
//!
//! On a periodic 3x3 grid the eight neighbors of the center are the eight other
//! cells, so every pair (occupied neighbors n in 0..=8, same-group neighbors
//! s in 0..=n) can be realized. With every integer threshold t in 0..=100 this
//! gives 45 * 101 = 4,545 combinations. The model's integer rule
//! `100 * s < t * n` must agree with the mathematical definition
//! "unhappy iff n > 0 and s / n < t / 100".
use abmseed_models::{Model, Schelling};

/// Exact rational comparison of s / n < t / 100 without the model's formula.
/// Both sides are reduced and compared on a common denominator in u128.
fn unhappy_by_definition(same: u32, occupied: u32, threshold: u32) -> bool {
    if occupied == 0 {
        return false;
    }
    fn gcd(a: u128, b: u128) -> u128 {
        if b == 0 { a } else { gcd(b, a % b) }
    }
    let (mut a, mut b) = (u128::from(same), u128::from(occupied));
    let g = gcd(a, b).max(1);
    (a, b) = (a / g, b / g);
    let (mut c, mut d) = (u128::from(threshold), 100u128);
    let g = gcd(c, d).max(1);
    (c, d) = (c / g, d / g);
    let common = b / gcd(b, d) * d;
    a * (common / b) < c * (common / d)
}

/// Center at index 4; neighbors fill indices 0..=3, 5..=8 in order.
fn configuration(same: u32, occupied: u32) -> Vec<u8> {
    let mut cells = vec![0u8; 9];
    cells[4] = 1;
    let slots = [0, 1, 2, 3, 5, 6, 7, 8];
    for (k, &slot) in slots.iter().enumerate().take(occupied as usize) {
        cells[slot] = if (k as u32) < same { 1 } else { 2 };
    }
    cells
}

#[test]
fn all_4545_neighbor_and_threshold_combinations_match_definition() {
    let mut combinations = 0;
    let mut boundary = 0;
    for occupied in 0..=8u32 {
        for same in 0..=occupied {
            let cells = configuration(same, occupied);
            for threshold in 0..=100u8 {
                combinations += 1;
                let t = u32::from(threshold);
                let expected = unhappy_by_definition(same, occupied, t);
                if occupied > 0 && 100 * same == t * occupied {
                    boundary += 1;
                    assert!(!expected, "equality must be satisfied");
                }
                let mut model = Schelling::from_cells(3, 3, cells.clone(), threshold, 7).unwrap();
                let before = model.observe();
                let trace = model.step_traced();
                let center = trace.iter().find(|d| d.from == 4).unwrap();
                let context = format!("s={same} n={occupied} t={threshold}");
                assert_eq!(
                    (center.same, center.occupied),
                    (same, occupied),
                    "{context}"
                );
                assert_eq!(center.unhappy, expected, "{context}");
                // A satisfied agent never proposes; an unhappy one proposes a
                // vacant cell whenever one exists.
                match center.target {
                    None => assert!(!expected || occupied == 8, "{context}"),
                    Some(target) => {
                        assert!(expected, "{context}");
                        assert_eq!(cells[target as usize], 0, "{context}");
                    }
                }
                // The aggregate count uses the same rule for every agent.
                let unhappy = trace.iter().filter(|d| d.unhappy).count() as u32;
                assert_eq!(before.unhappy_count, unhappy, "{context}");
                for d in &trace {
                    assert_eq!(
                        d.unhappy,
                        unhappy_by_definition(d.same, d.occupied, t),
                        "{context} id={}",
                        d.id
                    );
                }
            }
        }
    }
    assert_eq!(combinations, 4_545);
    // Pairs where s / n equals t / 100 exactly: every (s, n) with 100 s / n integral.
    assert_eq!(boundary, 28);
}

#[test]
fn rational_oracle_agrees_with_floating_definition() {
    // Sanity check of the oracle itself on the same domain. With denominators at
    // most 100, distinct rationals differ by at least 1/800, far above f64
    // rounding, and equal rationals round to the same double.
    for n in 1..=8u32 {
        for s in 0..=n {
            for t in 0..=100u32 {
                assert_eq!(
                    unhappy_by_definition(s, n, t),
                    (s as f64 / n as f64) < (t as f64 / 100.0)
                );
            }
        }
    }
}
