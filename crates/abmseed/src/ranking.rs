use crate::parameter_grid::{GridSearchError, evaluate_grid};

#[derive(Debug, Clone, PartialEq)]
pub struct ScoredParameters<T> {
    pub parameters: Vec<T>,
    pub score: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct GridRanking<T> {
    pub ranked: Vec<ScoredParameters<T>>,
    pub evaluated: usize,
}

#[derive(Debug, PartialEq)]
pub enum RankingError<E> {
    ZeroLimit,
    Evaluation(E),
    NonFiniteScore,
    CountOverflow,
}

/// Retain up to `limit` minimum-score candidates while evaluating a grid lazily.
/// Equal scores retain their original candidate order. An empty axis yields an
/// empty ranking. A zero limit is rejected without evaluating any candidates.
pub fn rank_grid<T: Clone, E>(
    axes: Vec<Vec<T>>,
    limit: usize,
    objective: impl FnMut(&[T]) -> Result<f64, E>,
) -> Result<GridRanking<T>, RankingError<E>> {
    if limit == 0 {
        return Err(RankingError::ZeroLimit);
    }
    let mut ranked: Vec<ScoredParameters<T>> = Vec::new();
    let evaluated = evaluate_grid(axes, objective, |parameters, score| {
        let position = ranked.partition_point(|entry| entry.score <= score);
        if position < limit {
            ranked.insert(position, ScoredParameters { parameters, score });
            if ranked.len() > limit {
                ranked.pop();
            }
        }
    })
    .map_err(|error| match error {
        GridSearchError::Evaluation(error) => RankingError::Evaluation(error),
        GridSearchError::NonFiniteScore => RankingError::NonFiniteScore,
        GridSearchError::CountOverflow => RankingError::CountOverflow,
    })?;
    Ok(GridRanking { ranked, evaluated })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn keeps_lowest_scores_and_stable_ties() {
        let ranking = rank_grid(vec![vec![3, 1, 2, 1]], 3, |p| Ok::<_, ()>(p[0] as f64)).unwrap();
        assert_eq!(ranking.evaluated, 4);
        assert_eq!(
            ranking
                .ranked
                .iter()
                .map(|r| r.parameters[0])
                .collect::<Vec<_>>(),
            [1, 1, 2]
        );
        let ties = rank_grid(vec![vec![3, 1, 2]], 2, |_| Ok::<_, ()>(0.0)).unwrap();
        assert_eq!(
            ties.ranked
                .iter()
                .map(|r| r.parameters[0])
                .collect::<Vec<_>>(),
            [3, 1]
        );
    }
    #[test]
    fn rejects_invalid_inputs_and_propagates_errors() {
        assert_eq!(
            rank_grid(vec![vec![1]], 0, |_| -> Result<f64, ()> {
                panic!("must not evaluate")
            }),
            Err(RankingError::ZeroLimit)
        );
        assert_eq!(
            rank_grid(vec![vec![1]], 1, |_| Err::<f64, _>("bad")),
            Err(RankingError::Evaluation("bad"))
        );
        assert_eq!(
            rank_grid(vec![vec![1]], 1, |_| Ok::<_, ()>(f64::NAN)),
            Err(RankingError::NonFiniteScore)
        );
        assert!(
            rank_grid(vec![Vec::<i32>::new()], 1, |_| Ok::<_, ()>(1.0))
                .unwrap()
                .ranked
                .is_empty()
        );
    }
}
