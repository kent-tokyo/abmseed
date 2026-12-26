//! Native checks of the WebAssembly wrapper layer.
//!
//! The Node tests exercise the compiled `.wasm`, but that build cannot be
//! instrumented for coverage and needs the wasm toolchain. These tests call the
//! same exported Rust functions natively: they replay the shared binding vectors
//! and check that each wrapper reports the same results as the core model and
//! turns invalid input into an error string rather than a panic.

use abmseed_models as m;
use abmseed_wasm as w;
use m::Model;
use serde_json::Value;

fn root(path: &str) -> String {
    format!("{}/../../{path}", env!("CARGO_MANIFEST_DIR"))
}

fn cases(path: &str) -> Value {
    serde_json::from_str(&std::fs::read_to_string(root(path)).unwrap()).unwrap()
}

fn json(text: &str) -> Value {
    serde_json::from_str(text).unwrap()
}

fn u64_field(item: &Value, key: &str) -> u64 {
    item[key].as_str().unwrap().parse().unwrap()
}

fn f64s(value: &Value) -> Vec<f64> {
    value
        .as_array()
        .unwrap()
        .iter()
        .map(|v| v.as_f64().unwrap())
        .collect()
}

#[test]
fn random_vectors_match_shared_cases() {
    let cases = cases("tests/random_bindings/cases.json");
    for item in cases.as_array().unwrap() {
        let (seed, tick) = (u64_field(item, "seed"), u64_field(item, "tick"));
        let agent = item["agent"].as_u64().unwrap() as u32;
        let stream = item["stream"].as_u64().unwrap() as u32;
        let bound = item["bound"].as_u64().unwrap() as u32;
        let draw = u64_field(item, "draw");
        let sample = item["sample"].as_u64().unwrap() as u32;
        assert_eq!(w::random_draw(seed, tick, agent, stream), draw);
        assert_eq!(
            w::random_sample(seed, tick, agent, stream, bound),
            Ok(sample)
        );
        assert_eq!(
            w::random_draws(seed, tick, vec![agent, agent], stream),
            vec![draw, draw]
        );
        assert_eq!(
            w::random_samples(seed, tick, vec![agent, agent], stream, bound),
            Ok(vec![sample, sample])
        );
    }
    assert!(w::random_sample(1, 1, 1, 1, 0).is_err());
    assert!(w::random_samples(1, 1, vec![1], 1, 0).is_err());
}

#[test]
fn statistics_vectors_match_shared_cases() {
    let cases = cases("tests/statistics_bindings/cases.json");
    for item in cases["quantiles"].as_array().unwrap() {
        let result = w::quantiles(f64s(&item["values"]), f64s(&item["probabilities"]));
        match &item["expected"] {
            Value::Null => assert!(result.is_err(), "{item}"),
            expected => assert_eq!(result.unwrap(), f64s(expected), "{item}"),
        }
    }
    for item in cases["correlations"].as_array().unwrap() {
        let result = w::pearson_correlation(f64s(&item["left"]), f64s(&item["right"]));
        match &item["expected"] {
            Value::Null => assert!(result.is_err(), "{item}"),
            expected => assert!((result.unwrap() - expected.as_f64().unwrap()).abs() <= 1e-14),
        }
    }
}

