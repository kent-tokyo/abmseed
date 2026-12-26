//! Models with exact or well-known analytical results. Statistics are JSON strings.
use abmseed_models as m;
use m::Model;
use wasm_bindgen::prelude::*;

macro_rules! stepping {
    ($name:ident) => {
        #[wasm_bindgen]
        impl $name {
            pub fn step(&mut self, steps: u32) -> String {
                m::json(&self.0.run(steps))
            }
            /// JSON statistics after each completed step.
            pub fn step_series(&mut self, steps: u32) -> String {
                m::observed_json(&mut self.0, steps)
            }
            pub fn observe(&self) -> String {
                m::json(&self.0.observe())
            }
        }
    };
}

/// Independent simple symmetric random walks on Z^d starting at the origin.
#[wasm_bindgen]
pub struct RandomWalk(m::RandomWalk);
stepping!(RandomWalk);
#[wasm_bindgen]
impl RandomWalk {
    #[wasm_bindgen(constructor)]
    pub fn new(walkers: u32, dimensions: u32, seed: u64) -> Result<RandomWalk, String> {
        crate::fits(walkers.into())?;
        Ok(Self(m::RandomWalk::new(walkers, dimensions, seed)?))
    }
    /// Coordinates of every walker as a BigInt64Array, `dimensions` values per walker.
    pub fn positions(&self) -> Vec<i64> {
        self.0.positions().to_vec()
    }
}

/// Synchronous voter model on a periodic grid.
#[wasm_bindgen]
pub struct Voter(m::Voter);
stepping!(Voter);
#[wasm_bindgen]
impl Voter {
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32, density: u8, seed: u64) -> Result<Voter, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Voter::new(width, height, density, seed)?))
    }
    pub fn from_opinions(
        width: u32,
        height: u32,
        opinions: Vec<u8>,
        seed: u64,
    ) -> Result<Voter, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Voter::from_opinions(
            width, height, opinions, seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}

/// Two-dimensional Ising model with checkerboard heat-bath sweeps.
#[wasm_bindgen]
pub struct Ising(m::Ising);
stepping!(Ising);
#[wasm_bindgen]
impl Ising {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        temperature: f64,
        field: f64,
        seed: u64,
    ) -> Result<Ising, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Ising::new(
            width,
            height,
            temperature,
            field,
            seed,
        )?))
    }
    pub fn from_spins(
        width: u32,
        height: u32,
        spins: Vec<i8>,
        temperature: f64,
        field: f64,
        seed: u64,
    ) -> Result<Ising, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Ising::from_spins(
            width,
            height,
            spins,
            temperature,
            field,
            seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<i8> {
        self.0.snapshot().to_vec()
    }
}

/// Site percolation opened one site at a time in a seeded random order.
#[wasm_bindgen]
pub struct Percolation(m::Percolation);
stepping!(Percolation);
#[wasm_bindgen]
impl Percolation {
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32, seed: u64) -> Result<Percolation, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Percolation::new(width, height, seed)?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot()
    }
    /// JSON array with the smallest cell index of each site's cluster, or null when closed.
    pub fn labels(&self) -> String {
        m::json(&self.0.labels())
    }
}

