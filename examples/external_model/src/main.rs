//! Run the external model using only the public APIs.
use abmseed::{compare_interval, compare_models};
use external_model_example::{Savings, savings_balances, scheduled_order};

fn main() {
    match std::env::args().nth(1).as_deref() {
        Some("--reference") => {
            println!("{:?}", savings_balances(u64::MAX, 2, 100));
            return;
        }
        Some("--event-order") => {
            let order = scheduled_order();
            assert_eq!(order, [1, 2, 3, 4]);
            println!("{order:?}");
            return;
        }
        _ => {}
    }

    let pairs = compare_models(
        &[1, 2, 3, 3, 5],
        100,
        |seed, treatment| Ok::<_, ()>(Savings::new(seed, if treatment { 2 } else { 1 })),
        |gini| *gini,
    )
    .unwrap();
    assert_eq!(pairs.len(), 5);
    assert_eq!(pairs[2], pairs[3]);
    let missing = pairs
        .iter()
        .filter(|pair| pair.difference.is_none())
        .count();
    println!(
        "Gini difference and interval: {:#?} ({missing} missing pairs)",
        compare_interval(&pairs, 1)
    );
}