#[test]
fn statistics_wrappers_report_core_results() {
    let mut online = w::OnlineStatistics::default();
    assert_eq!((online.count(), online.mean()), (0, None));
    for value in [2.0, 4.0, 6.0] {
        online.push(value).unwrap();
    }
    assert!(online.push(f64::NAN).is_err());
    assert_eq!(online.count(), 3);
    assert_eq!(online.mean(), Some(4.0));
    assert_eq!(online.sample_variance(), Some(4.0));
    assert!((online.population_variance().unwrap() - 8.0 / 3.0).abs() < 1e-12);

    let errors = json(&w::error_metrics(vec![1.0, 3.0], vec![2.0, 2.0]).unwrap());
    assert_eq!(errors["count"], 2);
    assert_eq!(errors["bias"], 0.0);
    assert_eq!(errors["mae"], 1.0);
    assert_eq!(errors["rmse"], 1.0);
    assert!(w::error_metrics(vec![1.0], vec![]).is_err());

    let weighted =
        json(&w::weighted_error_metrics(vec![1.0, 3.0], vec![2.0, 2.0], vec![3.0, 1.0]).unwrap());
    assert_eq!(weighted["bias"], -0.5);
    assert!(w::weighted_error_metrics(vec![1.0], vec![1.0], vec![-1.0]).is_err());

    let baseline = vec![1.0, 2.0, 3.0, 4.0];
    let treatment = vec![2.0, 2.5, 4.5, 5.0];
    let interval =
        json(&w::paired_bootstrap(baseline.clone(), treatment.clone(), 7, 0.9, 200).unwrap());
    let core = m::paired_bootstrap_interval(&baseline, &treatment, 7, 0.9, 200).unwrap();
    assert_eq!(interval["mean"], core.mean);
    assert_eq!(interval["lower"], core.lower);
    assert_eq!(interval["upper"], core.upper);
    assert_eq!(interval["seed"], "7");
    let t = json(&w::paired_t_interval(baseline.clone(), treatment.clone(), 0.9).unwrap());
    let core = m::paired_t_interval(&baseline, &treatment, 0.9).unwrap();
    assert_eq!(t["lower"], core.lower);
    let t = json(&w::mean_t_interval(baseline.clone(), 0.9).unwrap());
    assert_eq!(
        t["upper"],
        m::mean_t_interval(&baseline, 0.9).unwrap().upper
    );
    assert!(w::mean_t_interval(vec![1.0], 0.9).is_err());
    assert!(w::paired_bootstrap(vec![1.0], vec![], 7, 0.9, 200).is_err());

    let effect = json(&w::paired_effect_size(baseline.clone(), treatment.clone()).unwrap());
    let core = m::paired_effect_size(&baseline, &treatment).unwrap();
    assert_eq!(effect["cohen_dz"], core.cohen_dz);
    assert_eq!(effect["observations"], 4);
    assert!(w::paired_effect_size(vec![1.0, 2.0], vec![2.0, 3.0]).is_err());
}

#[test]
fn graph_vectors_match_shared_cases() {
    let cases = cases("tests/graph_bindings/cases.json");
    let node = |v: &Value| v.as_u64().unwrap() as u32;
    for item in cases.as_array().unwrap() {
        let edges = item["edges"].as_array().unwrap();
        let removed = item["remove"].as_array().unwrap();
        let paths = item["paths"].as_array().unwrap();
        let expected_path = |v: &Value| -> Option<Vec<u32>> {
            v.as_array().map(|path| path.iter().map(node).collect())
        };
        if item["directed"].as_bool().unwrap() {
            let mut graph = w::DirectedGraph::default();
            for _ in 0..item["nodes"].as_u64().unwrap() {
                graph.add_node().unwrap();
            }
            for edge in edges {
                assert_eq!(graph.add_edge(node(&edge[0]), node(&edge[1])), Ok(true));
            }
            for n in removed {
                assert!(graph.remove_node(node(n)));
            }
            for p in paths {
                let path = graph.shortest_path(node(&p[0]), node(&p[1])).unwrap();
                assert_eq!(path, expected_path(&p[2]), "{item}");
            }
            assert_eq!(
                json(&graph.weakly_connected_components()),
                item["components"]
            );
        } else {
            let mut graph = w::Graph::default();
            for _ in 0..item["nodes"].as_u64().unwrap() {
                graph.add_node().unwrap();
            }
            for edge in edges {
                assert_eq!(graph.add_edge(node(&edge[0]), node(&edge[1])), Ok(true));
            }
            for n in removed {
                assert!(graph.remove_node(node(n)));
            }
            for p in paths {
                let path = graph.shortest_path(node(&p[0]), node(&p[1])).unwrap();
                assert_eq!(path, expected_path(&p[2]), "{item}");
            }
            assert_eq!(json(&graph.connected_components()), item["components"]);
        }
    }
}

