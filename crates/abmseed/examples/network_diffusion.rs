//! A small synchronous diffusion model on an undirected network.
use abmseed::{Graph, Model, sample};

struct Diffusion {
    graph: Graph,
    informed: Vec<bool>,
    seed: u64,
    tick: u64,
}

impl Model for Diffusion {
    type Output = usize;

    fn step(&mut self) {
        let mut next = self.informed.clone();
        for (id, informed) in next.iter_mut().enumerate() {
            if *informed {
                continue;
            }
            let has_informed_neighbor = self
                .graph
                .neighbors(id as u32)
                .unwrap()
                .iter()
                .any(|&neighbor| self.informed[neighbor as usize]);
            if has_informed_neighbor && sample(self.seed, self.tick, id as u32, 0, 100) < 50 {
                *informed = true;
            }
        }
        self.informed = next;
        self.tick += 1;
    }

    fn observe(&self) -> usize {
        self.informed.iter().filter(|&&informed| informed).count()
    }
}

fn example(seed: u64) -> Diffusion {
    let mut graph = Graph::new();
    for _ in 0..6 {
        graph.add_node().unwrap();
    }
    for (a, b) in [(0, 1), (1, 2), (2, 3), (3, 4)] {
        graph.add_edge(a, b).unwrap();
    }
    Diffusion {
        graph,
        informed: vec![true, false, false, false, false, false],
        seed,
        tick: 0,
    }
}

fn main() {
    let mut model = example(17);
    println!("tick,informed");
    println!("0,{}", model.observe());
    for tick in 1..=10 {
        model.step();
        println!("{tick},{}", model.observe());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn synchronous_diffusion_is_repeatable_and_respects_edges() {
        let mut first = example(17);
        let mut second = example(17);
        for _ in 0..20 {
            let before = first.informed.clone();
            first.step();
            second.step();
            assert_eq!(first.informed, second.informed);
            assert!(!first.informed[5]); // Node 5 is isolated.
            for (id, &was_informed) in before.iter().enumerate() {
                if !was_informed && first.informed[id] {
                    assert!(
                        first
                            .graph
                            .neighbors(id as u32)
                            .unwrap()
                            .iter()
                            .any(|&neighbor| before[neighbor as usize])
                    );
                }
            }
        }
    }
}
