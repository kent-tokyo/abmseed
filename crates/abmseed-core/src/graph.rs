use std::collections::BTreeSet;

/// An undirected simple graph with stable, consecutively assigned node IDs.
/// Neighbor iteration follows ascending node ID, independent of insertion order.
#[derive(Clone, Debug, Default)]
pub struct Graph {
    neighbors: Vec<BTreeSet<u32>>,
    edges: usize,
}

impl Graph {
    pub fn new() -> Self {
        Self::default()
    }

    /// Add a node and return its ID. Existing IDs remain valid.
    pub fn add_node(&mut self) -> Result<u32, &'static str> {
        let id = u32::try_from(self.neighbors.len()).map_err(|_| "too many nodes")?;
        self.neighbors.push(BTreeSet::new());
        Ok(id)
    }

    pub fn node_count(&self) -> usize {
        self.neighbors.len()
    }

    pub fn edge_count(&self) -> usize {
        self.edges
    }

    pub fn neighbors(&self, node: u32) -> Option<&BTreeSet<u32>> {
        self.neighbors.get(node as usize)
    }

    /// Add an edge, returning whether it was newly inserted.
    pub fn add_edge(&mut self, a: u32, b: u32) -> Result<bool, &'static str> {
        self.validate_edge(a, b)?;
        let inserted = self.neighbors[a as usize].insert(b);
        if inserted {
            self.neighbors[b as usize].insert(a);
            self.edges += 1;
        }
        Ok(inserted)
    }

    /// Remove an edge, returning whether it was present.
    pub fn remove_edge(&mut self, a: u32, b: u32) -> Result<bool, &'static str> {
        self.validate_edge(a, b)?;
        let removed = self.neighbors[a as usize].remove(&b);
        if removed {
            self.neighbors[b as usize].remove(&a);
            self.edges -= 1;
        }
        Ok(removed)
    }

    fn validate_edge(&self, a: u32, b: u32) -> Result<(), &'static str> {
        if a == b {
            return Err("self edges are not supported");
        }
        if a as usize >= self.neighbors.len() || b as usize >= self.neighbors.len() {
            return Err("invalid node ID");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn edges_are_symmetric_ordered_and_idempotent() {
        let mut graph = Graph::new();
        for expected in 0..4 {
            assert_eq!(graph.add_node(), Ok(expected));
        }
        assert_eq!(graph.add_edge(0, 3), Ok(true));
        assert_eq!(graph.add_edge(0, 1), Ok(true));
        assert_eq!(graph.add_edge(1, 0), Ok(false));
        assert_eq!(
            graph
                .neighbors(0)
                .unwrap()
                .iter()
                .copied()
                .collect::<Vec<_>>(),
            [1, 3]
        );
        assert!(graph.neighbors(3).unwrap().contains(&0));
        assert_eq!(graph.edge_count(), 2);
        assert_eq!(graph.remove_edge(3, 0), Ok(true));
        assert_eq!(graph.remove_edge(0, 3), Ok(false));
        assert!(!graph.neighbors(3).unwrap().contains(&0));
        assert_eq!(graph.edge_count(), 1);
    }

    #[test]
    fn invalid_edges_do_not_change_the_graph() {
        let mut graph = Graph::new();
        graph.add_node().unwrap();
        assert!(graph.add_edge(0, 0).is_err());
        assert!(graph.add_edge(0, 1).is_err());
        assert!(graph.remove_edge(1, 0).is_err());
        assert!(graph.neighbors(1).is_none());
        assert!(graph.neighbors(0).unwrap().is_empty());
        assert_eq!(graph.edge_count(), 0);
    }
}
