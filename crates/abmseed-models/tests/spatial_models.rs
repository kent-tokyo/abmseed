use abmseed_models::{
    BoundaryCondition, CellularAutomaton, LangtonsAnt, Model, Trajectory, UnboundedAnt,
};

mod common;
use common::Gen;

#[test]
fn automaton_matches_reference_transition() {
    use BoundaryCondition::*;
    for case in 0..2_000 {
        let mut g = Gen::new(common::DEFAULT_SEED, case);
        let (w, h) = (g.range(3, 8) as i64, g.range(3, 8) as i64);
        let boundary = [Periodic, Fixed, Reflective, Absorbing][g.below(4) as usize];
        let counts = |g: &mut Gen| (0..9).filter(|_| g.percent(35)).collect::<Vec<u32>>();
        let (born, survive) = (counts(&mut g), counts(&mut g));
        let text = |v: &[u32]| v.iter().map(u32::to_string).collect::<String>();
        let rule = format!("B{}/S{}", text(&born), text(&survive));
        let mut cells: Vec<u8> = (0..w * h).map(|_| u8::from(g.percent(45))).collect();
        let mut model =
            CellularAutomaton::new(w as u32, h as u32, &rule, cells.clone(), boundary).unwrap();
        let map = |v: i64, len: i64| match boundary {
            Periodic => Some((v + len) % len),
            // One step outside, mirroring and clamping agree.
            Fixed | Reflective => Some(v.max(0).min(len - 1)),
            Absorbing => (0 <= v && v < len).then_some(v),
        };
        for _ in 0..6 {
            cells = (0..w * h)
                .map(|cell| {
                    let (x, y) = (cell % w, cell / w);
                    let mut n = 0;
                    for (dx, dy) in (-1..=1).flat_map(|a| (-1..=1).map(move |b| (a, b))) {
                        if (dx, dy) != (0, 0)
                            && let (Some(nx), Some(ny)) = (map(x + dx, w), map(y + dy, h))
                        {
                            n += u32::from(cells[(ny * w + nx) as usize]);
                        }
                    }
                    let rule = if cells[cell as usize] == 1 {
                        &survive
                    } else {
                        &born
                    };
                    u8::from(rule.contains(&n))
                })
                .collect();
            model.step();
            assert_eq!(model.snapshot(), cells, "case {case}");
        }
    }
}

fn life(live: &[(usize, usize)]) -> CellularAutomaton {
    let mut cells = vec![0; 64];
    for &(x, y) in live {
        cells[y * 8 + x] = 1;
    }
    CellularAutomaton::new(8, 8, "B3/S23", cells, BoundaryCondition::Periodic).unwrap()
}

#[test]
fn life_patterns() {
    let mut blinker = life(&[(1, 2), (2, 2), (3, 2)]);
    let start = blinker.snapshot().to_vec();
    blinker.step();
    assert_eq!(
        blinker.snapshot(),
        life(&[(2, 1), (2, 2), (2, 3)]).snapshot()
    );
    assert_eq!((blinker.observe().births, blinker.observe().deaths), (2, 2));
    blinker.step();
    assert_eq!(blinker.snapshot(), start);

    let glider = [(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)];
    let mut moving = life(&glider);
    moving.run(4);
    let shifted = glider.map(|(x, y)| (x + 1, y + 1));
    assert_eq!(moving.snapshot(), life(&shifted).snapshot());

    for rule in ["B3S23", "3/S23", "B3/S9", "B3/23"] {
        assert!(
            CellularAutomaton::new(8, 8, rule, vec![0; 64], BoundaryCondition::Periodic).is_err()
        );
    }
}

#[test]
fn unbounded_ant_matches_torus_before_wrapping() {
    let mut torus = LangtonsAnt::new(256, 256, "RL").unwrap();
    let mut plane = UnboundedAnt::new("RL", &[(128, 128, 0)]).unwrap();
    let mut path = Trajectory::new();
    for _ in 0..12_000 {
        torus.step();
        plane.step();
        let (x, y, heading) = plane.ants()[0];
        let ant = torus.ants()[0];
        assert_eq!(
            (i64::from(ant.x), i64::from(ant.y), ant.heading),
            (x, y, heading)
        );
        path.push(x, y);
    }
    assert_eq!(torus.observe().colored_cells, plane.observe().colored_cells);
    for (x, y, color) in plane.cells().iter() {
        assert_eq!(torus.snapshot()[(y * 256 + x) as usize], color);
    }
    let cycle = path.cycle(500).unwrap();
    assert_eq!(cycle.period, 104);
    assert_eq!((cycle.shift.0.abs(), cycle.shift.1.abs()), (2, 2));
    assert!((9_800..=9_977).contains(&cycle.start), "{}", cycle.start);

    assert!(UnboundedAnt::new("RL", &[]).is_err());
    assert!(UnboundedAnt::new("RL", &[(0, 0, 4)]).is_err());
    assert!(UnboundedAnt::new("RL", &[(i64::MAX, 0, 0)]).is_err());
}
