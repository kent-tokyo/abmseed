use abmseed_models::{EvolutionaryGame, MinorityGame, Model, Sugarscape};

#[test]
fn hawk_dove_settles_near_the_mixed_equilibrium() {
    // Value 2 and cost 6: hawks (strategy 0) make up 2/6 at equilibrium.
    let payoffs = [-2, 2, 0, 1];
    for initial in [500, 9_500] {
        let mut game = EvolutionaryGame::new(10_000, initial, payoffs, 0.0, 11).unwrap();
        game.run(400);
        let mut total = 0.0;
        for _ in 0..200 {
            game.step();
            total += game.observe().share;
        }
        assert!(
            (total / 200.0 - 1.0 / 3.0).abs() < 0.02,
            "{}",
            total / 200.0
        );
    }
    // A dominant strategy takes over; without mutation it stays.
    let mut dilemma = EvolutionaryGame::new(1_000, 900, [3, 0, 5, 1], 0.0, 1).unwrap();
    assert_eq!(dilemma.run(300).share, 0.0);
    assert!(EvolutionaryGame::new(1, 0, payoffs, 0.0, 0).is_err());
    assert!(EvolutionaryGame::new(10, 11, payoffs, 0.0, 0).is_err());
    assert!(EvolutionaryGame::new(10, 5, payoffs, 1.5, 0).is_err());
}

#[test]
fn minority_winners_are_fewer_than_half() {
    let mut game = MinorityGame::new(101, 3, 2, 4).unwrap();
    let mut total = 0;
    for _ in 0..500 {
        game.step();
        let attendance = game.observe().attendance;
        let winners = attendance.min(101 - attendance);
        let now: u64 = game.wins().iter().sum();
        assert_eq!(now - total, u64::from(winners));
        assert!(winners <= 50);
        total = now;
    }
    assert!(MinorityGame::new(100, 3, 2, 0).is_err());
    assert!(MinorityGame::new(101, 0, 2, 0).is_err());
    assert!(MinorityGame::new(101, 3, 9, 0).is_err());
}

#[test]
fn sugarscape_is_reproducible_and_keeps_one_agent_per_cell() {
    let mut town = Sugarscape::new(30, 30, 200, 10, 80, 9).unwrap();
    let mut again = town.clone();
    for _ in 0..200 {
        town.step();
        let mut cells: Vec<_> = town.agents().iter().map(|a| a.cell).collect();
        cells.sort_unstable();
        cells.dedup();
        assert_eq!(cells.len(), town.agents().len());
        let gini = town.observe().gini;
        assert!((0.0..1.0).contains(&gini), "{gini}");
    }
    again.run(200);
    assert_eq!(again.agents(), town.agents());
    assert!(Sugarscape::new(10, 10, 101, 0, 0, 0).is_err());
    assert!(Sugarscape::new(10, 10, 10, 101, 0, 0).is_err());
}
