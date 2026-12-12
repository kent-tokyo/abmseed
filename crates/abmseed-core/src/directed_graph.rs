use std::collections::BTreeSet;

/// A directed simple graph with stable node IDs and sorted adjacency.
#[derive(Clone, Debug, Default)]
pub struct DirectedGraph {
    outgoing: Vec<Option<BTreeSet<u32>>>,
    incoming: Vec<Option<BTreeSet<u32>>>,
    nodes: usize,
    edges: usize,
}

impl DirectedGraph {
    pub fn new() -> Self {
        Self::default()
    }
    /// Assign a new ID. Removed IDs are never reused.
    pub fn add_node(&mut self) -> Result<u32, &'static str> {
        let id = u32::try_from(self.outgoing.len()).map_err(|_| "too many nodes")?;
        self.outgoing.push(Some(BTreeSet::new()));
        self.incoming.push(Some(BTreeSet::new()));
        self.nodes += 1;
        Ok(id)
    }
    pub fn node_count(&self) -> usize {
        self.nodes
    }
    pub fn edge_count(&self) -> usize {
        self.edges
    }
    pub fn successors(&self, node: u32) -> Option<&BTreeSet<u32>> {
        self.outgoing.get(node as usize).and_then(Option::as_ref)
    }
    pub fn predecessors(&self, node: u32) -> Option<&BTreeSet<u32>> {
        self.incoming.get(node as usize).and_then(Option::as_ref)
    }
    /// Insert a directed edge, returning false if it already exists.
    pub fn add_edge(&mut self, from: u32, to: u32) -> Result<bool, &'static str> {
        self.validate(from, to)?;
        let inserted = self.outgoing[from as usize].as_mut().unwrap().insert(to);
        if inserted {
            self.incoming[to as usize].as_mut().unwrap().insert(from);
            self.edges += 1;
        }
        Ok(inserted)
    }
    /// Remove a directed edge, returning false if it was absent.
    pub fn remove_edge(&mut self, from: u32, to: u32) -> Result<bool, &'static str> {
        self.validate(from, to)?;
        let removed = self.outgoing[from as usize].as_mut().unwrap().remove(&to);
        if removed {
            self.incoming[to as usize].as_mut().unwrap().remove(&from);
            self.edges -= 1;
        }
        Ok(removed)
    }
    /// Remove a node and all incident edges without renumbering other nodes.
    pub fn remove_node(&mut self, node: u32) -> bool {
        let Some(slot) = self.outgoing.get_mut(node as usize) else {
            return false;
        };
        let Some(outgoing) = slot.take() else {
            return false;
        };
        let incoming = self.incoming[node as usize].take().unwrap();
        self.nodes -= 1;
        self.edges -= outgoing.len() + incoming.len();
        for target in outgoing {
            self.incoming[target as usize]
                .as_mut()
                .unwrap()
                .remove(&node);
        }
        for source in incoming {
            self.outgoing[source as usize]
                .as_mut()
                .unwrap()
                .remove(&node);
        }
        true
    }
    fn validate(&self, from: u32, to: u32) -> Result<(), &'static str> {
        if from == to {
            return Err("self edges are not supported");
        }
        if self.successors(from).is_none() || self.successors(to).is_none() {
            return Err("invalid node ID");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn directed_edges_and_removal_preserve_invariants() {
        let mut graph = DirectedGraph::new();
        for id in 0..4 {
            assert_eq!(graph.add_node(), Ok(id));
        }
        assert_eq!(graph.add_edge(2, 1), Ok(true));
        assert_eq!(graph.add_edge(0, 1), Ok(true));
        assert_eq!(graph.add_edge(1, 0), Ok(true));
        assert_eq!(graph.add_edge(0, 1), Ok(false));
        assert_eq!(
            graph
                .predecessors(1)
                .unwrap()
                .iter()
                .copied()
                .collect::<Vec<_>>(),
            [0, 2]
        );
        assert_eq!(
            graph
                .successors(1)
                .unwrap()
                .iter()
                .copied()
                .collect::<Vec<_>>(),
            [0]
        );
        assert!(graph.remove_node(1));
        assert!(!graph.remove_node(1));
        assert_eq!((graph.node_count(), graph.edge_count()), (3, 0));
        assert!(graph.successors(0).unwrap().is_empty());
        assert!(graph.successors(2).unwrap().is_empty());
        assert!(graph.predecessors(0).unwrap().is_empty());
        assert_eq!(graph.add_node(), Ok(4));
        assert!(graph.add_edge(1, 4).is_err());
        assert!(graph.add_edge(0, 0).is_err());
    }
    #[test]
    fn edge_deletion_is_idempotent_and_directional() {
        let mut graph = DirectedGraph::new();
        graph.add_node().unwrap();
        graph.add_node().unwrap();
        graph.add_edge(0, 1).unwrap();
        graph.add_edge(1, 0).unwrap();
        assert_eq!(graph.remove_edge(0, 1), Ok(true));
        assert_eq!(graph.remove_edge(0, 1), Ok(false));
        assert_eq!(graph.edge_count(), 1);
        assert!(graph.successors(1).unwrap().contains(&0));
        assert!(graph.predecessors(1).unwrap().is_empty());
    }
}
