use std::collections::{BTreeSet, VecDeque};

/// An undirected simple graph with stable, consecutively assigned node IDs.
/// Neighbor iteration follows ascending node ID, independent of insertion order.
#[derive(Clone, Debug, Default)]
pub struct Graph {
    neighbors: Vec<Option<BTreeSet<u32>>>,
    nodes: usize,
    edges: usize,
}

impl Graph {
    pub fn new() -> Self {
        Self::default()
    }

    /// Add a node and return its ID. Existing IDs remain valid.
    pub fn add_node(&mut self) -> Result<u32, &'static str> {
        let id = u32::try_from(self.neighbors.len()).map_err(|_| "too many nodes")?;
        self.neighbors.push(Some(BTreeSet::new()));
        self.nodes += 1;
        Ok(id)
    }

    pub fn node_count(&self) -> usize {
        self.nodes
    }

    pub fn edge_count(&self) -> usize {
        self.edges
    }

    pub fn neighbors(&self, node: u32) -> Option<&BTreeSet<u32>> {
        self.neighbors.get(node as usize).and_then(Option::as_ref)
    }

    /// Return connected components, with nodes and components in ascending ID order.
    /// Isolated nodes appear as singleton components; removed nodes are omitted.
    pub fn connected_components(&self) -> Vec<Vec<u32>> {
        let mut seen = vec![false; self.neighbors.len()];
        let mut components = Vec::new();
        for (index, neighbors) in self.neighbors.iter().enumerate() {
            if neighbors.is_none() || seen[index] {
                continue;
            }
            seen[index] = true;
            let mut queue = VecDeque::from([index as u32]);
            let mut component = Vec::new();
            while let Some(node) = queue.pop_front() {
                component.push(node);
                for &neighbor in self.neighbors(node).unwrap() {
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

    /// Find a shortest unweighted path, breaking ties by ascending neighbor ID.
    /// Returns `Ok(None)` for disconnected nodes and an error for invalid IDs.
    pub fn shortest_path(&self, start: u32, end: u32) -> Result<Option<Vec<u32>>, &'static str> {
        if self.neighbors(start).is_none() || self.neighbors(end).is_none() {
            return Err("invalid node ID");
        }
        let mut previous = vec![None; self.neighbors.len()];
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
            for &neighbor in self.neighbors(node).unwrap() {
                if previous[neighbor as usize].is_none() {
                    previous[neighbor as usize] = Some(node);
                    queue.push_back(neighbor);
                }
            }
        }
        Ok(None)
    }

    /// Remove a node and all incident edges. IDs are never reused.
    /// Returns false for an absent or already removed node.
    pub fn remove_node(&mut self, node: u32) -> bool {
        let Some(slot) = self.neighbors.get_mut(node as usize) else {
            return false;
        };
        let Some(neighbors) = slot.take() else {
            return false;
        };
        self.nodes -= 1;
        self.edges -= neighbors.len();
        for neighbor in neighbors {
            self.neighbors[neighbor as usize]
                .as_mut()
                .unwrap()
                .remove(&node);
        }
        true
    }

    /// Add an edge, returning whether it was newly inserted.
    pub fn add_edge(&mut self, a: u32, b: u32) -> Result<bool, &'static str> {
        self.validate_edge(a, b)?;
        let inserted = self.neighbors[a as usize].as_mut().unwrap().insert(b);
        if inserted {
            self.neighbors[b as usize].as_mut().unwrap().insert(a);
            self.edges += 1;
        }
        Ok(inserted)
    }

    /// Remove an edge, returning whether it was present.
    pub fn remove_edge(&mut self, a: u32, b: u32) -> Result<bool, &'static str> {
        self.validate_edge(a, b)?;
        let removed = self.neighbors[a as usize].as_mut().unwrap().remove(&b);
        if removed {
            self.neighbors[b as usize].as_mut().unwrap().remove(&a);
            self.edges -= 1;
        }
        Ok(removed)
    }

    fn validate_edge(&self, a: u32, b: u32) -> Result<(), &'static str> {
        if a == b {
            return Err("self edges are not supported");
        }
        if self.neighbors(a).is_none() || self.neighbors(b).is_none() {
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

    #[test]
    fn removing_nodes_removes_edges_without_reusing_ids() {
        let mut graph = Graph::new();
        for _ in 0..4 {
            graph.add_node().unwrap();
        }
        graph.add_edge(0, 1).unwrap();
        graph.add_edge(1, 2).unwrap();
        graph.add_edge(2, 3).unwrap();
        assert!(graph.remove_node(1));
        assert!(!graph.remove_node(1));
        assert!(!graph.remove_node(100));
        assert_eq!(graph.node_count(), 3);
        assert_eq!(graph.edge_count(), 1);
        assert!(graph.neighbors(1).is_none());
        assert!(graph.neighbors(0).unwrap().is_empty());
        assert_eq!(
            graph
                .neighbors(2)
                .unwrap()
                .iter()
                .copied()
                .collect::<Vec<_>>(),
            [3]
        );
        assert!(graph.add_edge(1, 3).is_err());
        assert_eq!(graph.add_node(), Ok(4));
        assert_eq!(graph.node_count(), 4);
    }

    #[test]
    fn components_include_isolates_and_omit_removed_nodes() {
        let mut graph = Graph::new();
        assert!(graph.connected_components().is_empty());
        for _ in 0..7 {
            graph.add_node().unwrap();
        }
        for (a, b) in [(0, 3), (3, 2), (2, 0), (4, 6)] {
            graph.add_edge(a, b).unwrap();
        }
        graph.remove_node(1);
        assert_eq!(
            graph.connected_components(),
            [vec![0, 2, 3], vec![4, 6], vec![5]]
        );
        graph.remove_edge(0, 2).unwrap();
        graph.remove_edge(0, 3).unwrap();
        assert_eq!(
            graph.connected_components(),
            [vec![0], vec![2, 3], vec![4, 6], vec![5]]
        );
    }

    #[test]
    fn shortest_path_is_stable_and_respects_deletion() {
        let mut graph = Graph::new();
        for _ in 0..5 {
            graph.add_node().unwrap();
        }
        for (a, b) in [(0, 2), (2, 3), (0, 1), (1, 3)] {
            graph.add_edge(a, b).unwrap();
        }
        assert_eq!(graph.shortest_path(0, 3), Ok(Some(vec![0, 1, 3])));
        assert_eq!(graph.shortest_path(0, 0), Ok(Some(vec![0])));
        assert_eq!(graph.shortest_path(0, 4), Ok(None));
        assert!(graph.remove_node(1));
        assert_eq!(graph.shortest_path(0, 3), Ok(Some(vec![0, 2, 3])));
        assert!(graph.shortest_path(0, 1).is_err());
        assert!(graph.shortest_path(9, 0).is_err());
    }
}
