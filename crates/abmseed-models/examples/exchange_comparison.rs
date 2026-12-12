use abmseed_models::{Exchange, compare_interval, compare_models};

fn main() -> Result<(), &'static str> {
    let pairs = compare_models(
        &[1, 2, 3, 3],
        100,
        |seed, treatment| Exchange::new(100, if treatment { 2 } else { 1 }, seed),
        |wealth| Some(wealth.gini),
    )?;
    assert_eq!(pairs.len(), 4);
    assert_eq!(pairs[2].seed, pairs[3].seed);
    println!("{:?}", compare_interval(&pairs, 42));
    Ok(())
}