#[test]
fn graph_wrappers_track_edges_and_reject_missing_nodes() {
    let mut graph = w::Graph::new();
    let (a, b) = (graph.add_node().unwrap(), graph.add_node().unwrap());
    assert_eq!(graph.add_edge(a, b), Ok(true));
    assert_eq!(graph.add_edge(b, a), Ok(false));
    assert_eq!((graph.node_count(), graph.edge_count()), (2, 1));
    assert_eq!(graph.neighbors(a), Ok(vec![b]));
    assert_eq!(graph.remove_edge(a, b), Ok(true));
    assert_eq!(graph.edge_count(), 0);
    assert!(graph.neighbors(99).is_err());
    assert!(graph.add_edge(a, 99).is_err());
    assert!(!graph.remove_node(99));

    let mut directed = w::DirectedGraph::new();
    let (a, b) = (directed.add_node().unwrap(), directed.add_node().unwrap());
    assert_eq!(directed.add_edge(a, b), Ok(true));
    assert_eq!(directed.successors(a), Ok(vec![b]));
    assert_eq!(directed.predecessors(b), Ok(vec![a]));
    assert_eq!(directed.successors(b), Ok(vec![]));
    assert_eq!((directed.node_count(), directed.edge_count()), (2, 1));
    assert_eq!(directed.remove_edge(a, b), Ok(true));
    assert_eq!(directed.remove_edge(a, b), Ok(false));
    assert!(directed.successors(99).is_err());
    assert!(directed.predecessors(99).is_err());
}

#[test]
fn periodic_spaces_wrap_and_validate_input() {
    let grid = w::PeriodicGrid::new(4, 3).unwrap();
    assert_eq!(grid.area(), 12);
    assert_eq!(grid.index(1, 2), Some(9));
    assert_eq!(grid.index(4, 0), None);
    assert_eq!(grid.coordinates(9), Some(vec![1, 2]));
    assert_eq!(grid.coordinates(12), None);
    let neighbors = grid.neighbors(0).unwrap();
    assert_eq!(neighbors.len(), 8);
    assert!(neighbors.contains(&3) && neighbors.contains(&8));
    assert_eq!(grid.neighbors(12), None);
    assert!(w::PeriodicGrid::new(0, 3).is_err());

    let space = w::PeriodicSpace2D::new(10.0, 10.0).unwrap();
    assert_eq!(space.wrap(-1.0, 12.0), Ok(vec![9.0, 2.0]));
    assert_eq!(space.distance(0.5, 0.0, 9.5, 0.0), Ok(1.0));
    assert_eq!(
        space.within_radius(0.0, 0.0, vec![9.5, 0.0, 5.0, 5.0, 0.0, 1.0], 1.0),
        Ok(vec![0, 2])
    );
    assert!(space.within_radius(0.0, 0.0, vec![1.0], 1.0).is_err());
    assert!(space.wrap(f64::NAN, 0.0).is_err());
    assert!(w::PeriodicSpace2D::new(-1.0, 1.0).is_err());
}

#[test]
fn parameter_grid_enumerates_axes_lazily() {
    let mut grid = w::ParameterGrid::new("[[1, 2], [0.5]]").unwrap();
    assert_eq!(grid.next_combination(), Some(vec![1.0, 0.5]));
    assert_eq!(grid.next_combination(), Some(vec![2.0, 0.5]));
    assert_eq!(grid.next_combination(), None);
    assert!(w::ParameterGrid::new("not json").is_err());
}

#[test]
fn event_queue_orders_cancels_and_reports_json() {
    let mut queue = w::EventQueue::default();
    let late = queue.schedule(5, 0, "late".into()).unwrap();
    let low = queue.schedule(2, 9, "low".into()).unwrap();
    let high = queue.schedule(2, 1, "high".into()).unwrap();
    assert_eq!(queue.length(), 3);
    assert_eq!(queue.cancel(late), Some("late".into()));
    assert_eq!(queue.cancel(late), None);
    let peeked = json(&queue.peek().unwrap());
    let first = json(&queue.pop().unwrap());
    assert_eq!(peeked, first);
    assert_eq!(first["id"], high.to_string());
    assert_eq!(first["time"], "2");
    assert_eq!(queue.now(), 2);
    assert_eq!(json(&queue.pop().unwrap())["id"], low.to_string());
    assert_eq!((queue.pop(), queue.peek(), queue.length()), (None, None, 0));
    assert!(queue.schedule(1, 0, "past".into()).is_err());
}

