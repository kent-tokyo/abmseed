//! Run with cargo run --release -p abmseed-games --example throughput
use abmseed_games::{Game, PRISONERS_DILEMMA, Strategy::*};
use std::{hint::black_box, time::Instant};
fn main() {
    let players = [
        Cooperate, Defect, TitForTat, Grim, Pavlov, Random, Suspicious, TwoTats,
    ];
    let game = Game {
        matrix: PRISONERS_DILEMMA,
        seed: 17,
        rounds: 20000,
        noise: 0.01,
    };
    let reference = game.tournament(&players).unwrap();
    println!("trial,rounds,elapsed_ns");
    for trial in 1..=7 {
        let start = Instant::now();
        let result = black_box(game).tournament(black_box(&players)).unwrap();
        let ns = start.elapsed().as_nanos();
        assert_eq!(result, reference);
        println!("{trial},{},{ns}", game.rounds * 56);
    }
}
