use abmseed_models::{Crowd, CrowdConfig, Model, Pedestrian};

fn scenario() -> (CrowdConfig, Vec<Pedestrian>) {
    #[derive(serde::Deserialize)]
    struct Scenario {
        config: CrowdConfig,
        people: Vec<Pedestrian>,
    }
    let case: Scenario = serde_json::from_str(include_str!("../../../tests/crowd.json")).unwrap();
    (case.config, case.people)
}

#[test]
fn two_pedestrians_follow_route_and_exit() {
    let (config, people) = scenario();
    let mut crowd = Crowd::new(config.clone(), people).unwrap();
    for _ in 0..30 {
        crowd.step();
        let s = crowd.snapshot();
        if s.iter().all(|p| p.exit_tick.is_none()) {
            let [a, b] = [s[0].position, s[1].position];
            assert!((a[0] - b[0]).hypot(a[1] - b[1]) >= 2.0 * config.radius);
        }
    }
    assert_eq!(crowd.observe().exited, 2);
    assert_eq!(crowd.snapshot()[0].exit_tick, Some(12));
    assert_eq!(crowd.snapshot()[1].exit_tick, Some(14));
}

#[test]
fn wall_crossing_and_high_speed_pedestrian_crossing_are_blocked() {
    let (mut config, _) = scenario();
    let person = |start, goal| Pedestrian {
        start,
        route: vec![goal],
    };
    assert!(Crowd::new(config.clone(), vec![person([2., 4.], [8., 4.])]).is_err());
    config.obstacles.clear();
    config.speed = 10.0;
    let mut crowd = Crowd::new(
        config,
        vec![person([2., 4.], [8., 4.]), person([5., 4.], [5., 7.])],
    )
    .unwrap();
    assert_eq!(crowd.run(1).blocked_last_step, 1);
    assert_eq!(crowd.snapshot()[0].position, [2., 4.]);
    assert_eq!(crowd.run(1).exited, 2);
}
