use abmseed_core::{GridSearchError, RankingError, grid_search, rank_grid};

#[test]
fn best_candidate_matches_ranked_first_across_grid_shapes() {
    let grids = [
        vec![],
        vec![vec![]],
        vec![vec![1]],
        vec![vec![1, 2, 3]],
        vec![vec![3, 2, 1]],
        vec![vec![1, 1, 2]],
        vec![vec![0, -1, 1]],
        vec![vec![1, 2], vec![3, 4]],
        vec![vec![2, 2], vec![]],
        vec![vec![0, 1], vec![1, 0], vec![2, 2]],
    ];
    for axes in grids {
        let mut seen_search = Vec::new();
        let best = grid_search(axes.clone(), |p| {
            seen_search.push(p.to_vec());
            Ok::<_, ()>(p.iter().map(|x| x * x).sum::<i32>() as f64)
        })
        .unwrap();
        let mut seen_rank = Vec::new();
        let ranking = rank_grid(axes, 3, |p| {
            seen_rank.push(p.to_vec());
            Ok::<_, ()>(p.iter().map(|x| x * x).sum::<i32>() as f64)
        })
        .unwrap();
        assert_eq!(seen_search, seen_rank);
        assert_eq!(ranking.evaluated, seen_search.len());
        assert_eq!(
            best.as_ref().map(|v| (&v.parameters, v.score)),
            ranking.ranked.first().map(|v| (&v.parameters, v.score))
        );
        if let Some(best) = best {
            assert_eq!(best.evaluated, ranking.evaluated);
        }
    }
}

#[test]
fn errors_stop_evaluation_at_the_same_candidate() {
    let mut seen = Vec::new();
    let error = grid_search(vec![vec![1, 2, 3]], |p| {
        seen.push(p[0]);
        if p[0] == 2 { Err("failure") } else { Ok(0.0) }
    });
    assert_eq!(error, Err(GridSearchError::Evaluation("failure")));
    assert_eq!(seen, [1, 2]);
    let mut seen = Vec::new();
    let error = rank_grid(vec![vec![1, 2, 3]], 1, |p| {
        seen.push(p[0]);
        if p[0] == 2 {
            Ok::<_, ()>(f64::INFINITY)
        } else {
            Ok(0.0)
        }
    });
    assert_eq!(error, Err(RankingError::NonFiniteScore));
    assert_eq!(seen, [1, 2]);
}
