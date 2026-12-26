//! Models with exact or well-known analytical results.
use super::{decoded, m, value};
use m::Model;
use pyo3::prelude::*;

/// One `#[pymethods]` block per class: shared stepping methods plus `$extra`.
macro_rules! stepping {
    ($name:ident { $($extra:tt)* }) => {
        #[pymethods]
        impl $name {
            $($extra)*
            fn step<'py>(&mut self, py: Python<'py>, steps: u32) -> PyResult<Bound<'py, PyAny>> {
                crate::step(py, &mut self.0, steps)
            }
            /// Return statistics after each completed step.
            fn step_series<'py>(
                &mut self,
                py: Python<'py>,
                steps: u32,
            ) -> PyResult<Bound<'py, PyAny>> {
                crate::step_series(py, &mut self.0, steps)
            }
            fn observe<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
                decoded(py, m::json(&self.0.observe()))
            }
        }
    };
}

/// Independent simple symmetric random walks on Z^d starting at the origin.
#[pyclass(module = "abmseed")]
pub(super) struct RandomWalk(m::RandomWalk);
stepping!(RandomWalk {
#[new]
fn new(walkers: u32, dimensions: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::RandomWalk::new(walkers, dimensions, seed))?))
}
/// Coordinates of every walker, `dimensions` values per walker.
fn positions(&self) -> Vec<i64> {
    self.0.positions().to_vec()
}});

/// Synchronous voter model on a periodic grid.
#[pyclass(module = "abmseed")]
pub(super) struct Voter(m::Voter);
stepping!(Voter {
#[new]
fn new(width: u32, height: u32, density: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Voter::new(width, height, density, seed))?))
}
#[staticmethod]
fn from_opinions(width: u32, height: u32, opinions: Vec<u8>, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Voter::from_opinions(
        width, height, opinions, seed,
    ))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// Two-dimensional Ising model with checkerboard heat-bath sweeps.
#[pyclass(module = "abmseed")]
pub(super) struct Ising(m::Ising);
stepping!(Ising {
#[new]
fn new(width: u32, height: u32, temperature: f64, field: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Ising::new(
        width,
        height,
        temperature,
        field,
        seed,
    ))?))
}
#[staticmethod]
fn from_spins(
    width: u32,
    height: u32,
    spins: Vec<i8>,
    temperature: f64,
    field: f64,
    seed: u64,
) -> PyResult<Self> {
    Ok(Self(value(m::Ising::from_spins(
        width,
        height,
        spins,
        temperature,
        field,
        seed,
    ))?))
}
fn snapshot(&self) -> Vec<i8> {
    self.0.snapshot().to_vec()
}});