#[test]
fn schelling_wrapper_matches_core_and_restores_checkpoints() {
    let mut wrapped = w::Schelling::new(12, 10, 80, 40, 17).unwrap();
    let mut core = m::Schelling::new(12, 10, 80, 40, 17).unwrap();
    assert_eq!(wrapped.snapshot(), core.snapshot());
    assert_eq!(wrapped.agent_positions(), core.agent_positions());
    let divergence = wrapped.first_divergence(30, 5).unwrap();
    assert_eq!(divergence, m::json(&core.first_divergence(30, 5).unwrap()));
    assert_eq!(wrapped.step(3), m::json(&core.run(3)));

    let restored_from = wrapped.checkpoint();
    let mut restored = w::Schelling::from_checkpoint(&restored_from).unwrap();
    assert_eq!(restored.step_series(2), wrapped.step_series(2));
    assert_eq!(restored.step_traced(), wrapped.step_traced());
    assert_eq!(restored.step_sampled(4, 2), wrapped.step_sampled(4, 2));
    assert!(restored.step_sampled(4, 0).is_err());

    let cells = wrapped.snapshot();
    let rebuilt = w::Schelling::from_cells(12, 10, cells.clone(), 40, 17).unwrap();
    assert_eq!(rebuilt.snapshot(), cells);

    assert!(w::Schelling::new(12, 10, 101, 40, 17).is_err());
    assert!(w::Schelling::new(12, 10, 80, 101, 17).is_err());
    assert!(w::Schelling::from_cells(12, 10, vec![0; 3], 40, 17).is_err());
    assert!(w::Schelling::from_checkpoint("{}").is_err());
    assert!(wrapped.first_divergence(101, 5).is_err());
}

#[test]
fn compare_and_records_round_trip() {
    let compared =
        json(&w::compare(10, 10, 80, vec![30, 40].into(), vec![1, 2].into(), 5).unwrap());
    let core = m::compare(10, 10, 80, [30, 40], &[1, 2], 5).unwrap();
    assert_eq!(compared, serde_json::to_value(&core).unwrap());
    assert!(w::compare(10, 10, 80, vec![30].into(), vec![1].into(), 5).is_err());
    assert!(w::compare(10, 10, 101, vec![30, 40].into(), vec![1].into(), 5).is_err());

    let record = w::create_record(10, 10, 80, vec![30, 40], 3, 5).unwrap();
    let replayed = w::replay_record(&record).unwrap();
    assert_eq!(replayed, w::replay_record(&record).unwrap());
    assert!(w::create_record(10, 10, 80, vec![30], 3, 5).is_err());
    assert!(w::replay_record("not json").is_err());

    let revision = "0123456789abcdef0123456789abcdef01234567".to_string();
    let envelope = w::create_envelope(&record, revision, false).unwrap();
    assert_eq!(json(&envelope)["source_dirty"], false);
    assert_eq!(w::replay_envelope(&envelope).unwrap(), replayed);
    assert!(w::create_envelope(&record, "not a revision".into(), false).is_err());
    assert!(w::create_envelope("{}", "0".repeat(40), false).is_err());
    assert!(w::replay_envelope("{}").is_err());
}

#[test]
fn flock_wrapper_matches_core_and_validates_boids() {
    let boids = vec![1.0, 1.0, 0.5, 0.0, 1.5, 1.0, 0.0, 0.5, 8.0, 8.0, -0.5, 0.0];
    let mut wrapped = w::Flock::new(10.0, 10.0, 2.0, 0.5, 1.0, 0.1, boids.clone()).unwrap();
    let config = m::FlockConfig {
        width: 10.0,
        height: 10.0,
        radius: 2.0,
        separation: 0.5,
        speed: 1.0,
        dt: 0.1,
    };
    let core_boids = boids
        .chunks(4)
        .map(|b| m::Boid {
            x: b[0],
            y: b[1],
            vx: b[2],
            vy: b[3],
        })
        .collect();
    let mut core = m::Flock::new(config, core_boids).unwrap();
    assert_eq!(wrapped.neighbors(0), Ok(vec![1]));
    assert!(wrapped.neighbors(3).is_err());
    assert_eq!(wrapped.step(3), m::json(&core.run(3)));
    assert_eq!(wrapped.snapshot(), m::json(&core.snapshot()));

    let mut restored = w::Flock::from_checkpoint(&wrapped.checkpoint()).unwrap();
    assert_eq!(restored.step_series(2), wrapped.step_series(2));
    assert_eq!(restored.step_sampled(4, 2), wrapped.step_sampled(4, 2));
    assert!(restored.step_sampled(4, 0).is_err());

    assert!(w::Flock::new(10.0, 10.0, 2.0, 0.5, 1.0, 0.1, vec![1.0; 3]).is_err());
    assert!(w::Flock::new(-1.0, 10.0, 2.0, 0.5, 1.0, 0.1, boids).is_err());
    assert!(w::Flock::from_checkpoint("{}").is_err());
}

