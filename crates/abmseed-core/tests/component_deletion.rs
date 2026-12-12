use abmseed_core::Graph;
use std::collections::BTreeMap;

#[test]
fn all_five_node_graphs_and_deletion_subsets() {
    let pairs: Vec<_> = (0..5).flat_map(|b| (0..b).map(move |a| (a, b))).collect();
    for mask in 0..(1 << pairs.len()) {
        let mut graph = Graph::new();
        for id in 0..5 {
            assert_eq!(graph.add_node(), Ok(id));
        }
        let mut edges = Vec::new();
        for (i, &(a, b)) in pairs.iter().enumerate() {
            if mask & (1 << i) != 0 {
                graph.add_edge(a, b).unwrap();
                edges.push((a, b));
            }
        }
        for removed in 0..32 {
            let live = |id: u32| removed & (1 << id) == 0;
            let mut trial = graph.clone();
            for id in (0..5).filter(|&id| !live(id)) {
                assert!(trial.remove_node(id));
                assert!(!trial.remove_node(id));
                assert!(trial.neighbors(id).is_none());
            }
            // Union labels using only the original surviving edges, independently
            // of the implementation's adjacency and breadth-first traversal.
            let mut labels = [0, 1, 2, 3, 4];
            let mut count = 0;
            for &(a, b) in &edges {
                if !live(a) || !live(b) {
                    continue;
                }
                count += 1;
                assert!(trial.neighbors(a).unwrap().contains(&b));
                assert!(trial.neighbors(b).unwrap().contains(&a));
                let (x, y) = (labels[a as usize], labels[b as usize]);
                for label in &mut labels {
                    if *label == x.max(y) {
                        *label = x.min(y);
                    }
                }
            }
            let mut groups = BTreeMap::<_, Vec<u32>>::new();
            for id in (0..5).filter(|&id| live(id)) {
                groups.entry(labels[id as usize]).or_default().push(id);
            }
            assert_eq!(trial.edge_count(), count);
            assert_eq!(
                trial.node_count(),
                groups.values().map(Vec::len).sum::<usize>()
            );
            assert_eq!(
                trial.connected_components(),
                groups.into_values().collect::<Vec<_>>(),
                "graph={mask} removed={removed}"
            );
            assert_eq!(trial.add_node(), Ok(5));
            assert!(trial.neighbors(5).unwrap().is_empty());
        }
    }
}
