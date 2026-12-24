//! The optimized step functions against direct definitions of the same rules.
use abmseed_models::{
    BoundaryCondition, CellularAutomaton, Crowd, CrowdConfig, Model, Pedestrian, Point,
};

#[test]
fn life_matches_direct_neighbor_counts_on_every_boundary() {
    use BoundaryCondition::*;
    for boundary in [Periodic, Fixed, Reflective, Absorbing] {
        for (w, h) in [(3, 3), (4, 3), (3, 7), (17, 11), (300, 250)] {
            let mut model = CellularAutomaton::random(w, h, "B36/S23", 45, boundary, 9).unwrap();
            for _ in 0..4 {
                let old = model.snapshot().to_vec();
                model.step();
                let expected: Vec<u8> = (0..w * h)
                    .map(|cell| {
                        let (x, y) = (i64::from(cell % w), i64::from(cell / w));
                        let mut live = 0;
                        for dy in -1..=1 {
                            for dx in -1..=1 {
                                let nx = boundary.resolve(x + dx, w);
                                let ny = boundary.resolve(y + dy, h);
                                if (dx, dy) != (0, 0)
                                    && let (Some(nx), Some(ny)) = (nx, ny)
                                {
                                    live += old[(ny * w + nx) as usize];
                                }
                            }
                        }
                        let alive = old[cell as usize] == 1;
                        u8::from(live == 3 || (!alive && live == 6) || (alive && live == 2))
                    })
                    .collect();
                assert_eq!(model.snapshot(), expected, "{boundary:?} {w}x{h}");
            }
        }
    }
}

fn distance(from: Point, to: Point, point: Point) -> f64 {
    let [dx, dy] = [to[0] - from[0], to[1] - from[1]];
    let length = dx.hypot(dy);
    if length == 0.0 {
        return (point[0] - from[0]).hypot(point[1] - from[1]);
    }
    let fraction = (((point[0] - from[0]) * (dx / length) + (point[1] - from[1]) * (dy / length))
        / length)
        .clamp(0.0, 1.0);
    (point[0] - (from[0] + fraction * dx)).hypot(point[1] - (from[1] + fraction * dy))
}

#[test]
fn crowd_matches_checking_every_pair() {
    // Slow, fast and very fast pedestrians who get in each other's way.
    for (speed, count) in [(1.0, 300), (20.0, 200), (500.0, 60)] {
        let radius = 0.4;
        let people: Vec<Pedestrian> = (0..count)
            .map(|i| Pedestrian {
                start: [1.0 + f64::from(i % 20), 1.0 + f64::from(i / 20)],
                route: vec![[15.0, 10.0], [29.0 - f64::from(i % 3), 19.0]],
            })
            .collect();
        let config = CrowdConfig {
            size: [30.0, 20.0],
            radius,
            speed,
            dt: 0.1,
            obstacles: vec![],
        };
        let mut crowd = Crowd::new(config, people.clone()).unwrap();
        let mut states = crowd.snapshot().to_vec();
        for tick in 0..60_u64 {
            for offset in 0..states.len() {
                let id = (offset + tick as usize % states.len()) % states.len();
                if states[id].exit_tick.is_some() {
                    continue;
                }
                let from = states[id].position;
                let goal = people[id].route[states[id].next_waypoint];
                let (dx, dy) = (goal[0] - from[0], goal[1] - from[1]);
                let length = dx.hypot(dy);
                let advance = speed * 0.1;
                let to = if length <= advance {
                    goal
                } else {
                    let fraction = advance / length;
                    [from[0] + dx * fraction, from[1] + dy * fraction]
                };
                let blocked = states.iter().enumerate().any(|(other, p)| {
                    other != id
                        && p.exit_tick.is_none()
                        && distance(from, to, p.position) < 2.0 * radius
                });
                if !blocked {
                    states[id].position = to;
                    if length <= advance {
                        states[id].next_waypoint += 1;
                        if states[id].next_waypoint == people[id].route.len() {
                            states[id].exit_tick = Some(tick + 1);
                        }
                    }
                }
            }
            crowd.step();
            assert_eq!(crowd.snapshot(), states, "speed {speed} tick {tick}");
        }
    }
}
