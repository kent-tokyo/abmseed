//! Simultaneous binary actions. False is cooperation, true is defection.
//! Payoff rows are CC, CD, DC, DD. Each pair scores left then right.
#![forbid(unsafe_code)]

use abmseed_core::draw;
pub type Matrix = [[i32; 2]; 4];
pub const PRISONERS_DILEMMA: Matrix = [[3, 3], [0, 5], [5, 0], [1, 1]];
pub const CHICKEN: Matrix = [[3, 3], [1, 5], [5, 1], [0, 0]];
pub const STAG_HUNT: Matrix = [[4, 4], [0, 3], [3, 0], [2, 2]];
pub const MATCHING_PENNIES: Matrix = [[1, -1], [-1, 1], [-1, 1], [1, -1]];

#[derive(Clone, Copy, Debug)]
pub enum Strategy {
    Cooperate,
    Defect,
    TitForTat,
    Grim,
    Pavlov,
    Random,
    Suspicious,
    TwoTats,
}
impl std::str::FromStr for Strategy {
    type Err = &'static str;
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        Ok(match s {
            "cooperate" => Self::Cooperate,
            "defect" => Self::Defect,
            "tit_for_tat" => Self::TitForTat,
            "grim" => Self::Grim,
            "pavlov" => Self::Pavlov,
            "random" => Self::Random,
            "suspicious" => Self::Suspicious,
            "two_tats" => Self::TwoTats,
            _ => return Err("unknown strategy"),
        })
    }
}
#[derive(Default, Clone, Copy)]
struct Memory {
    own: bool,
    other: bool,
    previous: bool,
    betrayed: bool,
}
impl Memory {
    fn decide(self, s: Strategy, tick: u32, random: u64) -> bool {
        match s {
            Strategy::Cooperate => false,
            Strategy::Defect => true,
            Strategy::TitForTat => self.other,
            Strategy::Grim => self.betrayed,
            Strategy::Pavlov => self.own != self.other,
            Strategy::Random => random >> 63 != 0,
            Strategy::Suspicious => tick == 0 || self.other,
            Strategy::TwoTats => self.other && self.previous,
        }
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Round {
    pub intended: [bool; 2],
    pub played: [bool; 2],
    pub scores: [i32; 2],
}
#[derive(Clone, Copy)]
pub struct Game {
    pub matrix: Matrix,
    pub rounds: u32,
    pub seed: u64,
    pub noise: f64,
}
impl Game {
    /// Stream rounds with constant memory. Noise independently flips each intended move.
    pub fn play(self, players: [Strategy; 2]) -> Result<impl Iterator<Item = Round>, &'static str> {
        if self.rounds == 0 || !(0.0..=1.0).contains(&self.noise) {
            return Err("positive rounds and noise in [0,1] required");
        }
        let mut memory = [Memory::default(); 2];
        Ok((0..self.rounds).map(move |tick| {
            let rand = |i: usize, stream| draw(self.seed, tick.into(), i as u32, stream);
            let intended = std::array::from_fn(|i| memory[i].decide(players[i], tick, rand(i, 0)));
            let played = std::array::from_fn(|i| {
                let uniform = (rand(i, 1) >> 11) as f64 / (1u64 << 53) as f64;
                intended[i] ^ (uniform < self.noise)
            });
            memory = std::array::from_fn(|i| Memory {
                own: played[i],
                other: played[1 - i],
                previous: memory[i].other,
                betrayed: memory[i].betrayed || played[1 - i],
            });
            Round {
                intended,
                played,
                scores: self.matrix[2 * played[0] as usize + played[1] as usize],
            }
        }))
    }
    /// Each ordered pair plays once, so both roles are equally represented.
    pub fn tournament(self, players: &[Strategy]) -> Result<Vec<i128>, &'static str> {
        if players.len() < 2 || players.len() > u32::MAX as usize {
            return Err("need 2..=2^32-1 players");
        }
        let mut totals = vec![0i128; players.len()];
        for (i, &a) in players.iter().enumerate() {
            for (j, &b) in players.iter().enumerate() {
                if i == j {
                    continue;
                }
                let game = Self {
                    seed: draw(self.seed, i as u64, j as u32, 2),
                    ..self
                };
                for round in game.play([a, b])? {
                    totals[i] += i128::from(round.scores[0]);
                    totals[j] += i128::from(round.scores[1]);
                }
            }
        }
        Ok(totals)
    }
}
/// Zero-based first differing move. Simultaneous differences retain both seats.
pub fn first_difference(a: &[Round], b: &[Round]) -> Option<(usize, [bool; 2])> {
    for (tick, (x, y)) in a.iter().zip(b).enumerate() {
        if x.played != y.played {
            return Some((tick, std::array::from_fn(|i| x.played[i] != y.played[i])));
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;
    use Strategy::*;
    #[test]
    fn feedback() {
        let game = Game {
            matrix: PRISONERS_DILEMMA,
            rounds: 3,
            seed: 42,
            noise: 0.,
        };
        let history = |s| game.play([s, Defect]).unwrap().collect::<Vec<_>>();
        let a = history(TitForTat);
        assert_eq!(
            a.iter().map(|r| r.scores).collect::<Vec<_>>(),
            [[0, 5], [1, 1], [1, 1]]
        );
        assert_eq!(
            first_difference(&a, &history(TwoTats)),
            Some((1, [true, false]))
        );
        assert_eq!(game.tournament(&[Cooperate, Defect]).unwrap(), [0, 30]);
        assert!(
            Game {
                noise: f64::NAN,
                ..game
            }
            .play([Random, Random])
            .is_err()
        );
        let noisy = Game { noise: 1., ..game }
            .play([TitForTat, Cooperate])
            .unwrap()
            .collect::<Vec<_>>();
        assert_eq!(noisy[1].intended, [true, false]);
        assert_eq!(noisy[1].played, [false, true]);
    }
}
