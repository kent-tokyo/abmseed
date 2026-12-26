//! Compares the implementation with vectors computed by the Lean definitions
//! that `formal/` proves theorems about (`formal/Vectors.lean`).
use abmseed_core::{BoundaryCondition, Grid, sample};

#[test]
fn sampling_boundaries_and_neighbors_match_lean() {
    let mut counts = [0; 3];
    for line in include_str!("lean_vectors.txt").lines() {
        if line.starts_with('#') {
            continue;
        }
        let f: Vec<&str> = line.split(' ').collect();
        let n = |i: usize| f[i].parse::<u64>().unwrap();
        let small = |i: usize| u32::try_from(n(i)).unwrap();
        match f[0] {
            "sample" => {
                let got = sample(n(1), n(2), small(3), small(4), small(5));
                assert_eq!(got, small(6), "{line}");
                counts[0] += 1;
            }
            "boundary" => {
                let boundary = BoundaryCondition::from_name(f[1]).unwrap();
                let got = boundary.resolve(f[2].parse().unwrap(), small(3));
                assert_eq!(got, f[4].parse().ok(), "{line}");
                counts[1] += 1;
            }
            "neighbors" => {
                let grid = Grid::new(small(1), small(2)).unwrap();
                let got = grid.neighbors(small(3)).unwrap();
                let expected: Vec<u32> = (4..12).map(small).collect();
                assert_eq!(got.to_vec(), expected, "{line}");
                counts[2] += 1;
            }
            other => panic!("unknown vector {other}"),
        }
    }
    assert!(counts.iter().all(|&c| c > 0), "{counts:?}");
}
