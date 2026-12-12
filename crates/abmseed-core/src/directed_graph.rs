use std::collections::{BTreeSet, VecDeque};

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

    /// Find a shortest directed path with ties resolved by ascending neighbor ID.
    /// Return `Ok(None)` when no path exists, and an error for invalid IDs.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, &'static str> {
        if self.successors(start).is_none() || self.successors(end).is_none() {
            return Err("invalid node ID");
        }
        let mut previous = vec![None; self.outgoing.len()];
        previous[start as usize] = Some(start);
        let mut queue = VecDeque::from([start]);
        while let Some(node) = queue.pop_front() {
            if node == end {
                let mut path = vec![end];
                let mut current = end;
                while current != start {
                    current = previous[current as usize].unwrap();
                    path.push(current);
                }
                path.reverse();
                return Ok(Some(path));
            }
            for &neighbor in self.successors(node).unwrap() {
                if previous[neighbor as usize].is_none() {
                    previous[neighbor as usize] = Some(node);
                    queue.push_back(neighbor);
                }
            }
        }
        Ok(None)
    }

    /// Components after ignoring edge direction, sorted by node ID.
    /// Isolates appear as singletons and removed nodes are omitted.
    pub fn weakly_connected_components(&self) -> Vec<Vec<u32>> {
        let mut seen = vec![false; self.outgoing.len()];
        let mut components = Vec::new();
        for (index, neighbors) in self.outgoing.iter().enumerate() {
            if neighbors.is_none() || seen[index] {
                continue;
            }
            seen[index] = true;
            let mut queue = VecDeque::from([index as u32]);
            let mut component = Vec::new();
            while let Some(node) = queue.pop_front() {
                component.push(node);
                for &neighbor in self
                    .successors(node)
                    .unwrap()
                    .iter()
                    .chain(self.predecessors(node).unwrap())
                {
                    if !seen[neighbor as usize] {
                        seen[neighbor as usize] = true;
                        queue.push_back(neighbor);
                    }
                }
            }
            component.sort_unstable();
            components.push(component);
        }
        components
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
    #[test]
    fn shortest_path_follows_edge_direction_and_survives_removal() {
        let mut graph = DirectedGraph::new();
        for _ in 0..5 {
            graph.add_node().unwrap();
        }
        for (a, b) in [(0, 2), (2, 3), (0, 1), (1, 3)] {
            graph.add_edge(a, b).unwrap();
        }
        assert_eq!(graph.shortest_path(0, 3), Ok(Some(vec![0, 1, 3])));
        assert_eq!(graph.shortest_path(3, 0), Ok(None));
        assert_eq!(graph.shortest_path(0, 0), Ok(Some(vec![0])));
        graph.remove_node(1);
        assert_eq!(graph.shortest_path(0, 3), Ok(Some(vec![0, 2, 3])));
        assert!(graph.shortest_path(0, 1).is_err());
        assert_eq!(graph.shortest_path(0, 4), Ok(None));
    }
    #[test]
    fn weak_components_include_isolates_and_ignore_edge_direction() {
        let mut graph = DirectedGraph::new();
        assert!(graph.weakly_connected_components().is_empty());
        for _ in 0..7 {
            graph.add_node().unwrap();
        }
        for (a, b) in [(3, 0), (3, 2), (2, 0), (6, 4)] {
            graph.add_edge(a, b).unwrap();
        }
        graph.remove_node(1);
        assert_eq!(
            graph.weakly_connected_components(),
            [vec![0, 2, 3], vec![4, 6], vec![5]]
        );
        graph.remove_node(3);
        assert_eq!(
            graph.weakly_connected_components(),
            [vec![0, 2], vec![4, 6], vec![5]]
        );
    }
}
