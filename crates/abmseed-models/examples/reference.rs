//! Generate expected values for the public bindings using the Rust API.
use abmseed_models::{Exchange, Market, Model, Schelling, compare};
use serde_json::json;
fn main() {
    let mut m = Schelling::new(19, 13, 80, 45, u64::MAX).unwrap();
    let mut small = Schelling::from_cells(3, 3, vec![1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17).unwrap();
    let divergence = small.first_divergence(20, 5).unwrap();
    let actions = small.step_traced();
    let stats = m.run(100);
    println!(
        "{}",
        json!({
            "stats":stats,"cells":m.snapshot(),"divergence":divergence,
            "actions":actions,"small":small.snapshot(),
            "market":Market::new(7,5,17).unwrap().run_events(100).unwrap(),
            "exchange":Exchange::new(64,2,17).unwrap().run(100),
            "comparison":compare(15,18,80,[30,40],&[17,u64::MAX],10).unwrap()
        })
    );
}
