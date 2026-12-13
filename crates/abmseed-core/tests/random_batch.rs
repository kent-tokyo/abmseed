use abmseed_core::{draw, draw_many, sample, sample_checked, sample_many};

#[test]
fn batches_match_scalar_draws_and_samples() {
    for (seed, tick, stream) in [(0, 0, 0), (u64::MAX, u64::MAX, u32::MAX), (17, 33, 4)] {
        for ids in [vec![], vec![0], vec![7, 2, 7, u32::MAX]] {
            assert_eq!(
                draw_many(seed, tick, &ids, stream),
                ids.iter()
                    .map(|&id| draw(seed, tick, id, stream))
                    .collect::<Vec<_>>()
            );
            for bound in [1, 2, 17, u32::MAX] {
                let expected: Vec<_> = ids
                    .iter()
                    .map(|&id| sample(seed, tick, id, stream, bound))
                    .collect();
                assert_eq!(sample_many(seed, tick, &ids, stream, bound), Ok(expected));
                for &id in &ids {
                    assert_eq!(
                        sample_checked(seed, tick, id, stream, bound),
                        Ok(sample(seed, tick, id, stream, bound))
                    );
                }
            }
        }
    }
}

#[test]
fn zero_bound_is_rejected_for_scalar_and_empty_batches() {
    assert_eq!(sample_checked(1, 2, 3, 4, 0), Err("bound must be positive"));
    assert_eq!(sample_many(1, 2, &[], 4, 0), Err("bound must be positive"));
    assert_eq!(
        sample_many(1, 2, &[3, 3], 4, 0),
        Err("bound must be positive")
    );
}
