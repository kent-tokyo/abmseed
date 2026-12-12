/// Lazy Cartesian product of parameter axes. The last axis varies fastest.
/// Duplicate values are retained and an empty axis produces no combinations.
#[derive(Clone, Debug)]
pub struct ParameterGrid<T> {
    axes: Vec<Vec<T>>,
    indices: Vec<usize>,
    done: bool,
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
}