/// Langton's ant on a periodic grid. Ants are flat (x, y, heading) triples.
#[wasm_bindgen]
pub struct LangtonsAnt(m::LangtonsAnt);
stepping!(LangtonsAnt);
#[wasm_bindgen]
impl LangtonsAnt {
    /// One ant in the middle of a blank grid unless `ants` is given.
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        rule: &str,
        ants: Option<Vec<u32>>,
    ) -> Result<LangtonsAnt, String> {
        crate::fits_grid(width, height)?;
        let Some(flat) = ants else {
            return Ok(Self(m::LangtonsAnt::new(width, height, rule)?));
        };
        let (triples, rest) = flat.as_chunks::<3>();
        if !rest.is_empty() {
            return Err("ants require x,y,heading triples".into());
        }
        let ants = triples
            .iter()
            .map(|&[x, y, heading]| {
                let heading = u8::try_from(heading).map_err(|_| "invalid ant")?;
                Ok::<_, &str>(m::Ant { x, y, heading })
            })
            .collect::<Result<_, _>>()?;
        Ok(Self(m::LangtonsAnt::with_ants(width, height, rule, ants)?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
    /// Current x, y and heading of every ant in ID order.
    pub fn ants(&self) -> Vec<u32> {
        self.0
            .ants()
            .iter()
            .flat_map(|a| [a.x, a.y, u32::from(a.heading)])
            .collect()
    }
}

/// Two-state cellular automaton with a rule such as "B3/S23".
#[wasm_bindgen]
pub struct CellularAutomaton(m::CellularAutomaton);
stepping!(CellularAutomaton);
#[wasm_bindgen]
impl CellularAutomaton {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        cells: Vec<u8>,
        rule: Option<String>,
        boundary: Option<String>,
    ) -> Result<CellularAutomaton, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::CellularAutomaton::new(
            width,
            height,
            rule.as_deref().unwrap_or("B3/S23"),
            cells,
            boundary_named(boundary)?,
        )?))
    }
    /// Each cell is alive with probability `density` percent.
    pub fn random(
        width: u32,
        height: u32,
        density: u8,
        seed: u64,
        rule: Option<String>,
        boundary: Option<String>,
    ) -> Result<CellularAutomaton, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::CellularAutomaton::random(
            width,
            height,
            rule.as_deref().unwrap_or("B3/S23"),
            density,
            boundary_named(boundary)?,
            seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}

fn boundary_named(name: Option<String>) -> Result<m::BoundaryCondition, String> {
    Ok(m::BoundaryCondition::from_name(
        name.as_deref().unwrap_or("periodic"),
    )?)
}

/// Langton's ant on the unbounded plane.
#[wasm_bindgen]
pub struct UnboundedAnt(m::UnboundedAnt);
stepping!(UnboundedAnt);
#[wasm_bindgen]
impl UnboundedAnt {
    /// `ants` are flat (x, y, heading) triples; one ant at the origin by default.
    #[wasm_bindgen(constructor)]
    pub fn new(rule: Option<String>, ants: Option<Vec<i32>>) -> Result<UnboundedAnt, String> {
        let flat = ants.unwrap_or_else(|| vec![0, 0, 0]);
        let (triples, rest) = flat.as_chunks::<3>();
        if !rest.is_empty() {
            return Err("ants require x,y,heading triples".into());
        }
        let ants = triples
            .iter()
            .map(|&[x, y, heading]| {
                let heading = u8::try_from(heading).map_err(|_| "invalid ant")?;
                Ok::<_, &str>((i64::from(x), i64::from(y), heading))
            })
            .collect::<Result<Vec<_>, _>>()?;
        Ok(Self(m::UnboundedAnt::new(
            rule.as_deref().unwrap_or("RL"),
            &ants,
        )?))
    }
    /// Colored cells as flat (x, y, color) triples in (x, y) order.
    pub fn cells(&self) -> Vec<i64> {
        self.0
            .cells()
            .iter()
            .flat_map(|(x, y, c)| [x, y, i64::from(c)])
            .collect()
    }
    /// Flat (x, y, heading) triples in ID order.
    pub fn ants(&self) -> Vec<i64> {
        self.0
            .ants()
            .into_iter()
            .flat_map(|(x, y, h)| [x, y, i64::from(h)])
            .collect()
    }
}

