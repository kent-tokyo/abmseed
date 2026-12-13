use super::{m, value};
use pyo3::{exceptions::PyValueError, prelude::*};

/// Rectangular grid with periodic eight-neighbor boundaries.
#[pyclass(module = "abmseed")]
pub(super) struct PeriodicGrid(m::Grid);
#[pymethods]
impl PeriodicGrid {
    #[new]
    fn new(width: u32, height: u32) -> PyResult<Self> {
        Ok(Self(value(m::Grid::new(width, height))?))
    }
    #[getter]
    fn area(&self) -> u32 {
        self.0.area()
    }
    fn index(&self, x: u32, y: u32) -> Option<u32> {
        self.0.index(x, y)
    }
    fn coordinates(&self, cell: u32) -> Option<(u32, u32)> {
        self.0.coordinates(cell)
    }
    fn neighbors(&self, cell: u32) -> Option<Vec<u32>> {
        self.0.neighbors(cell).map(Vec::from)
    }
}

/// An undirected graph with stable node IDs and sorted neighbors.
#[pyclass(module = "abmseed")]
pub(super) struct Graph(m::Graph);

#[pymethods]
impl Graph {
    #[new]
    fn new() -> Self {
        Self(m::Graph::new())
    }
    fn add_node(&mut self) -> PyResult<u32> {
        value(self.0.add_node())
    }
    /// Remove a node and all its incident edges without reusing its ID.
    fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Return a shortest path, None if disconnected, or an error for an invalid ID.
    fn shortest_path(&self, start: u32, end: u32) -> PyResult<Option<Vec<u32>>> {
        value(self.0.shortest_path(start, end))
    }
    /// Return connected components in ascending node-ID order.
    fn connected_components(&self) -> Vec<Vec<u32>> {
        self.0.connected_components()
    }
    fn add_edge(&mut self, a: u32, b: u32) -> PyResult<bool> {
        value(self.0.add_edge(a, b))
    }
    fn remove_edge(&mut self, a: u32, b: u32) -> PyResult<bool> {
        value(self.0.remove_edge(a, b))
    }
    fn neighbors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .neighbors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    #[getter]
    fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[getter]
    fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

/// Directed graph with stable node IDs and ordered adjacency.
#[pyclass(module = "abmseed")]
pub(super) struct DirectedGraph(m::DirectedGraph);
#[pymethods]
impl DirectedGraph {
    #[new]
    fn new() -> Self {
        Self(m::DirectedGraph::new())
    }
    fn add_node(&mut self) -> PyResult<u32> {
        value(self.0.add_node())
    }
    fn remove_node(&mut self, node: u32) -> bool {
        self.0.remove_node(node)
    }
    /// Follow outgoing edges to a shortest path, or None if disconnected.
    fn shortest_path(&self, start: u32, end: u32) -> PyResult<Option<Vec<u32>>> {
        value(self.0.shortest_path(start, end))
    }
    /// Return components after ignoring edge direction.
    fn weakly_connected_components(&self) -> Vec<Vec<u32>> {
        self.0.weakly_connected_components()
    }
    fn add_edge(&mut self, from: u32, to: u32) -> PyResult<bool> {
        value(self.0.add_edge(from, to))
    }
    fn remove_edge(&mut self, from: u32, to: u32) -> PyResult<bool> {
        value(self.0.remove_edge(from, to))
    }
    fn successors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .successors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    fn predecessors(&self, node: u32) -> PyResult<Vec<u32>> {
        self.0
            .predecessors(node)
            .map(|nodes| nodes.iter().copied().collect())
            .ok_or_else(|| PyValueError::new_err("invalid node ID"))
    }
    #[getter]
    fn node_count(&self) -> usize {
        self.0.node_count()
    }
    #[getter]
    fn edge_count(&self) -> usize {
        self.0.edge_count()
    }
}

/// Rectangular continuous space with periodic boundaries.
#[pyclass(module = "abmseed")]
pub(super) struct PeriodicSpace2D(m::PeriodicSpace2D);

#[pymethods]
impl PeriodicSpace2D {
    #[new]
    fn new(width: f64, height: f64) -> PyResult<Self> {
        Ok(Self(value(m::PeriodicSpace2D::new(width, height))?))
    }
    fn wrap(&self, point: [f64; 2]) -> PyResult<(f64, f64)> {
        let [x, y] = value(self.0.wrap(point))?;
        Ok((x, y))
    }
    fn distance(&self, a: [f64; 2], b: [f64; 2]) -> PyResult<f64> {
        value(self.0.distance(a, b))
    }
    fn within_radius(
        &self,
        center: [f64; 2],
        points: Vec<[f64; 2]>,
        radius: f64,
    ) -> PyResult<Vec<usize>> {
        value(self.0.within_radius(center, &points, radius))
    }
}
