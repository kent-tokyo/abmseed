use abmseed_models as m;
use wasm_bindgen::prelude::*;

/// Rectangular grid with periodic eight-neighbor boundaries.
#[wasm_bindgen]
pub struct PeriodicGrid(m::Grid);
#[wasm_bindgen]
impl PeriodicGrid {
    #[wasm_bindgen(constructor)]
    pub fn new(width: u32, height: u32) -> Result<PeriodicGrid, String> {
        Ok(Self(m::Grid::new(width, height)?))
    }
    #[wasm_bindgen(getter)]
    pub fn area(&self) -> u32 {
        self.0.area()
    }
    pub fn index(&self, x: u32, y: u32) -> Option<u32> {
        self.0.index(x, y)
    }
    pub fn coordinates(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.coordinates(cell).map(|(x, y)| vec![x, y])
    }
    pub fn neighbors(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.neighbors(cell).map(Vec::from)
    }
}

/// An undirected graph with stable node IDs and sorted neighbors.
#[wasm_bindgen]
pub struct Graph(m::Graph);

#[wasm_bindgen]
impl Graph {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::Graph::new())
    }
    pub fn add_node(&mut self) -> Result<u32, String> {
        Ok(self.0.add_node()?)
    }
    /// Remove a node and its edges, preserving remaining IDs.
    pub fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Return a shortest path or undefined for disconnected nodes.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, String> {
        Ok(self.0.shortest_path(start, end)?)
    }
    /// JSON array of components, ordered by ascending node IDs.
    pub fn connected_components(&self) -> String {
        m::json(&self.0.connected_components())
    }
    pub fn add_edge(&mut self, a: u32, b: u32) -> Result<bool, String> {
        Ok(self.0.add_edge(a, b)?)
    }
    pub fn remove_edge(&mut self, a: u32, b: u32) -> Result<bool, String> {
        Ok(self.0.remove_edge(a, b)?)
    }
    pub fn neighbors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .neighbors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    #[wasm_bindgen(getter)]
    pub fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[wasm_bindgen(getter)]
    pub fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

impl Default for Graph {
    fn default() -> Self {
        Self::new()
    }
}

/// Directed graph with stable node IDs and ordered adjacency.
#[wasm_bindgen]
pub struct DirectedGraph(m::DirectedGraph);
#[wasm_bindgen]
impl DirectedGraph {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::DirectedGraph::new())
    }
    pub fn add_node(&mut self) -> Result<u32, String> {
        Ok(self.0.add_node()?)
    }
    pub fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Follow outgoing edges to a shortest path, or undefined if disconnected.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, String> {
        Ok(self.0.shortest_path(start, end)?)
    }
    /// JSON array of components after ignoring edge direction.
    pub fn weakly_connected_components(&self) -> String {
        m::json(&self.0.weakly_connected_components())
    }
    pub fn add_edge(&mut self, from: u32, to: u32) -> Result<bool, String> {
        Ok(self.0.add_edge(from, to)?)
    }
    pub fn remove_edge(&mut self, from: u32, to: u32) -> Result<bool, String> {
        Ok(self.0.remove_edge(from, to)?)
    }
    pub fn successors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .successors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    pub fn predecessors(&self, node: u32) -> Result<Vec<u32>, String> {
        Ok(self
            .0
            .predecessors(node)
            .ok_or("invalid node ID")?
            .iter()
            .copied()
            .collect())
    }
    #[wasm_bindgen(getter)]
    pub fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[wasm_bindgen(getter)]
    pub fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}
impl Default for DirectedGraph {
    fn default() -> Self {
        Self::new()
    }
}

/// Rectangular continuous space with periodic boundaries.
#[wasm_bindgen]
pub struct PeriodicSpace2D(m::PeriodicSpace2D);

#[wasm_bindgen]
impl PeriodicSpace2D {
    #[wasm_bindgen(constructor)]
    pub fn new(width: f64, height: f64) -> Result<Self, String> {
        Ok(Self(m::PeriodicSpace2D::new(width, height)?))
    }
    pub fn wrap(&self, x: f64, y: f64) -> Result<Vec<f64>, String> {
        Ok(self.0.wrap([x, y])?.to_vec())
    }
    pub fn distance(&self, ax: f64, ay: f64, bx: f64, by: f64) -> Result<f64, String> {
        Ok(self.0.distance([ax, ay], [bx, by])?)
    }
    /// Points are an interleaved Float64Array of x and y coordinates.
    pub fn within_radius(
        &self,
        x: f64,
        y: f64,
        points: Vec<f64>,
        radius: f64,
    ) -> Result<Vec<u32>, String> {
        let (pairs, remainder) = points.as_chunks::<2>();
        if !remainder.is_empty() {
            return Err("points require x,y pairs".into());
        }
        Ok(self
            .0
            .within_radius([x, y], pairs, radius)?
            .into_iter()
            .map(|index| index as u32)
            .collect())
    }
}