/// Nagel-Schreckenberg traffic on a ring road.
#[wasm_bindgen]
pub struct Traffic(m::Traffic);
stepping!(Traffic);
#[wasm_bindgen]
impl Traffic {
    #[wasm_bindgen(constructor)]
    pub fn new(
        length: u32,
        cars: u32,
        max_speed: u32,
        slowdown: u8,
        seed: u64,
    ) -> Result<Traffic, String> {
        crate::fits(length.into())?;
        Ok(Self(m::Traffic::new(
            length, cars, max_speed, slowdown, seed,
        )?))
    }
    pub fn positions(&self) -> Vec<u32> {
        self.0.positions().to_vec()
    }
    pub fn speeds(&self) -> Vec<u32> {
        self.0.speeds().to_vec()
    }
}

/// Ants carrying food to a nest along pheromone trails.
#[wasm_bindgen]
pub struct AntForaging(m::AntForaging);
stepping!(AntForaging);
#[wasm_bindgen]
impl AntForaging {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        ants: u32,
        evaporation: f64,
        diffusion: f64,
        seed: u64,
    ) -> Result<AntForaging, String> {
        Ok(Self(m::AntForaging::new(
            width,
            height,
            ants,
            evaporation,
            diffusion,
            seed,
        )?))
    }
    pub fn food(&self) -> Vec<u32> {
        self.0.food().to_vec()
    }
    pub fn pheromone(&self) -> Vec<f64> {
        self.0.pheromone().to_vec()
    }
    /// Flat (x, y, carrying) triples in ID order.
    pub fn ants(&self) -> Vec<u32> {
        self.0
            .ants()
            .iter()
            .flat_map(|a| [a.x, a.y, u32::from(a.carrying)])
            .collect()
    }
}

/// Sugarscape with a wealth tax and redistribution.
#[wasm_bindgen]
pub struct Sugarscape(m::Sugarscape);
stepping!(Sugarscape);
#[wasm_bindgen]
impl Sugarscape {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        agents: u32,
        tax: u8,
        redistribution: u8,
        seed: u64,
    ) -> Result<Sugarscape, String> {
        Ok(Self(m::Sugarscape::new(
            width,
            height,
            agents,
            tax,
            redistribution,
            seed,
        )?))
    }
    pub fn sugar(&self) -> Vec<u32> {
        self.0.sugar().to_vec()
    }
    /// Flat (cell, wealth) pairs of the living agents.
    pub fn agents(&self) -> Vec<u64> {
        self.0
            .agents()
            .iter()
            .flat_map(|a| [u64::from(a.cell), a.wealth])
            .collect()
    }
}

/// The Minority Game.
#[wasm_bindgen]
pub struct MinorityGame(m::MinorityGame);
stepping!(MinorityGame);
#[wasm_bindgen]
impl MinorityGame {
    #[wasm_bindgen(constructor)]
    pub fn new(
        agents: u32,
        memory: u32,
        strategies: u32,
        seed: u64,
    ) -> Result<MinorityGame, String> {
        Ok(Self(m::MinorityGame::new(
            agents, memory, strategies, seed,
        )?))
    }
    pub fn wins(&self) -> Vec<u64> {
        self.0.wins().to_vec()
    }
}

/// Imitation with mutation in a symmetric two-strategy game.
#[wasm_bindgen]
pub struct EvolutionaryGame(m::EvolutionaryGame);
stepping!(EvolutionaryGame);
#[wasm_bindgen]
impl EvolutionaryGame {
    /// `payoffs` are the four values [a, b, c, d] of the matrix, row by row.
    #[wasm_bindgen(constructor)]
    pub fn new(
        population: u32,
        initial: u32,
        payoffs: Vec<i32>,
        mutation: f64,
        seed: u64,
    ) -> Result<EvolutionaryGame, String> {
        let payoffs = payoffs.try_into().map_err(|_| "expected four payoffs")?;
        Ok(Self(m::EvolutionaryGame::new(
            population, initial, payoffs, mutation, seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}

/// The abelian sandpile with open boundaries.
#[wasm_bindgen]
pub struct Sandpile(m::Sandpile);
stepping!(Sandpile);
#[wasm_bindgen]
impl Sandpile {
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32, seed: u64) -> Result<Sandpile, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Sandpile::new(width, height, seed)?))
    }
    pub fn from_heights(
        width: u32,
        height: u32,
        heights: Vec<u8>,
        seed: u64,
    ) -> Result<Sandpile, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Sandpile::from_heights(
            width, height, heights, seed,
        )?))
    }
    /// Drop one grain on `cell` and topple until stable.
    pub fn add_grain(&mut self, cell: u32) -> Result<(), String> {
        Ok(self.0.add_grain(cell)?)
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot()
    }
}

