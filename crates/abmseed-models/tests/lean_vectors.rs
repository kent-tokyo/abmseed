//! Compares the implementation with vectors computed by the Lean definitions
//! that `formal/` proves theorems about (`formal/Vectors.lean`).
use abmseed_core::Model;
use abmseed_models::{
    Ant, CulturalDissemination, DoubleAuction, LangtonsAnt, PreferentialAttachment, Sandpile,
    SpatialDilemma, ThresholdCascade, Traffic,
};

#[test]
fn models_match_lean() {
    let mut counts = [0; 8];
    for line in include_str!("lean_vectors.txt").lines() {
        if line.starts_with('#') {
            continue;
        }
        let f: Vec<&str> = line.split(' ').collect();
        let n = |i: usize| f[i].parse::<u64>().unwrap();
        let small = |i: usize| u32::try_from(n(i)).unwrap();
        let bytes =
            |fields: &[&str]| -> Vec<u8> { fields.iter().map(|c| c.parse().unwrap()).collect() };
        match f[0] {
            "traffic" => {
                let cars = small(2) as usize;
                let slowdown = u8::try_from(n(4)).unwrap();
                let mut road = Traffic::new(small(1), small(2), small(3), slowdown, n(5)).unwrap();
                for _ in 0..n(6) {
                    road.step();
                }
                let positions: Vec<u32> = (7..7 + cars).map(small).collect();
                let speeds: Vec<u32> = (7 + cars..7 + 2 * cars).map(small).collect();
                assert_eq!(road.positions(), positions, "{line}");
                assert_eq!(road.speeds(), speeds, "{line}");
                counts[0] += 1;
            }
            "ant" => {
                let (width, height) = (small(1), small(2));
                let count = n(5) as usize;
                let read = |at: usize| Ant {
                    x: small(at),
                    y: small(at + 1),
                    heading: u8::try_from(n(at + 2)).unwrap(),
                };
                let start = (0..count).map(|i| read(6 + 3 * i)).collect();
                let mut model = LangtonsAnt::with_ants(width, height, f[3], start).unwrap();
                for _ in 0..n(4) {
                    model.step();
                }
                let ants: Vec<Ant> = (0..count).map(|i| read(6 + 3 * (count + i))).collect();
                assert_eq!(model.ants(), ants, "{line}");
                let cells: Vec<u8> = f[6 + 6 * count..]
                    .iter()
                    .map(|c| c.parse().unwrap())
                    .collect();
                assert_eq!(model.snapshot(), cells, "{line}");
                counts[1] += 1;
            }
            "sandpile" => {
                let mut model = Sandpile::new(small(1), small(2), n(3)).unwrap();
                for _ in 0..n(4) {
                    model.step();
                }
                let stats = model.observe();
                assert_eq!(
                    (stats.lost, stats.avalanche, u64::from(stats.area)),
                    (n(5), n(6), n(7)),
                    "{line}"
                );
                assert_eq!(model.snapshot(), bytes(&f[8..]), "{line}");
                counts[2] += 1;
            }
            "cascade" => {
                let mut model = ThresholdCascade::new(small(1), small(2), small(3), n(4)).unwrap();
                for _ in 0..n(5) {
                    model.step();
                }
                assert_eq!(model.snapshot(), bytes(&f[6..]), "{line}");
                counts[3] += 1;
            }
            "auction" => {
                let mut model =
                    DoubleAuction::new(small(1), small(2), small(3), n(4) == 1, n(5)).unwrap();
                for _ in 0..n(6) {
                    model.step();
                }
                assert_eq!(
                    model.observe().surplus,
                    f[7].parse::<i64>().unwrap(),
                    "{line}"
                );
                let prices: Vec<u32> = (8..f.len()).map(small).collect();
                assert_eq!(model.prices(), prices, "{line}");
                counts[4] += 1;
            }
            "attachment" => {
                let nodes = small(1);
                let mut model = PreferentialAttachment::new(nodes, small(2), n(3)).unwrap();
                for _ in 0..nodes {
                    model.step();
                }
                let degrees: Vec<u32> = (4..4 + nodes as usize).map(small).collect();
                let ends: Vec<u32> = (4 + nodes as usize..f.len()).map(small).collect();
                assert_eq!(model.degrees(), degrees, "{line}");
                assert_eq!(model.edges(), ends, "{line}");
                counts[5] += 1;
            }
            "culture" => {
                let mut model =
                    CulturalDissemination::new(small(1), small(2), small(3), small(4), n(5))
                        .unwrap();
                for _ in 0..n(6) {
                    model.step();
                }
                assert_eq!(model.snapshot(), bytes(&f[7..]), "{line}");
                counts[6] += 1;
            }
            "dilemma" => {
                let cooperators = u8::try_from(n(3)).unwrap();
                let mut model =
                    SpatialDilemma::new(small(1), small(2), cooperators, small(4), n(5)).unwrap();
                for _ in 0..n(6) {
                    model.step();
                }
                assert_eq!(model.snapshot(), bytes(&f[7..]), "{line}");
                counts[7] += 1;
            }
            other => panic!("unknown vector {other}"),
        }
    }
    assert!(counts.iter().all(|&c| c > 0), "{counts:?}");
}