#[test]
fn crowd_wrapper_matches_shared_case() {
    let case = cases("tests/crowd.json");
    let (config, people) = (case["config"].to_string(), case["people"].to_string());
    let mut wrapped = w::Crowd::new(&config, &people).unwrap();
    let mut core = m::Crowd::new(
        serde_json::from_value(case["config"].clone()).unwrap(),
        serde_json::from_value(case["people"].clone()).unwrap(),
    )
    .unwrap();
    assert_eq!(wrapped.step(2), m::json(&core.run(2)));
    assert_eq!(wrapped.snapshot(), m::json(&core.snapshot()));
    let mut series = w::Crowd::new(&config, &people).unwrap();
    let mut sampled = w::Crowd::new(&config, &people).unwrap();
    assert_eq!(json(&series.step_series(4)).as_array().unwrap().len(), 4);
    assert!(sampled.step_sampled(4, 2).is_ok());
    assert!(sampled.step_sampled(4, 0).is_err());
    assert!(w::Crowd::new("{}", &people).is_err());
    assert!(w::Crowd::new(&config, "not json").is_err());
}

#[test]
fn economy_wrappers_match_core() {
    assert_eq!(
        w::exchange(20, 1, 9, 10).unwrap(),
        m::json(&m::Exchange::new(20, 1, 9).unwrap().run(10))
    );
    let mut exchange = w::Exchange::new(20, 1, 9).unwrap();
    exchange.step(5);
    let mut restored = w::Exchange::from_checkpoint(&exchange.checkpoint()).unwrap();
    assert_eq!(restored.balances(), exchange.balances());
    assert_eq!(restored.step(5), exchange.step(5));
    assert_eq!(
        restored.balances().iter().sum::<u64>(),
        exchange.balances().iter().sum::<u64>()
    );
    assert!(w::Exchange::from_checkpoint("{}").is_err());
    assert!(w::Exchange::new(0, 1, 9).is_err());

    let mut wrapped = w::Market::new(5, 3, 2).unwrap();
    let mut core = m::Market::new(5, 3, 2).unwrap();
    let (time, event) = core.next_event().unwrap().unwrap();
    let first = json(&wrapped.next_event().unwrap());
    assert_eq!(first["time"], time.to_string());
    assert_eq!(first["event"], serde_json::to_value(event).unwrap());
    assert_eq!(
        wrapped.run_events(3).unwrap(),
        m::json(&core.run_events(3).unwrap())
    );
    let later = wrapped.time() + 10;
    wrapped.restock(later, 2).unwrap();
    core.restock(later, 2).unwrap();
    assert_eq!(
        wrapped.run_until(later).unwrap(),
        m::json(&core.run_until(later).unwrap())
    );
    assert_eq!(wrapped.time(), later);
    assert!(wrapped.leave(0));
    assert!(!wrapped.leave(0), "a buyer can only leave once");
    assert!(!wrapped.leave(99));
    assert!(w::Market::new(1_000_001, 3, 2).is_err());
    assert!(w::market(1_000_001, 3, 2, 10).is_err());

    let mut empty = w::Market::new(0, 0, 2).unwrap();
    assert_eq!(json(&empty.next_event().unwrap()), Value::Null);
    let summary = json(&w::market(5, 3, 2, 10).unwrap());
    assert_eq!(
        summary,
        json(&m::json(
            &m::Market::new(5, 3, 2).unwrap().run_events(10).unwrap()
        ))
    );
}