/// Stochastic SIR / SIRS epidemic on a periodic grid.
#[wasm_bindgen]
pub struct Epidemic(m::Epidemic);
stepping!(Epidemic);
#[wasm_bindgen]
impl Epidemic {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        initial: u32,
        infection: f64,
        recovery: f64,
        waning: f64,
        seed: u64,
    ) -> Result<Epidemic, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Epidemic::new(
            width, height, initial, infection, recovery, waning, seed,
        )?))
    }
    pub fn from_states(
        width: u32,
        height: u32,
        states: Vec<u8>,
        infection: f64,
        recovery: f64,
        waning: f64,
        seed: u64,
    ) -> Result<Epidemic, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::Epidemic::from_states(
            width, height, states, infection, recovery, waning, seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}

/// Network growth by preferential attachment.
#[wasm_bindgen]
pub struct PreferentialAttachment(m::PreferentialAttachment);
stepping!(PreferentialAttachment);
#[wasm_bindgen]
impl PreferentialAttachment {
    #[wasm_bindgen(constructor)]
    pub fn new(
        nodes: u32,
        edges_per_node: u32,
        seed: u64,
    ) -> Result<PreferentialAttachment, String> {
        crate::fits(u64::from(nodes) * u64::from(edges_per_node))?;
        Ok(Self(m::PreferentialAttachment::new(
            nodes,
            edges_per_node,
            seed,
        )?))
    }
    pub fn degrees(&self) -> Vec<u32> {
        self.0.degrees().to_vec()
    }
    /// Flat list of edge endpoints, two per edge.
    pub fn edges(&self) -> Vec<u32> {
        self.0.edges().to_vec()
    }
}