/// Site percolation opened one site at a time in a seeded random order.
#[pyclass(module = "abmseed")]
pub(super) struct Percolation(m::Percolation);
stepping!(Percolation {
#[new]
fn new(width: u32, height: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Percolation::new(width, height, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot()
}
/// Smallest cell index in each site's cluster, or None for closed sites.
fn labels(&self) -> Vec<Option<u32>> {
    self.0.labels()
}});

/// Langton's ant on a periodic grid. Ants are (x, y, heading) tuples.
#[pyclass(module = "abmseed")]
pub(super) struct LangtonsAnt(m::LangtonsAnt);
stepping!(LangtonsAnt {
#[new]
#[pyo3(signature = (width, height, rule="RL", ants=None))]
fn new(width: u32, height: u32, rule: &str, ants: Option<Vec<(u32, u32, u8)>>) -> PyResult<Self> {
    let model = match ants {
        None => m::LangtonsAnt::new(width, height, rule),
        Some(ants) => m::LangtonsAnt::with_ants(
            width,
            height,
            rule,
            ants.into_iter()
                .map(|(x, y, heading)| m::Ant { x, y, heading })
                .collect(),
        ),
    };
    Ok(Self(value(model)?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}
/// Current (x, y, heading) of every ant in ID order.
fn ants(&self) -> Vec<(u32, u32, u8)> {
    self.0.ants().iter().map(|a| (a.x, a.y, a.heading)).collect()
}});

fn boundary(name: &str) -> PyResult<m::BoundaryCondition> {
    value(m::BoundaryCondition::from_name(name))
}

/// Two-state cellular automaton with a rule such as "B3/S23".
#[pyclass(module = "abmseed")]
pub(super) struct CellularAutomaton(m::CellularAutomaton);
stepping!(CellularAutomaton {
#[new]
#[pyo3(signature = (width, height, cells, rule="B3/S23", boundary="periodic"))]
fn new(width: u32, height: u32, cells: Vec<u8>, rule: &str, boundary: &str) -> PyResult<Self> {
    let boundary = self::boundary(boundary)?;
    Ok(Self(value(m::CellularAutomaton::new(width, height, rule, cells, boundary))?))
}
#[staticmethod]
#[pyo3(signature = (width, height, density, seed, rule="B3/S23", boundary="periodic"))]
fn random(width: u32, height: u32, density: u8, seed: u64, rule: &str, boundary: &str) -> PyResult<Self> {
    let boundary = self::boundary(boundary)?;
    Ok(Self(value(m::CellularAutomaton::random(width, height, rule, density, boundary, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// Langton's ant on the unbounded plane.
#[pyclass(module = "abmseed")]
pub(super) struct UnboundedAnt(m::UnboundedAnt);
stepping!(UnboundedAnt {
#[new]
#[pyo3(signature = (rule="RL", ants=None))]
fn new(rule: &str, ants: Option<Vec<(i64, i64, u8)>>) -> PyResult<Self> {
    let ants = ants.unwrap_or_else(|| vec![(0, 0, 0)]);
    Ok(Self(value(m::UnboundedAnt::new(rule, &ants))?))
}
/// Colored cells as (x, y, color) in (x, y) order.
fn cells(&self) -> Vec<(i64, i64, u8)> {
    self.0.cells().iter().collect()
}
fn ants(&self) -> Vec<(i64, i64, u8)> {
    self.0.ants()
}});

/// Nagel-Schreckenberg traffic on a ring road.
#[pyclass(module = "abmseed")]
pub(super) struct Traffic(m::Traffic);
stepping!(Traffic {
#[new]
fn new(length: u32, cars: u32, max_speed: u32, slowdown: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Traffic::new(length, cars, max_speed, slowdown, seed))?))
}
fn positions(&self) -> Vec<u32> {
    self.0.positions().to_vec()
}
fn speeds(&self) -> Vec<u32> {
    self.0.speeds().to_vec()
}});

/// Ants carrying food to a nest along pheromone trails.
#[pyclass(module = "abmseed")]
pub(super) struct AntForaging(m::AntForaging);
stepping!(AntForaging {
#[new]
fn new(width: u32, height: u32, ants: u32, evaporation: f64, diffusion: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::AntForaging::new(width, height, ants, evaporation, diffusion, seed))?))
}
fn food(&self) -> Vec<u32> {
    self.0.food().to_vec()
}
fn pheromone(&self) -> Vec<f64> {
    self.0.pheromone().to_vec()
}
/// (x, y, carrying) of every ant in ID order.
fn ants(&self) -> Vec<(u32, u32, bool)> {
    self.0.ants().iter().map(|a| (a.x, a.y, a.carrying)).collect()
}});

/// Sugarscape with a wealth tax and redistribution.
#[pyclass(module = "abmseed")]
pub(super) struct Sugarscape(m::Sugarscape);
stepping!(Sugarscape {
#[new]
fn new(width: u32, height: u32, agents: u32, tax: u8, redistribution: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Sugarscape::new(width, height, agents, tax, redistribution, seed))?))
}
fn sugar(&self) -> Vec<u32> {
    self.0.sugar().to_vec()
}
/// (cell, wealth) of every living agent.
fn agents(&self) -> Vec<(u32, u64)> {
    self.0.agents().iter().map(|a| (a.cell, a.wealth)).collect()
}});

/// The Minority Game.
#[pyclass(module = "abmseed")]
pub(super) struct MinorityGame(m::MinorityGame);
stepping!(MinorityGame {
#[new]
fn new(agents: u32, memory: u32, strategies: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::MinorityGame::new(agents, memory, strategies, seed))?))
}
fn wins(&self) -> Vec<u64> {
    self.0.wins().to_vec()
}});

/// Imitation with mutation in a symmetric two-strategy game.
#[pyclass(module = "abmseed")]
pub(super) struct EvolutionaryGame(m::EvolutionaryGame);
stepping!(EvolutionaryGame {
#[new]
fn new(population: u32, initial: u32, payoffs: [i32; 4], mutation: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::EvolutionaryGame::new(population, initial, payoffs, mutation, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// The abelian sandpile with open boundaries.
#[pyclass(module = "abmseed")]
pub(super) struct Sandpile(m::Sandpile);
stepping!(Sandpile {
#[new]
fn new(width: u32, height: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Sandpile::new(width, height, seed))?))
}
#[staticmethod]
fn from_heights(width: u32, height: u32, heights: Vec<u8>, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Sandpile::from_heights(width, height, heights, seed))?))
}
/// Drop one grain on `cell` and topple until stable.
fn add_grain(&mut self, cell: u32) -> PyResult<()> {
    value(self.0.add_grain(cell))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot()
}});

/// Stochastic SIR / SIRS epidemic on a periodic grid.
#[pyclass(module = "abmseed")]
pub(super) struct Epidemic(m::Epidemic);
stepping!(Epidemic {
#[new]
fn new(width: u32, height: u32, initial: u32, infection: f64, recovery: f64, waning: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Epidemic::new(width, height, initial, infection, recovery, waning, seed))?))
}
#[staticmethod]
fn from_states(width: u32, height: u32, states: Vec<u8>, infection: f64, recovery: f64, waning: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Epidemic::from_states(width, height, states, infection, recovery, waning, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// Network growth by preferential attachment.
#[pyclass(module = "abmseed")]
pub(super) struct PreferentialAttachment(m::PreferentialAttachment);
stepping!(PreferentialAttachment {
#[new]
fn new(nodes: u32, edges_per_node: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::PreferentialAttachment::new(nodes, edges_per_node, seed))?))
}
fn degrees(&self) -> Vec<u32> {
    self.0.degrees().to_vec()
}
/// (node, node) of every edge in the order added.
fn edges(&self) -> Vec<(u32, u32)> {
    self.0.edges().as_chunks::<2>().0.iter().map(|&[a, b]| (a, b)).collect()
}});

