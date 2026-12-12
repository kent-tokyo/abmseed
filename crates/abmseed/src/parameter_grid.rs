/// Lazy Cartesian product of parameter axes. The last axis varies fastest.
/// Duplicate values are retained and an empty axis produces no combinations.
#[derive(Clone, Debug)]
pub struct ParameterGrid<T> {
    axes: Vec<Vec<T>>,
    indices: Vec<usize>,
    done: bool,
}

/// Lazily vary one parameter at a time around a baseline.
#[derive(Clone, Debug)]
pub struct OneAtATime<T> {
    baseline: Vec<T>,
    axes: Vec<Vec<T>>,
    axis: usize,
    index: usize,
    emitted_baseline: bool,
}

impl<T> OneAtATime<T> {
    /// Each axis contains alternative values for the corresponding baseline value.
    pub fn new(baseline: Vec<T>, axes: Vec<Vec<T>>) -> Result<Self, &'static str> {
        if baseline.len() != axes.len() {
            return Err("baseline and axes must have equal length");
        }
        Ok(Self {
            baseline,
            axes,
            axis: 0,
            index: 0,
            emitted_baseline: false,
        })
    }
}

impl<T: Clone + PartialEq> Iterator for OneAtATime<T> {
    /// The baseline has no changed axis; alternatives contain their axis index.
    type Item = (Option<usize>, Vec<T>);

    fn next(&mut self) -> Option<Self::Item> {
        if !self.emitted_baseline {
            self.emitted_baseline = true;
            return Some((None, self.baseline.clone()));
        }
        while self.axis < self.axes.len() {
            if self.index == self.axes[self.axis].len() {
                self.axis += 1;
                self.index = 0;
                continue;
            }
            let candidate = &self.axes[self.axis][self.index];
            self.index += 1;
            if *candidate == self.baseline[self.axis] {
                continue;
            }
            let mut parameters = self.baseline.clone();
            parameters[self.axis] = candidate.clone();
            return Some((Some(self.axis), parameters));
        }
        None
    }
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
    fn one_at_a_time_changes_one_axis_and_preserves_order() {
        let design = OneAtATime::new(vec![1, 10], vec![vec![1, 2, 2], vec![10, 20]]).unwrap();
        assert_eq!(
            design.collect::<Vec<_>>(),
            [
                (None, vec![1, 10]),
                (Some(0), vec![2, 10]),
                (Some(0), vec![2, 10]),
                (Some(1), vec![1, 20])
            ]
        );
        assert!(OneAtATime::new(vec![1], vec![]).is_err());
        assert_eq!(
            OneAtATime::<i32>::new(vec![], vec![])
                .unwrap()
                .collect::<Vec<_>>(),
            [(None, vec![])]
        );
    }
}
