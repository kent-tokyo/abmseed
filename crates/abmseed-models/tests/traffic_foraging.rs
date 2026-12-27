use abmseed_models::{AntForaging, Boid, Flock, FlockConfig, FlockWeights, Model, Traffic};

mod common;
use common::Gen;

#[test]
fn traffic_matches_cell_by_cell_reference() {
    for case in 0..2_000 {
        let mut g = Gen::new(common::DEFAULT_SEED, case);
        let length = g.range(2, 30);
        let (cars, vmax) = (g.range(1, length), g.range(1, 6));
        let (slow, seed) = (g.range(0, 100) as u8, g.seed());
        let mut model = Traffic::new(length, cars, vmax, slow, seed).unwrap();
        for tick in 0..20 {
            let (positions, speeds) = (model.positions().to_vec(), model.speeds().to_vec());
            let mut road = vec![false; length as usize];
            positions.iter().for_each(|&p| road[p as usize] = true);
            assert_eq!(
                road.iter().filter(|&&c| c).count() as u32,
                cars,
                "case {case}"
            );
            model.step();
            for (i, (&p, &v)) in positions.iter().zip(&speeds).enumerate() {
                let free = (1..length)
                    .take_while(|d| !road[((p + d) % length) as usize])
                    .count() as u32;
                let mut expected = (v + 1).min(vmax).min(free);
                let draw = abmseed_core::sample(seed, tick, i as u32, 15, 100);
                if expected > 0 && draw < u32::from(slow) {
                    expected -= 1;
                }
                assert_eq!(model.speeds()[i], expected, "case {case}");
                assert_eq!(model.positions()[i], (p + expected) % length, "case {case}");
            }
        }
    }
}

/// Without dawdling the steady flow is min(density * vmax, 1 - density).
#[test]
fn deterministic_traffic_reaches_the_theoretical_flow() {
    for cars in [1, 10, 50, 100, 150, 167, 200, 300, 500, 800, 1000] {
        let mut road = Traffic::new(1000, cars, 5, 0, 7).unwrap();
        let stats = road.run(5_000);
        let density = f64::from(cars) / 1000.0;
        let theory = (density * 5.0).min(1.0 - density);
        assert!(
            (stats.flow - theory).abs() < 1e-12,
            "{cars}: {}",
            stats.flow
        );
    }
    assert!(Traffic::new(10, 11, 5, 0, 0).is_err());
    assert!(Traffic::new(10, 0, 5, 0, 0).is_err());
    assert!(Traffic::new(10, 5, 0, 0, 0).is_err());
    assert!(Traffic::new(10, 5, 5, 101, 0).is_err());
}

#[test]
fn foraging_conserves_food_and_delivers_it() {
    let mut colony = AntForaging::new(40, 40, 100, 0.02, 0.1, 3).unwrap();
    let total = colony.observe().food_left;
    for _ in 0..1_500 {
        colony.step();
        let s = colony.observe();
        assert_eq!(s.food_left + u64::from(s.carrying) + s.delivered, total);
        assert!(s.pheromone >= 0.0);
    }
    assert!(
        colony.observe().delivered > total / 2,
        "{:?}",
        colony.observe()
    );
    let mut again = AntForaging::new(40, 40, 100, 0.02, 0.1, 3).unwrap();
    again.run(1_500);
    assert_eq!(again.ants(), colony.ants());
    assert_eq!(again.pheromone(), colony.pheromone());
    assert!(AntForaging::new(5, 40, 1, 0.1, 0.1, 0).is_err());
    assert!(AntForaging::new(40, 40, 0, 0.1, 0.1, 0).is_err());
    assert!(AntForaging::new(40, 40, 1, 1.5, 0.1, 0).is_err());
}

#[test]
fn flock_weights_default_to_the_previous_behavior() {
    let config = FlockConfig {
        width: 20.0,
        height: 20.0,
        radius: 5.0,
        separation: 1.0,
        speed: 1.0,
        dt: 0.2,
    };
    let boids: Vec<_> = (0..30)
        .map(|i| Boid {
            x: f64::from(i) * 1.7 % 20.0,
            y: f64::from(i) * 2.9 % 20.0,
            vx: 0.4,
            vy: -0.1 * f64::from(i % 3),
        })
        .collect();
    let mut plain = Flock::new(config, boids.clone()).unwrap();
    let mut explicit = Flock::new(config, boids.clone()).unwrap();
    explicit.set_weights(FlockWeights::default()).unwrap();
    plain.run(50);
    explicit.run(50);
    assert_eq!(plain.snapshot(), explicit.snapshot());

    let mut free = Flock::new(config, boids.clone()).unwrap();
    let zero = FlockWeights {
        cohesion: 0.0,
        alignment: 0.0,
        separation: 0.0,
    };
    free.set_weights(zero).unwrap();
    free.run(10);
    for (before, after) in boids.iter().zip(free.snapshot()) {
        assert_eq!((before.vx, before.vy), (after.vx, after.vy));
    }
    let restored = Flock::from_checkpoint(free.checkpoint()).unwrap();
    assert_eq!(restored.weights(), zero);
    let bad = FlockWeights {
        cohesion: -1.0,
        ..zero
    };
    assert!(free.set_weights(bad).is_err());
}