/// Axelrod's dissemination of culture.
#[pyclass(module = "abmseed")]
pub(super) struct CulturalDissemination(m::CulturalDissemination);
stepping!(CulturalDissemination {
#[new]
fn new(width: u32, height: u32, features: u32, traits: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::CulturalDissemination::new(width, height, features, traits, seed))?))
}
#[staticmethod]
fn from_traits(width: u32, height: u32, features: u32, values: Vec<u8>, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::CulturalDissemination::from_traits(width, height, features, values, seed))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

/// Bounded-confidence opinion dynamics. Opinions run from 0 to 1,000,000.
#[pyclass(module = "abmseed")]
pub(super) struct BoundedConfidence(m::BoundedConfidence);
stepping!(BoundedConfidence {
#[new]
fn new(agents: u32, threshold: u32, rate: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::BoundedConfidence::new(agents, threshold, rate, seed))?))
}
#[staticmethod]
fn from_opinions(opinions: Vec<u32>, threshold: u32, rate: u8, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::BoundedConfidence::from_opinions(opinions, threshold, rate, seed))?))
}
fn opinions(&self) -> Vec<u32> {
    self.0.opinions().to_vec()
}});

/// Granovetter's threshold model of collective behavior.
#[pyclass(module = "abmseed")]
pub(super) struct ThresholdCascade(m::ThresholdCascade);
stepping!(ThresholdCascade {
#[new]
fn new(agents: u32, low: u32, high: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::ThresholdCascade::new(agents, low, high, seed))?))
}
#[staticmethod]
fn from_thresholds(thresholds: Vec<u32>) -> PyResult<Self> {
    Ok(Self(value(m::ThresholdCascade::from_thresholds(thresholds))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot()
}
fn thresholds(&self) -> Vec<u32> {
    self.0.thresholds().to_vec()
}});

/// Continuous double auction with zero-intelligence traders.
#[pyclass(module = "abmseed")]
pub(super) struct DoubleAuction(m::DoubleAuction);
stepping!(DoubleAuction {
#[new]
fn new(buyers: u32, sellers: u32, max_price: u32, budget: bool, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::DoubleAuction::new(buyers, sellers, max_price, budget, seed))?))
}
#[staticmethod]
fn from_values(values: Vec<u32>, costs: Vec<u32>, max_price: u32, budget: bool, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::DoubleAuction::from_values(values, costs, max_price, budget, seed))?))
}
fn values(&self) -> Vec<u32> {
    self.0.values().to_vec()
}
fn costs(&self) -> Vec<u32> {
    self.0.costs().to_vec()
}
fn prices(&self) -> Vec<u32> {
    self.0.prices().to_vec()
}});

/// Kirman's ant model of herding.
#[pyclass(module = "abmseed")]
pub(super) struct Herding(m::Herding);
stepping!(Herding {
#[new]
fn new(agents: u32, initial: u32, spontaneous: f64, imitation: f64, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::Herding::new(agents, initial, spontaneous, imitation, seed))?))
}});

/// The spatial prisoner's dilemma of Nowak and May.
#[pyclass(module = "abmseed")]
pub(super) struct SpatialDilemma(m::SpatialDilemma);
stepping!(SpatialDilemma {
#[new]
fn new(width: u32, height: u32, cooperators: u8, temptation: u32, seed: u64) -> PyResult<Self> {
    Ok(Self(value(m::SpatialDilemma::new(width, height, cooperators, temptation, seed))?))
}
#[staticmethod]
fn from_strategies(width: u32, height: u32, strategies: Vec<u8>, temptation: u32) -> PyResult<Self> {
    Ok(Self(value(m::SpatialDilemma::from_strategies(width, height, strategies, temptation))?))
}
fn snapshot(&self) -> Vec<u8> {
    self.0.snapshot().to_vec()
}});

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<RandomWalk>()?;
    module.add_class::<Voter>()?;
    module.add_class::<Ising>()?;
    module.add_class::<Percolation>()?;
    module.add_class::<LangtonsAnt>()?;
    module.add_class::<CellularAutomaton>()?;
    module.add_class::<UnboundedAnt>()?;
    module.add_class::<Traffic>()?;
    module.add_class::<AntForaging>()?;
    module.add_class::<Sugarscape>()?;
    module.add_class::<MinorityGame>()?;
    module.add_class::<EvolutionaryGame>()?;
    module.add_class::<Sandpile>()?;
    module.add_class::<Epidemic>()?;
    module.add_class::<PreferentialAttachment>()?;
    module.add_class::<CulturalDissemination>()?;
    module.add_class::<BoundedConfidence>()?;
    module.add_class::<ThresholdCascade>()?;
    module.add_class::<DoubleAuction>()?;
    module.add_class::<Herding>()?;
    module.add_class::<SpatialDilemma>()?;
    Ok(())
}
