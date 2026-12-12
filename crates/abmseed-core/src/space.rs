/// A rectangular two-dimensional continuous space with periodic boundaries.
#[derive(Clone, Copy, Debug)]
pub struct PeriodicSpace2D {
    width: f64,
    height: f64,
}

impl PeriodicSpace2D {
    pub fn new(width: f64, height: f64) -> Result<Self, &'static str> {
        if !width.is_finite()
            || !height.is_finite()
            || width <= 0.0
            || height <= 0.0
            || width > f64::MAX / 2.0
            || height > f64::MAX / 2.0
        {
            return Err("invalid space dimensions");
        }
        Ok(Self { width, height })
    }

    /// Map a finite point into the half-open rectangle [0, width) × [0, height).
    pub fn wrap(&self, point: [f64; 2]) -> Result<[f64; 2], &'static str> {
        if !point.iter().all(|value| value.is_finite()) {
            return Err("point must be finite");
        }
        let wrap_axis = |value: f64, size: f64| {
            let wrapped = value.rem_euclid(size);
            if wrapped >= size { 0.0 } else { wrapped }
        };
        Ok([
            wrap_axis(point[0], self.width),
            wrap_axis(point[1], self.height),
        ])
    }

    /// Shortest Euclidean distance across periodic boundaries.
    pub fn distance(&self, a: [f64; 2], b: [f64; 2]) -> Result<f64, &'static str> {
        let a = self.wrap(a)?;
        let b = self.wrap(b)?;
        let x = (a[0] - b[0]).abs();
        let y = (a[1] - b[1]).abs();
        Ok(x.min(self.width - x).hypot(y.min(self.height - y)))
    }

    /// Return input indices within radius, in input order, including coincident points.
    pub fn within_radius(
        &self,
        center: [f64; 2],
        points: &[[f64; 2]],
        radius: f64,
    ) -> Result<Vec<usize>, &'static str> {
        if !radius.is_finite() || radius < 0.0 {
            return Err("invalid radius");
        }
        self.wrap(center)?;
        let mut result = Vec::new();
        for (index, &point) in points.iter().enumerate() {
            if self.distance(center, point)? <= radius {
                result.push(index);
            }
        }
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn wrap_distance_and_radius_cross_boundaries() {
        let space = PeriodicSpace2D::new(10.0, 8.0).unwrap();
        assert_eq!(space.wrap([-1.0, 9.0]).unwrap(), [9.0, 1.0]);
        assert_eq!(
            space.distance([0.5, 0.5], [9.5, 7.5]).unwrap(),
            2.0_f64.sqrt()
        );
        let points = [[9.5, 0.5], [5.0, 4.0], [0.5, 0.5], [10.5, 8.5]];
        assert_eq!(
            space.within_radius([0.5, 0.5], &points, 1.0).unwrap(),
            [0, 2, 3]
        );
    }
    #[test]
    fn invalid_inputs_are_rejected_even_with_no_points() {
        assert!(PeriodicSpace2D::new(0.0, 1.0).is_err());
        assert!(PeriodicSpace2D::new(f64::INFINITY, 1.0).is_err());
        let space = PeriodicSpace2D::new(10.0, 10.0).unwrap();
        assert!(space.within_radius([f64::NAN, 0.0], &[], 1.0).is_err());
        assert!(
            space
                .within_radius([0.0, 0.0], &[[0.0, f64::INFINITY]], 1.0)
                .is_err()
        );
        assert!(space.within_radius([0.0, 0.0], &[], -1.0).is_err());
    }
}