#[test]
fn analytic_wrappers_match_core() {
    let mut walk = w::RandomWalk::new(5, 2, 3).unwrap();
    let mut core = m::RandomWalk::new(5, 2, 3).unwrap();
    assert_eq!(walk.step(4), m::json(&core.run(4)));
    assert_eq!(walk.observe(), m::json(&core.observe()));
    assert_eq!(walk.positions().len(), 10);
    assert_eq!(json(&walk.step_series(3)).as_array().unwrap().len(), 3);
    assert!(w::RandomWalk::new(5, 0, 3).is_err());

    let mut voter = w::Voter::new(6, 6, 50, 4).unwrap();
    let mut core = m::Voter::new(6, 6, 50, 4).unwrap();
    assert_eq!(voter.snapshot(), core.snapshot());
    assert_eq!(voter.step(3), m::json(&core.run(3)));
    let rebuilt = w::Voter::from_opinions(6, 6, voter.snapshot(), 4).unwrap();
    assert_eq!(rebuilt.snapshot(), voter.snapshot());
    assert!(w::Voter::from_opinions(6, 6, vec![0; 2], 4).is_err());
    assert!(w::Voter::new(6, 6, 101, 4).is_err());

    let mut ising = w::Ising::new(6, 6, 2.0, 0.0, 5).unwrap();
    let mut core = m::Ising::new(6, 6, 2.0, 0.0, 5).unwrap();
    assert_eq!(ising.snapshot(), core.snapshot());
    assert_eq!(ising.step(2), m::json(&core.run(2)));
    let rebuilt = w::Ising::from_spins(6, 6, ising.snapshot(), 2.0, 0.0, 5).unwrap();
    assert_eq!(rebuilt.snapshot(), ising.snapshot());
    assert!(w::Ising::from_spins(6, 6, vec![1; 2], 2.0, 0.0, 5).is_err());
    assert!(w::Ising::new(6, 6, -1.0, 0.0, 5).is_err());

    let mut percolation = w::Percolation::new(5, 5, 6).unwrap();
    let mut core = m::Percolation::new(5, 5, 6).unwrap();
    assert_eq!(percolation.step(10), m::json(&core.run(10)));
    assert_eq!(percolation.snapshot(), core.snapshot());
    assert_eq!(percolation.labels(), m::json(&core.labels()));
    assert!(w::Percolation::new(0, 5, 6).is_err());
}

#[test]
fn langton_wrapper_matches_core() {
    let mut ant = w::LangtonsAnt::new(16, 16, "RL", None).unwrap();
    let mut core = m::LangtonsAnt::new(16, 16, "RL").unwrap();
    assert_eq!(ant.step(50), m::json(&core.run(50)));
    assert_eq!(ant.observe(), m::json(&core.observe()));
    assert_eq!(ant.snapshot(), core.snapshot());
    assert_eq!(json(&ant.step_series(3)).as_array().unwrap().len(), 3);
    let pair = w::LangtonsAnt::new(8, 8, "RLN", Some(vec![1, 2, 3, 4, 5, 0])).unwrap();
    assert_eq!(pair.ants(), [1, 2, 3, 4, 5, 0]);
    assert!(w::LangtonsAnt::new(8, 8, "RL", Some(vec![1, 2])).is_err());
    assert!(w::LangtonsAnt::new(8, 8, "RL", Some(vec![1, 2, 260])).is_err());
    assert!(w::LangtonsAnt::new(4096, 4096, "RL", None).is_err());
}

#[test]
fn automaton_and_unbounded_ant_wrappers_match_core() {
    let mut life = w::CellularAutomaton::random(8, 8, 40, 3, None, None).unwrap();
    let mut core =
        m::CellularAutomaton::random(8, 8, "B3/S23", 40, m::BoundaryCondition::Periodic, 3)
            .unwrap();
    assert_eq!(life.step(4), m::json(&core.run(4)));
    assert_eq!(life.observe(), m::json(&core.observe()));
    assert_eq!(life.snapshot(), core.snapshot());
    assert_eq!(json(&life.step_series(2)).as_array().unwrap().len(), 2);
    let walls = Some("absorbing".into());
    assert!(w::CellularAutomaton::new(3, 3, vec![0; 9], Some("B36/S23".into()), walls).is_ok());
    assert!(w::CellularAutomaton::new(3, 3, vec![0; 9], None, Some("open".into())).is_err());

    let mut ant = w::UnboundedAnt::new(None, None).unwrap();
    let mut core = m::UnboundedAnt::new("RL", &[(0, 0, 0)]).unwrap();
    assert_eq!(ant.step(30), m::json(&core.run(30)));
    assert_eq!(ant.observe(), m::json(&core.observe()));
    assert_eq!(json(&ant.step_series(1)).as_array().unwrap().len(), 1);
    assert_eq!(ant.ants().len(), 3);
    assert_eq!(ant.cells().len() % 3, 0);
    assert!(w::UnboundedAnt::new(None, Some(vec![1])).is_err());
    assert!(w::UnboundedAnt::new(None, Some(vec![0, 0, 260])).is_err());
}

