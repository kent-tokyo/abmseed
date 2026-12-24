//! `Field2D::diffuse` gathers inner cells; it must stay bit-identical to the
//! plain definition, which scatters every cell in row-major order.
use abmseed_core::{BoundaryCondition, Direction, Field2D, draw};

#[test]
fn diffusion_matches_row_major_scatter_bit_for_bit() {
    use BoundaryCondition::*;
    for boundary in [Periodic, Fixed, Reflective, Absorbing] {
        for (w, h) in [(1, 1), (1, 6), (2, 2), (3, 3), (4, 5), (5, 4), (9, 7)] {
            let mut field = Field2D::new(w, h, boundary).unwrap();
            let mut expected = vec![0.0_f64; (w * h) as usize];
            for i in 0..w * h {
                let value = (draw(1, 0, i, 0) % 1_000_000) as f64 / 7.0 - 100.0;
                field.add(i % w, i / w, value).unwrap();
                expected[i as usize] += value;
            }
            for step in 0..4 {
                let rate = [0.3, 1.0, 0.0, 0.77][step];
                field.diffuse(rate).unwrap();
                let mut next = vec![0.0; expected.len()];
                for y in 0..h {
                    for x in 0..w {
                        let value = expected[(y * w + x) as usize];
                        next[(y * w + x) as usize] += value * (1.0 - rate);
                        for direction in Direction::ALL {
                            let (dx, dy) = direction.offset();
                            let nx = boundary.resolve(i64::from(x) + dx, w);
                            let ny = boundary.resolve(i64::from(y) + dy, h);
                            if let (Some(nx), Some(ny)) = (nx, ny) {
                                next[(ny * w + nx) as usize] += value * rate / 4.0;
                            }
                        }
                    }
                }
                expected = next;
                let bits = |v: &[f64]| v.iter().map(|x| x.to_bits()).collect::<Vec<_>>();
                assert_eq!(
                    bits(field.values()),
                    bits(&expected),
                    "{boundary:?} {w}x{h} step {step}"
                );
            }
        }
    }
}
