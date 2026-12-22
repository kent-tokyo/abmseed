use abmseed_models::{Ant, LangtonsAnt, Model};
use std::collections::HashMap;

mod common;
use common::Gen;

/// The classic ant leaves a blank grid on the period-104 "highway": from step
/// 9,977 on, every 104 steps shift it diagonally by two cells and add twelve
/// colored cells. The values were computed with a separate script.
#[test]
fn highway_appears_at_step_9977() {
    let mut ant = LangtonsAnt::new(256, 256, "RL").unwrap();
    let mut states = vec![(ant.ants()[0], ant.observe().colored_cells)];
    for _ in 0..12_000 {
        ant.step();
        states.push((ant.ants()[0], ant.observe().colored_cells));
    }
    let shift = |t: usize| {
        let (a, ac) = states[t];
        let (b, bc) = states[t + 104];
        (
            a.heading == b.heading,
            b.x as i32 - a.x as i32,
            b.y as i32 - a.y as i32,
            bc as i32 - ac as i32,
        )
    };
    let cycle = shift(12_000 - 104);
    assert!(cycle.0);
    assert_eq!((cycle.1.abs(), cycle.2.abs(), cycle.3), (2, 2, 12));
    let mut start = 12_000 - 104;
    while shift(start - 1) == cycle {
        start -= 1;
    }
    assert_eq!(start, 9_977);
}

/// Independent transition on a map keyed by signed coordinates reduced modulo
/// the grid size, with headings as direction vectors.
#[test]
fn matches_reference_transition() {
    for case in 0..2_000 {
        let mut g = Gen::new(common::DEFAULT_SEED, case);
        let (w, h) = (g.range(3, 9), g.range(3, 9));
        let rule: String = (0..g.range(2, 5))
            .map(|_| ['R', 'L', 'N', 'U'][g.below(4) as usize])
            .collect();
        let ants: Vec<Ant> = (0..g.range(1, 4))
            .map(|_| Ant {
                x: g.below(w),
                y: g.below(h),
                heading: g.below(4) as u8,
            })
            .collect();
        let mut model = LangtonsAnt::with_ants(w, h, &rule, ants.clone()).unwrap();
        let mut colors = HashMap::<(i64, i64), usize>::new();
        let mut walkers: Vec<((i64, i64), (i64, i64))> = ants
            .iter()
            .map(|a| {
                let v = [(0, -1), (1, 0), (0, 1), (-1, 0)][a.heading as usize];
                ((i64::from(a.x), i64::from(a.y)), v)
            })
            .collect();
        for _ in 0..g.range(1, 60) {
            model.step();
            for (position, (dx, dy)) in &mut walkers {
                let color = colors.entry(*position).or_default();
                (*dx, *dy) = match rule.as_bytes()[*color] {
                    b'R' => (-*dy, *dx),
                    b'L' => (*dy, -*dx),
                    b'U' => (-*dx, -*dy),
                    _ => (*dx, *dy),
                };
                *color = (*color + 1) % rule.len();
                *position = (
                    (position.0 + *dx).rem_euclid(i64::from(w)),
                    (position.1 + *dy).rem_euclid(i64::from(h)),
                );
            }
            for (ant, (position, _)) in model.ants().iter().zip(&walkers) {
                assert_eq!(
                    (i64::from(ant.x), i64::from(ant.y)),
                    *position,
                    "case {case}"
                );
            }
            for (cell, &color) in model.snapshot().iter().enumerate() {
                let key = ((cell as u32 % w).into(), (cell as u32 / w).into());
                let expected = colors.get(&key).copied().unwrap_or(0);
                assert_eq!(usize::from(color), expected, "case {case}");
            }
            let colored = model.snapshot().iter().filter(|&&c| c != 0).count();
            assert_eq!(
                model.observe().colored_cells as usize,
                colored,
                "case {case}"
            );
        }
    }
}

#[test]
fn rejects_invalid_input() {
    let ant = Ant {
        x: 0,
        y: 0,
        heading: 0,
    };
    assert!(LangtonsAnt::new(2, 8, "RL").is_err());
    assert!(LangtonsAnt::new(8, 8, "R").is_err());
    assert!(LangtonsAnt::new(8, 8, "RX").is_err());
    assert!(LangtonsAnt::new(8, 8, &"R".repeat(17)).is_err());
    assert!(LangtonsAnt::with_ants(8, 8, "RL", vec![]).is_err());
    assert!(LangtonsAnt::with_ants(8, 8, "RL", vec![Ant { x: 8, ..ant }]).is_err());
    assert!(LangtonsAnt::with_ants(8, 8, "RL", vec![Ant { heading: 4, ..ant }]).is_err());
}
