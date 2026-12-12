use abmseed_core::DirectedGraph;

#[test]
fn all_four_node_digraphs_after_each_single_deletion() {
    let pairs: Vec<_> = (0..4)
        .flat_map(|i| (0..4).filter(move |&j| i != j).map(move |j| (i, j)))
        .collect();
    for mask in 0..(1 << pairs.len()) {
        let mut graph = DirectedGraph::new();
        for _ in 0..4 {
            graph.add_node().unwrap();
        }
        let mut edges = [[false; 4]; 4];
        for (bit, &(i, j)) in pairs.iter().enumerate() {
            if mask & (1 << bit) != 0 {
                graph.add_edge(i as u32, j as u32).unwrap();
                edges[i][j] = true;
            }
        }
        for removed in 0..4 {
            let mut trial = graph.clone();
            assert!(trial.remove_node(removed as u32));
            assert!(!trial.remove_node(removed as u32));
            assert!(trial.predecessors(removed as u32).is_none());
            assert!(trial.successors(removed as u32).is_none());
            let live: Vec<_> = (0..4).filter(|&i| i != removed).collect();
            let mut distance = [[4usize; 4]; 4];
            let mut count = 0;
            for &i in &live {
                distance[i][i] = 0;
                let from = trial.successors(i as u32).unwrap();
                let to = trial.predecessors(i as u32).unwrap();
                assert!(!from.contains(&(removed as u32)));
                assert!(!to.contains(&(removed as u32)));
                for &j in &live {
                    assert_eq!(from.contains(&(j as u32)), edges[i][j]);
                    assert_eq!(to.contains(&(j as u32)), edges[j][i]);
                    if edges[i][j] {
                        distance[i][j] = 1;
                        count += 1;
                    }
                }
            }
            assert_eq!(trial.edge_count(), count);
            // Floyd-Warshall on the surviving input matrix. Four denotes infinity.
            for &k in &live {
                for &i in &live {
                    for &j in &live {
                        distance[i][j] = distance[i][j].min(distance[i][k] + distance[k][j]);
                    }
                }
            }
            for (i, row) in distance.iter().enumerate() {
                for (j, &length) in row.iter().enumerate() {
                    let path = trial.shortest_path(i as u32, j as u32);
                    if i == removed || j == removed {
                        assert!(path.is_err());
                    } else if length == 4 {
                        assert_eq!(path, Ok(None));
                    } else {
                        let nodes = path.unwrap().unwrap();
                        assert_eq!(nodes.len(), length + 1, "graph={mask} removed={removed}");
                        assert_eq!(nodes[0], i as u32);
                        assert_eq!(nodes[length], j as u32);
                        assert!(!nodes.contains(&(removed as u32)));
                        assert!(
                            nodes
                                .windows(2)
                                .all(|p| edges[p[0] as usize][p[1] as usize])
                        );
                    }
                }
            }
        }
    }
}