#[test]
fn traffic_and_foraging_wrappers_match_core() {
    let mut road = w::Traffic::new(50, 10, 5, 20, 3).unwrap();
    let mut core = m::Traffic::new(50, 10, 5, 20, 3).unwrap();
    assert_eq!(road.step(20), m::json(&core.run(20)));
    assert_eq!(road.observe(), m::json(&core.observe()));
    assert_eq!(road.positions(), core.positions());
    assert_eq!(road.speeds(), core.speeds());
    assert_eq!(json(&road.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::Traffic::new(5, 6, 5, 20, 3).is_err());

    let mut colony = w::AntForaging::new(20, 20, 10, 0.1, 0.1, 3).unwrap();
    let mut core = m::AntForaging::new(20, 20, 10, 0.1, 0.1, 3).unwrap();
    assert_eq!(colony.step(20), m::json(&core.run(20)));
    assert_eq!(colony.observe(), m::json(&core.observe()));
    assert_eq!(colony.food(), core.food());
    assert_eq!(colony.pheromone(), core.pheromone());
    assert_eq!(colony.ants().len(), 30);
    assert_eq!(json(&colony.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::AntForaging::new(2, 2, 10, 0.1, 0.1, 3).is_err());

    let mut flock = w::Flock::new(10., 10., 2., 1., 1., 0.1, vec![1., 1., 0.5, 0.]).unwrap();
    flock.set_weights(0.0, 0.0, 0.0).unwrap();
    assert!(flock.set_weights(-1.0, 0.0, 0.0).is_err());
}

#[test]
fn economy_and_game_wrappers_match_core() {
    let mut town = w::Sugarscape::new(12, 12, 30, 10, 80, 3).unwrap();
    let mut core = m::Sugarscape::new(12, 12, 30, 10, 80, 3).unwrap();
    assert_eq!(town.step(10), m::json(&core.run(10)));
    assert_eq!(town.observe(), m::json(&core.observe()));
    assert_eq!(town.sugar(), core.sugar());
    assert_eq!(town.agents().len(), core.agents().len() * 2);
    assert_eq!(json(&town.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::Sugarscape::new(2, 2, 1, 0, 0, 0).is_err());

    let mut game = w::MinorityGame::new(11, 2, 2, 3).unwrap();
    let mut core = m::MinorityGame::new(11, 2, 2, 3).unwrap();
    assert_eq!(game.step(10), m::json(&core.run(10)));
    assert_eq!(game.observe(), m::json(&core.observe()));
    assert_eq!(game.wins(), core.wins());
    assert_eq!(json(&game.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::MinorityGame::new(10, 2, 2, 3).is_err());

    let payoffs = vec![-2, 2, 0, 1];
    let mut game = w::EvolutionaryGame::new(100, 50, payoffs, 0.01, 3).unwrap();
    let mut core = m::EvolutionaryGame::new(100, 50, [-2, 2, 0, 1], 0.01, 3).unwrap();
    assert_eq!(game.step(10), m::json(&core.run(10)));
    assert_eq!(game.observe(), m::json(&core.observe()));
    assert_eq!(game.snapshot(), core.snapshot());
    assert_eq!(json(&game.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::EvolutionaryGame::new(100, 50, vec![1], 0.0, 3).is_err());
}

#[test]
fn math_model_wrappers_match_core() {
    let mut pile = w::Sandpile::new(6, 5, 3).unwrap();
    let mut core = m::Sandpile::new(6, 5, 3).unwrap();
    assert_eq!(pile.step(50), m::json(&core.run(50)));
    pile.add_grain(4).unwrap();
    core.add_grain(4).unwrap();
    assert_eq!(pile.observe(), m::json(&core.observe()));
    assert_eq!(pile.snapshot(), core.snapshot());
    assert_eq!(json(&pile.step_series(2)).as_array().unwrap().len(), 2);
    assert!(pile.add_grain(30).is_err());
    assert!(w::Sandpile::from_heights(2, 2, vec![3; 4], 0).is_ok());
    assert!(w::Sandpile::new(4096, 4096, 0).is_err());

    let mut town = w::Epidemic::new(6, 5, 3, 0.3, 0.2, 0.1, 3).unwrap();
    let mut core = m::Epidemic::new(6, 5, 3, 0.3, 0.2, 0.1, 3).unwrap();
    assert_eq!(town.step(10), m::json(&core.run(10)));
    assert_eq!(town.observe(), m::json(&core.observe()));
    assert_eq!(town.snapshot(), core.snapshot());
    assert_eq!(json(&town.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::Epidemic::from_states(3, 3, vec![0; 9], 0.1, 0.1, 0.0, 0).is_ok());
    assert!(w::Epidemic::new(6, 5, 31, 0.3, 0.2, 0.1, 3).is_err());

    let mut net = w::PreferentialAttachment::new(40, 2, 3).unwrap();
    let mut core = m::PreferentialAttachment::new(40, 2, 3).unwrap();
    assert_eq!(net.step(10), m::json(&core.run(10)));
    assert_eq!(net.observe(), m::json(&core.observe()));
    assert_eq!(net.degrees(), core.degrees());
    assert_eq!(net.edges(), core.edges());
    assert_eq!(json(&net.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::PreferentialAttachment::new(1 << 23, 2, 0).is_err());
}

#[test]
fn social_model_wrappers_match_core() {
    let mut town = w::CulturalDissemination::new(5, 4, 3, 4, 3).unwrap();
    let mut core = m::CulturalDissemination::new(5, 4, 3, 4, 3).unwrap();
    assert_eq!(town.step(10), m::json(&core.run(10)));
    assert_eq!(town.observe(), m::json(&core.observe()));
    assert_eq!(town.snapshot(), core.snapshot());
    assert_eq!(json(&town.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::CulturalDissemination::from_traits(2, 1, 1, vec![0, 0], 0).is_ok());
    assert!(w::CulturalDissemination::new(2048, 2048, 2, 4, 0).is_err());

    let mut group = w::BoundedConfidence::new(30, 100_000, 25, 3).unwrap();
    let mut core = m::BoundedConfidence::new(30, 100_000, 25, 3).unwrap();
    assert_eq!(group.step(10), m::json(&core.run(10)));
    assert_eq!(group.observe(), m::json(&core.observe()));
    assert_eq!(group.opinions(), core.opinions());
    assert_eq!(json(&group.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::BoundedConfidence::from_opinions(vec![0, 1], 5, 50, 0).is_ok());
    assert!(w::BoundedConfidence::new(1, 0, 25, 3).is_err());

    let mut crowd = w::ThresholdCascade::new(20, 0, 5, 3).unwrap();
    let mut core = m::ThresholdCascade::new(20, 0, 5, 3).unwrap();
    assert_eq!(crowd.step(3), m::json(&core.run(3)));
    assert_eq!(crowd.observe(), m::json(&core.observe()));
    assert_eq!(crowd.snapshot(), core.snapshot());
    assert_eq!(crowd.thresholds(), core.thresholds());
    assert_eq!(json(&crowd.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::ThresholdCascade::from_thresholds(vec![0]).is_ok());
    assert!(w::ThresholdCascade::new(20, 6, 5, 3).is_err());
}

#[test]
fn economic_model_wrappers_match_core() {
    let mut market = w::DoubleAuction::new(10, 9, 50, true, 3).unwrap();
    let mut core = m::DoubleAuction::new(10, 9, 50, true, 3).unwrap();
    assert_eq!(market.step(100), m::json(&core.run(100)));
    assert_eq!(market.observe(), m::json(&core.observe()));
    assert_eq!(market.values(), core.values());
    assert_eq!(market.costs(), core.costs());
    assert_eq!(market.prices(), core.prices());
    assert_eq!(json(&market.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::DoubleAuction::from_values(vec![5], vec![1], 10, false, 0).is_ok());
    assert!(w::DoubleAuction::new(0, 9, 50, true, 3).is_err());

    let mut ants = w::Herding::new(20, 10, 0.1, 0.5, 3).unwrap();
    let mut core = m::Herding::new(20, 10, 0.1, 0.5, 3).unwrap();
    assert_eq!(ants.step(100), m::json(&core.run(100)));
    assert_eq!(ants.observe(), m::json(&core.observe()));
    assert_eq!(json(&ants.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::Herding::new(20, 21, 0.1, 0.5, 3).is_err());

    let mut town = w::SpatialDilemma::new(8, 7, 70, 185, 3).unwrap();
    let mut core = m::SpatialDilemma::new(8, 7, 70, 185, 3).unwrap();
    assert_eq!(town.step(10), m::json(&core.run(10)));
    assert_eq!(town.observe(), m::json(&core.observe()));
    assert_eq!(town.snapshot(), core.snapshot());
    assert_eq!(json(&town.step_series(2)).as_array().unwrap().len(), 2);
    assert!(w::SpatialDilemma::from_strategies(3, 3, vec![0; 9], 185).is_ok());
    assert!(w::SpatialDilemma::new(4096, 4096, 50, 185, 3).is_err());
}
