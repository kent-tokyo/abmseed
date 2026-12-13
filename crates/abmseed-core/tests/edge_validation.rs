use abmseed_core::{DirectedGraph, Graph};

macro_rules! graph_cases {
    ($name:ident, $kind:ty) => {
        #[test]
        fn $name() {
            let mut graph = <$kind>::new();
            assert_eq!(graph.add_node(), Ok(0));
            assert_eq!(graph.add_node(), Ok(1));
            assert_eq!(graph.add_node(), Ok(2));
            assert!(graph.remove_node(1));
            for (a, b, error) in [
                (0, 0, "self edges are not supported"),
                (1, 1, "self edges are not supported"),
                (99, 99, "self edges are not supported"),
                (0, 1, "invalid node ID"),
                (1, 0, "invalid node ID"),
                (0, 99, "invalid node ID"),
                (99, 0, "invalid node ID"),
            ] {
                assert_eq!(graph.add_edge(a, b), Err(error));
                assert_eq!(graph.remove_edge(a, b), Err(error));
            }
            assert_eq!(graph.edge_count(), 0);
            assert_eq!(graph.add_edge(0, 2), Ok(true));
            assert_eq!(graph.add_edge(0, 2), Ok(false));
            assert_eq!(graph.remove_edge(0, 2), Ok(true));
            assert_eq!(graph.remove_edge(0, 2), Ok(false));
            assert_eq!(graph.add_node(), Ok(3));
        }
    };
}

graph_cases!(undirected_graph, Graph);
graph_cases!(directed_graph, DirectedGraph);
