//! Run the external model using only the public APIs.
use abmseed::{Model, compare_interval, compare_models};
use external_model_example::Savings;

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--reference") {
        let mut model = Savings::new(u64::MAX, 2);
        model.run(100);
        println!("{:?}", model.balances());
        return;
    }

    let pairs = compare_models(
        &[1, 2, 3, 4, 5],
        100,
        |seed, treatment| Ok::<_, ()>(Savings::new(seed, if treatment { 2 } else { 1 })),
        |v| Some(*v as f64),
    )
    .unwrap();
    assert_eq!(pairs.len(), 5);
    println!(
        "mean difference and interval: {:?}",
        compare_interval(&pairs, 1)
    );
}
