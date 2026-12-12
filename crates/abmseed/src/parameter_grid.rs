/// Lazy Cartesian product of parameter axes. The last axis varies fastest.
/// Duplicate values are retained and an empty axis produces no combinations.
#[derive(Clone, Debug)]
pub struct ParameterGrid<T> {
    axes: Vec<Vec<T>>,
    indices: Vec<usize>,
    done: bool,
}

/// Minimum-score candidate and number of evaluated combinations.
#[derive(Debug, Clone, PartialEq)]
pub struct GridSearchResult<T> {
    pub parameters: Vec<T>,
    pub score: f64,
    pub evaluated: usize,
}

#[derive(Debug, PartialEq)]
pub enum GridSearchError<E> {
    Evaluation(E),
    NonFiniteScore,
    CountOverflow,
}

/// Evaluate candidates lazily and minimize the score. The first candidate
/// wins ties. An empty axis yields `Ok(None)` without calling the objective.
pub fn grid_search<T: Clone, E>(
    axes: Vec<Vec<T>>,
    mut objective: impl FnMut(&[T]) -> Result<f64, E>,
) -> Result<Option<GridSearchResult<T>>, GridSearchError<E>> {
    let mut best: Option<GridSearchResult<T>> = None;
    let mut evaluated = 0usize;
    for parameters in ParameterGrid::new(axes) {
        let score = objective(&parameters).map_err(GridSearchError::Evaluation)?;
        if !score.is_finite() {
            return Err(GridSearchError::NonFiniteScore);
        }
        evaluated = evaluated
            .checked_add(1)
            .ok_or(GridSearchError::CountOverflow)?;
        if best.as_ref().is_none_or(|current| score < current.score) {
            best = Some(GridSearchResult {
                parameters,
                score,
                evaluated: 0,
            });
        }
    }
    if let Some(result) = &mut best {
        result.evaluated = evaluated;
    }
    Ok(best)
}

impl<T> ParameterGrid<T> {
    pub fn new(axes: Vec<Vec<T>>) -> Self {
        let done = axes.iter().any(Vec::is_empty);
        let indices = vec![0; axes.len()];
        Self {
            axes,
            indices,
            done,
        }
    }
}

impl<T: Clone> Iterator for ParameterGrid<T> {
    type Item = Vec<T>;

    fn next(&mut self) -> Option<Self::Item> {
        if self.done {
            return None;
        }
        let combination = self
            .axes
            .iter()
            .zip(&self.indices)
            .map(|(axis, &index)| axis[index].clone())
            .collect();
        self.done = true;
        for axis in (0..self.indices.len()).rev() {
            self.indices[axis] += 1;
            if self.indices[axis] < self.axes[axis].len() {
                self.done = false;
                break;
            }
            self.indices[axis] = 0;
        }
        Some(combination)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn product_order_duplicates_and_exhaustion() {
        let mut grid = ParameterGrid::new(vec![vec![1, 2], vec![7, 7, 9]]);
        assert_eq!(
            grid.by_ref().collect::<Vec<_>>(),
            vec![
                vec![1, 7],
                vec![1, 7],
                vec![1, 9],
                vec![2, 7],
                vec![2, 7],
                vec![2, 9]
            ]
        );
        assert_eq!(grid.next(), None);
    }
    #[test]
    fn empty_axes_and_empty_dimensions() {
        assert_eq!(ParameterGrid::<u8>::new(vec![vec![1], vec![]]).count(), 0);
        assert_eq!(
            ParameterGrid::<u8>::new(vec![]).collect::<Vec<_>>(),
            vec![vec![]]
        );
    }
    #[test]
    fn search_minimizes_and_retains_first_tie() {
        let result = grid_search(vec![vec![1, 2, 3], vec![0, 1]], |p| {
            Ok::<_, ()>(((p[0] - 2_i32).abs() + p[1]) as f64)
        })
        .unwrap()
        .unwrap();
        assert_eq!(result.parameters, [2, 0]);
        assert_eq!(result.score, 0.0);
        assert_eq!(result.evaluated, 6);
        let tie = grid_search(vec![vec![3, 2, 1]], |_| Ok::<_, ()>(1.0))
            .unwrap()
            .unwrap();
        assert_eq!(tie.parameters, [3]);
    }
    #[test]
    fn search_handles_empty_and_failed_evaluations() {
        let empty = grid_search(vec![Vec::<i32>::new()], |_| -> Result<f64, ()> {
            panic!("no candidates")
        })
        .unwrap();
        assert!(empty.is_none());
        assert_eq!(
            grid_search(vec![vec![1]], |_| Err::<f64, _>("bad")),
            Err(GridSearchError::Evaluation("bad"))
        );
        assert_eq!(
            grid_search(vec![vec![1]], |_| Ok::<_, ()>(f64::NAN)),
            Err(GridSearchError::NonFiniteScore)
        );
    }
}
