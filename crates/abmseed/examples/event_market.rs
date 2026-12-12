//! Process a small event-driven market through a chosen time horizon.
//! Run with `cargo run -p abmseed --example event_market`.
use abmseed::Schedule;

#[derive(Debug, PartialEq)]
enum Event {
    Restock(u32),
    Buy(u32),
}

#[derive(Debug, PartialEq)]
struct Outcome {
    stock: u32,
    sales: Vec<(u64, u32)>,
    pending: usize,
}

fn run(horizon: u64) -> Result<Outcome, &'static str> {
    let mut queue = Schedule::default();
    queue.schedule(1, 0, Event::Restock(2))?;
    queue.schedule(1, 1, Event::Buy(0))?;
    queue.schedule(3, 1, Event::Buy(1))?;
    let cancelled = queue.schedule(4, 1, Event::Buy(2))?;
    queue.cancel(cancelled);
    let mut stock = 0;
    let mut sales = Vec::new();
    while queue.peek().is_some_and(|(time, _, _)| time <= horizon) {
        let (time, event) = queue.pop().ok_or("event queue unexpectedly empty")?;
        match event {
            Event::Restock(quantity) => stock += quantity,
            Event::Buy(buyer) if stock > 0 => {
                stock -= 1;
                sales.push((time, buyer));
            }
            Event::Buy(_) => {}
        }
    }
    Ok(Outcome {
        stock,
        sales,
        pending: queue.len(),
    })
}

fn main() -> Result<(), &'static str> {
    let outcome = run(3)?;
    println!("time,buyer");
    for (time, buyer) in outcome.sales {
        println!("{time},{buyer}");
    }
    eprintln!(
        "remaining stock: {}; pending events: {}",
        outcome.stock, outcome.pending
    );
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn priority_cancellation_and_horizon() {
        assert_eq!(
            run(0).unwrap(),
            Outcome {
                stock: 0,
                sales: vec![],
                pending: 3
            }
        );
        assert_eq!(
            run(1).unwrap(),
            Outcome {
                stock: 1,
                sales: vec![(1, 0)],
                pending: 1
            }
        );
        assert_eq!(
            run(3).unwrap(),
            Outcome {
                stock: 0,
                sales: vec![(1, 0), (3, 1)],
                pending: 0
            }
        );
    }
}