/// Axelrod's dissemination of culture.
#[wasm_bindgen]
pub struct CulturalDissemination(m::CulturalDissemination);
stepping!(CulturalDissemination);
#[wasm_bindgen]
impl CulturalDissemination {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        features: u32,
        traits: u32,
        seed: u64,
    ) -> Result<CulturalDissemination, String> {
        crate::fits(u64::from(width) * u64::from(height) * u64::from(features))?;
        Ok(Self(m::CulturalDissemination::new(
            width, height, features, traits, seed,
        )?))
    }
    pub fn from_traits(
        width: u32,
        height: u32,
        features: u32,
        values: Vec<u8>,
        seed: u64,
    ) -> Result<CulturalDissemination, String> {
        crate::fits(u64::from(width) * u64::from(height) * u64::from(features))?;
        Ok(Self(m::CulturalDissemination::from_traits(
            width, height, features, values, seed,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}

/// Bounded-confidence opinion dynamics. Opinions run from 0 to 1,000,000.
#[wasm_bindgen]
pub struct BoundedConfidence(m::BoundedConfidence);
stepping!(BoundedConfidence);
#[wasm_bindgen]
impl BoundedConfidence {
    #[wasm_bindgen(constructor)]
    pub fn new(
        agents: u32,
        threshold: u32,
        rate: u8,
        seed: u64,
    ) -> Result<BoundedConfidence, String> {
        crate::fits(agents.into())?;
        Ok(Self(m::BoundedConfidence::new(
            agents, threshold, rate, seed,
        )?))
    }
    pub fn from_opinions(
        opinions: Vec<u32>,
        threshold: u32,
        rate: u8,
        seed: u64,
    ) -> Result<BoundedConfidence, String> {
        crate::fits(opinions.len() as u64)?;
        Ok(Self(m::BoundedConfidence::from_opinions(
            opinions, threshold, rate, seed,
        )?))
    }
    pub fn opinions(&self) -> Vec<u32> {
        self.0.opinions().to_vec()
    }
}

/// Granovetter's threshold model of collective behavior.
#[wasm_bindgen]
pub struct ThresholdCascade(m::ThresholdCascade);
stepping!(ThresholdCascade);
#[wasm_bindgen]
impl ThresholdCascade {
    #[wasm_bindgen(constructor)]
    pub fn new(agents: u32, low: u32, high: u32, seed: u64) -> Result<ThresholdCascade, String> {
        crate::fits(agents.into())?;
        Ok(Self(m::ThresholdCascade::new(agents, low, high, seed)?))
    }
    pub fn from_thresholds(thresholds: Vec<u32>) -> Result<ThresholdCascade, String> {
        crate::fits(thresholds.len() as u64)?;
        Ok(Self(m::ThresholdCascade::from_thresholds(thresholds)?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot()
    }
    pub fn thresholds(&self) -> Vec<u32> {
        self.0.thresholds().to_vec()
    }
}

/// Continuous double auction with zero-intelligence traders.
#[wasm_bindgen]
pub struct DoubleAuction(m::DoubleAuction);
stepping!(DoubleAuction);
#[wasm_bindgen]
impl DoubleAuction {
    #[wasm_bindgen(constructor)]
    pub fn new(
        buyers: u32,
        sellers: u32,
        max_price: u32,
        budget: bool,
        seed: u64,
    ) -> Result<DoubleAuction, String> {
        Ok(Self(m::DoubleAuction::new(
            buyers, sellers, max_price, budget, seed,
        )?))
    }
    pub fn from_values(
        values: Vec<u32>,
        costs: Vec<u32>,
        max_price: u32,
        budget: bool,
        seed: u64,
    ) -> Result<DoubleAuction, String> {
        Ok(Self(m::DoubleAuction::from_values(
            values, costs, max_price, budget, seed,
        )?))
    }
    pub fn values(&self) -> Vec<u32> {
        self.0.values().to_vec()
    }
    pub fn costs(&self) -> Vec<u32> {
        self.0.costs().to_vec()
    }
    pub fn prices(&self) -> Vec<u32> {
        self.0.prices().to_vec()
    }
}

/// Kirman's ant model of herding.
#[wasm_bindgen]
pub struct Herding(m::Herding);
stepping!(Herding);
#[wasm_bindgen]
impl Herding {
    #[wasm_bindgen(constructor)]
    pub fn new(
        agents: u32,
        initial: u32,
        spontaneous: f64,
        imitation: f64,
        seed: u64,
    ) -> Result<Herding, String> {
        crate::fits(agents.into())?;
        Ok(Self(m::Herding::new(
            agents,
            initial,
            spontaneous,
            imitation,
            seed,
        )?))
    }
}

/// The spatial prisoner's dilemma of Nowak and May.
#[wasm_bindgen]
pub struct SpatialDilemma(m::SpatialDilemma);
stepping!(SpatialDilemma);
#[wasm_bindgen]
impl SpatialDilemma {
    #[wasm_bindgen(constructor)]
    pub fn new(
        width: u32,
        height: u32,
        cooperators: u8,
        temptation: u32,
        seed: u64,
    ) -> Result<SpatialDilemma, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::SpatialDilemma::new(
            width,
            height,
            cooperators,
            temptation,
            seed,
        )?))
    }
    pub fn from_strategies(
        width: u32,
        height: u32,
        strategies: Vec<u8>,
        temptation: u32,
    ) -> Result<SpatialDilemma, String> {
        crate::fits_grid(width, height)?;
        Ok(Self(m::SpatialDilemma::from_strategies(
            width, height, strategies, temptation,
        )?))
    }
    pub fn snapshot(&self) -> Vec<u8> {
        self.0.snapshot().to_vec()
    }
}
