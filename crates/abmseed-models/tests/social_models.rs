//! Cultural dissemination, bounded confidence and threshold cascades against
//! exact results.
use abmseed_models::{
    BoundedConfidence, CulturalDissemination, Model, OPINION_SCALE, ThresholdCascade,
};

#[test]
fn two_sites_agree_exactly_when_they_start_with_a_shared_trait() {
    // Probability of at least one shared feature: 1 - (1 - 1/q)^F.
    let (features, traits, runs) = (3, 4, 40_000_u32);
    let mut agreed = 0;
    for seed in 0..runs {
        let mut pair = CulturalDissemination::new(2, 1, features, traits, u64::from(seed)).unwrap();
        while pair.observe().active_bonds > 0 {
            pair.step();
        }
        agreed += u32::from(pair.observe().cultures == 1);
    }
    let exact = 1.0 - (1.0 - 1.0 / f64::from(traits)).powi(features as i32);
    let estimate = f64::from(agreed) / f64::from(runs);
    let error = (exact * (1.0 - exact) / f64::from(runs)).sqrt();
    assert!(
        (estimate - exact).abs() < 4.0 * error,
        "{estimate} vs {exact}"
    );
}

#[test]
fn culture_freezes_when_no_bond_is_active() {
    let mut town = CulturalDissemination::new(8, 8, 3, 10, 4).unwrap();
    let mut steps = 0;
    while town.observe().active_bonds > 0 {
        town.step();
        steps += 1;
        assert!(steps < 100_000);
    }
    let frozen = town.snapshot().to_vec();
    town.run(50);
    assert_eq!(town.snapshot(), frozen);
    let stats = town.observe();
    assert!(stats.largest_region >= 1 && stats.largest_region <= 64);
    assert!(CulturalDissemination::new(1, 1, 3, 4, 0).is_err());
    assert!(CulturalDissemination::new(2, 2, 0, 4, 0).is_err());
    assert!(CulturalDissemination::new(2, 2, 3, 1, 0).is_err());
    assert!(CulturalDissemination::from_traits(2, 2, 2, vec![0; 7], 0).is_err());
}

#[test]
fn bounded_confidence_conserves_the_sum_and_never_widens() {
    let mut group = BoundedConfidence::new(200, OPINION_SCALE / 5, 30, 6).unwrap();
    let sum = |g: &BoundedConfidence| g.opinions().iter().map(|&x| u64::from(x)).sum::<u64>();
    let total = sum(&group);
    let mut range = group.observe().spread;
    for _ in 0..300 {
        group.step();
        assert_eq!(sum(&group), total);
        let spread = group.observe().spread;
        assert!(spread <= range);
        range = spread;
    }
}

#[test]
fn open_confidence_reaches_consensus_at_the_initial_mean() {
    let mut group = BoundedConfidence::new(100, OPINION_SCALE, 50, 2).unwrap();
    let mean = group.observe().mean;
    let stats = group.run(2_000);
    assert_eq!(stats.clusters, 1);
    assert!(stats.spread <= 2e-6, "{}", stats.spread);
    assert!((stats.mean - mean).abs() < 1e-12);
    let mut deaf = BoundedConfidence::new(100, 0, 50, 2).unwrap();
    let before = deaf.opinions().to_vec();
    deaf.run(50);
    assert_eq!(deaf.opinions(), before);
    assert!(BoundedConfidence::new(1, 0, 50, 0).is_err());
    assert!(BoundedConfidence::new(10, OPINION_SCALE + 1, 50, 0).is_err());
    assert!(BoundedConfidence::new(10, 0, 51, 0).is_err());
}

#[test]
fn granovetter_one_changed_threshold_stops_the_riot() {
    let thresholds: Vec<u32> = (0..100).collect();
    let mut riot = ThresholdCascade::from_thresholds(thresholds.clone()).unwrap();
    assert_eq!(riot.run(100).active, 100);
    let mut changed = thresholds;
    changed[1] = 2;
    let mut calm = ThresholdCascade::from_thresholds(changed).unwrap();
    let stats = calm.run(100);
    assert_eq!((stats.active, stats.settled), (1, true));
}

#[test]
fn cascade_ends_at_the_least_fixed_point_for_every_small_society() {
    // All 6^5 threshold vectors of five people.
    for code in 0..6_u32.pow(5) {
        let thresholds: Vec<u32> = (0..5).map(|i| code / 6_u32.pow(i) % 6).collect();
        let least = (0..=5_u32)
            .find(|&r| thresholds.iter().filter(|&&t| t <= r).count() as u32 == r)
            .or_else(|| (thresholds.iter().all(|&t| t > 0)).then_some(0))
            .unwrap();
        let mut society = ThresholdCascade::from_thresholds(thresholds).unwrap();
        let stats = society.run(6);
        assert_eq!((stats.active, stats.settled), (least, true), "{code}");
    }
    assert!(ThresholdCascade::from_thresholds(vec![2]).is_err());
    assert!(ThresholdCascade::new(10, 5, 4, 0).is_err());
    assert_eq!(
        ThresholdCascade::new(10, 0, 0, 0).unwrap().run(1).active,
        10
    );
}
