//! Generate expected values for the public bindings using the Rust API.
use abmseed_models::{Exchange, Market, Model, Schelling, compare};
use serde_json::json;
fn main() {
    let mut m = Schelling::new(19, 13, 80, 45, u64::MAX).unwrap();
    let mut small = Schelling::from_cells(3, 3, vec![1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17).unwrap();
    let divergence = small.first_divergence(20, 5).unwrap();
    let actions = small.step_traced();
    let stats = m.run(100);
    let input: serde_json::Value =
        serde_json::from_str(include_str!("../../../tests/crowd.json")).unwrap();
    let mut crowd = abmseed_models::Crowd::new(
        serde_json::from_value(input["config"].clone()).unwrap(),
        serde_json::from_value(input["people"].clone()).unwrap(),
    )
    .unwrap();
    let crowd_stats = crowd.run(20);
    let analytic = analytic();
    println!(
        "{}",
        json!({
            "crowd":crowd_stats,"crowd_states":crowd.snapshot(),
            "stats":stats,"cells":m.snapshot(),"divergence":divergence,
            "actions":actions,"small":small.snapshot(),
            "market":Market::new(7,5,17).unwrap().run_events(100).unwrap(),
            "exchange":Exchange::new(64,2,17).unwrap().run(100),
            "random_draw":abmseed_models::draw(u64::MAX, 7, 3, 9).to_string(),
            "random_sample":abmseed_models::sample(u64::MAX, 7, 3, 9, 17),
            "comparison":compare(15,18,80,[30,40],&[17,u64::MAX],10).unwrap(),
            "analytic":analytic
        })
    );
}

/// Small runs of the analytically tractable models, shared by Python and Wasm checks.
fn analytic() -> serde_json::Value {
    use abmseed_models::{
        Ant, AntForaging, BoundaryCondition, CellularAutomaton, Ising, LangtonsAnt, Percolation,
        RandomWalk, Traffic, UnboundedAnt, Voter,
    };
    use abmseed_models::{BoundedConfidence, CulturalDissemination, ThresholdCascade};
    use abmseed_models::{DoubleAuction, Herding, SpatialDilemma};
    let mut auction = DoubleAuction::new(30, 25, 100, true, 17).unwrap();
    let mut herd = Herding::new(50, 25, 0.02, 0.8, 17).unwrap();
    let mut dilemma = SpatialDilemma::new(20, 16, 60, 185, 17).unwrap();
    use abmseed_models::{Epidemic, PreferentialAttachment, Sandpile};
    let mut culture = CulturalDissemination::new(8, 6, 4, 5, 17).unwrap();
    let mut opinions = BoundedConfidence::new(60, 200_000, 40, 17).unwrap();
    let mut cascade = ThresholdCascade::new(100, 0, 30, 17).unwrap();
    use abmseed_models::{EvolutionaryGame, MinorityGame, Sugarscape};
    let mut pile = Sandpile::new(7, 5, 17).unwrap();
    let mut epidemic = Epidemic::new(12, 9, 4, 0.2, 0.3, 0.1, 17).unwrap();
    let mut network = PreferentialAttachment::new(80, 3, 17).unwrap();
    let mut walk = RandomWalk::new(50, 2, 17).unwrap();
    let mut voter = Voter::new(8, 8, 40, 17).unwrap();
    let mut ising = Ising::new(8, 8, 2.269, 0.1, 17).unwrap();
    let mut percolation = Percolation::new(8, 6, 17).unwrap();
    let ants = [(3, 4, 0), (7, 2, 1)].map(|(x, y, heading)| Ant { x, y, heading });
    let mut langton = LangtonsAnt::with_ants(12, 9, "RLLR", ants.into()).unwrap();
    let mut life =
        CellularAutomaton::random(12, 9, "B3/S23", 40, BoundaryCondition::Reflective, 17).unwrap();
    let mut unbounded = UnboundedAnt::new("RL", &[(0, 0, 0), (3, -2, 1)]).unwrap();
    let mut traffic = Traffic::new(60, 18, 5, 25, 17).unwrap();
    let mut colony = AntForaging::new(24, 20, 30, 0.02, 0.1, 17).unwrap();
    let mut town = Sugarscape::new(16, 14, 60, 10, 80, 17).unwrap();
    let mut minority = MinorityGame::new(31, 3, 2, 17).unwrap();
    let mut evolution = EvolutionaryGame::new(200, 100, [-2, 2, 0, 1], 0.01, 17).unwrap();
    json!({
        "auction":{"stats":auction.run(500),"values":auction.values(),"costs":auction.costs(),
            "prices":auction.prices()},
        "herding":{"stats":herd.run(1_000)},
        "dilemma":{"stats":dilemma.run(30),"snapshot":dilemma.snapshot()},
        "culture":{"stats":culture.run(40),"snapshot":culture.snapshot()},
        "confidence":{"stats":opinions.run(20),"opinions":opinions.opinions()},
        "cascade":{"stats":cascade.run(10),"snapshot":cascade.snapshot(),
            "thresholds":cascade.thresholds()},
        "sandpile":{"stats":pile.run(300),"snapshot":pile.snapshot()},
        "epidemic":{"stats":epidemic.run(30),"snapshot":epidemic.snapshot()},
        "attachment":{"stats":network.run(60),"degrees":network.degrees(),"edges":network.edges()},
        "sugarscape":{"stats":town.run(50),"sugar":town.sugar(),
            "agents":town.agents().iter().map(|a| (a.cell, a.wealth)).collect::<Vec<_>>()},
        "minority":{"stats":minority.run(80),"wins":minority.wins()},
        "evolution":{"stats":evolution.run(60),"snapshot":evolution.snapshot()},
        "traffic":{"stats":traffic.run(100),"positions":traffic.positions(),"speeds":traffic.speeds()},
        "foraging":{"stats":colony.run(200),"food":colony.food(),"pheromone":colony.pheromone()},
        "life":{"stats":life.run(20),"snapshot":life.snapshot()},
        "unbounded_ant":{"stats":unbounded.run(300),"ants":unbounded.ants(),
            "cells":unbounded.cells().iter().collect::<Vec<_>>()},
        "langton":{"stats":langton.run(200),"snapshot":langton.snapshot(),"ants":langton.ants()},
        "random_walk":{"stats":walk.run(100),"positions":walk.positions()},
        "voter":{"stats":voter.run(30),"snapshot":voter.snapshot()},
        "ising":{"stats":ising.run(50),"snapshot":ising.snapshot()},
        "percolation":{"stats":percolation.run(25),"snapshot":percolation.snapshot(),
            "labels":percolation.labels()}
    })
}
