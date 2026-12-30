use abmseed_core::{Model, RandomStream, Schedule, Ticket, sample};
use serde::{Deserialize, Serialize};

/// Marks an agent that sends nothing; ids stay below `MAX_CELLS`.
#[cfg(feature = "parallel")]
const NONE: u32 = u32::MAX;

pub struct Exchange {
    balance: Vec<u64>,
    incoming: Vec<u32>,
    /// Recipient per agent, reused by parallel steps (empty until first used).
    #[cfg(feature = "parallel")]
    targets: Vec<u32>,
    minimum: u64,
    seed: u64,
    tick: u64,
}

/// Versioned state of an exchange simulation after a completed step.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExchangeCheckpoint {
    pub format_version: u32,
    pub engine_version: String,
    pub balances: Vec<u64>,
    /// Decimal strings preserve all bits in JSON consumers.
    pub minimum: String,
    pub seed: String,
    pub tick: String,
}
#[derive(Debug, Serialize, PartialEq)]
pub struct Wealth {
    pub tick: u64,
    pub total: u64,
    pub empty: usize,
    pub gini: f64,
}
impl Exchange {
    pub fn checkpoint(&self) -> ExchangeCheckpoint {
        ExchangeCheckpoint {
            format_version: 1,
            engine_version: env!("CARGO_PKG_VERSION").into(),
            balances: self.balance.clone(),
            minimum: self.minimum.to_string(),
            seed: self.seed.to_string(),
            tick: self.tick.to_string(),
        }
    }

    pub fn from_checkpoint(checkpoint: ExchangeCheckpoint) -> Result<Self, &'static str> {
        crate::checkpoint::check_version(checkpoint.format_version, &checkpoint.engine_version)?;
        let minimum =
            crate::checkpoint::parse_u64(&checkpoint.minimum, "invalid checkpoint minimum")?;
        let seed = crate::checkpoint::parse_u64(&checkpoint.seed, "invalid checkpoint seed")?;
        let tick = crate::checkpoint::parse_u64(&checkpoint.tick, "invalid checkpoint tick")?;
        let population =
            u32::try_from(checkpoint.balances.len()).map_err(|_| "invalid population")?;
        let total = checkpoint
            .balances
            .iter()
            .try_fold(0u64, |sum, &balance| sum.checked_add(balance));
        if total != Some(u64::from(population) * 10) {
            return Err("invalid checkpoint balances");
        }
        let mut exchange = Self::new(population, minimum, seed)?;
        exchange.balance = checkpoint.balances;
        exchange.tick = tick;
        Ok(exchange)
    }
    pub fn new(population: u32, minimum: u64, seed: u64) -> Result<Self, &'static str> {
        if !(2..=crate::MAX_CELLS).contains(&population) || minimum == 0 {
            return Err("invalid population or minimum");
        }
        Ok(Self {
            balance: vec![10; population as usize],
            incoming: vec![0; population as usize],
            #[cfg(feature = "parallel")]
            targets: Vec::new(),
            minimum,
            seed,
            tick: 0,
        })
    }
    pub fn balances(&self) -> &[u64] {
        &self.balance
    }
}
impl Model for Exchange {
    type Output = Wealth;
    fn step(&mut self) {
        let n = self.balance.len() as u32;
        let random = RandomStream::new(self.seed, self.tick, 4);
        let minimum = self.minimum;
        // Recipient of agent `id`, or None when it cannot send.
        let recipient = |(id, &b): (usize, &u64)| {
            (b >= minimum).then(|| {
                let k = random.sample(id as u32, n - 1);
                k + u32::from(k >= id as u32)
            })
        };
        self.incoming.fill(0);
        #[cfg(feature = "parallel")]
        if self.balance.len() >= crate::PARALLEL_MIN {
            use rayon::prelude::*;
            self.targets.resize(self.balance.len(), NONE);
            self.targets
                .par_iter_mut()
                .zip(&self.balance)
                .enumerate()
                .for_each(|(id, (target, b))| *target = recipient((id, b)).unwrap_or(NONE));
            for &r in &self.targets {
                if r != NONE {
                    self.incoming[r as usize] += 1;
                }
            }
            self.balance
                .par_iter_mut()
                .zip(&self.targets)
                .zip(&self.incoming)
                .for_each(|((b, &target), &gain)| {
                    *b = *b - u64::from(target != NONE) + u64::from(gain);
                });
            self.tick += 1;
            return;
        }
        for id in 0..self.balance.len() {
            if let Some(r) = recipient((id, &self.balance[id])) {
                self.incoming[r as usize] += 1;
                self.balance[id] -= 1;
            }
        }
        for (b, &gain) in self.balance.iter_mut().zip(&self.incoming) {
            *b += u64::from(gain);
        }
        self.tick += 1;
    }
    fn observe(&self) -> Wealth {
        let mut a = self.balance.clone();
        a.sort_unstable();
        let n = a.len() as f64;
        let total: u64 = a.iter().sum();
        let numerator: f64 = a
            .iter()
            .enumerate()
            .map(|(i, &x)| (2.0 * i as f64 + 1.0 - n) * x as f64)
            .sum();
        Wealth {
            total,
            tick: self.tick,
            gini: numerator / (n * total as f64),
            empty: a.partition_point(|&x| x == 0),
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, PartialEq)]
pub enum Event {
    Restock(u32),
    Buy(u32),
}
#[derive(Debug, Default, Clone, Serialize, PartialEq)]
pub struct MarketStats {
    pub time: u64,
    pub stock: u64,
    pub supplied: u64,
    pub sold: u64,
    pub missed: u64,
    pub processed: u64,
}
pub struct Market {
    queue: Schedule<Event>,
    stats: MarketStats,
    seed: u64,
    orders: Vec<Option<Ticket>>,
}
impl Market {
    pub fn new(buyers: u32, stock: u32, seed: u64) -> Result<Self, &'static str> {
        if buyers > 1_000_000 {
            return Err("too many buyers");
        }
        let mut m = Self {
            queue: Schedule::default(),
            stats: MarketStats {
                stock: stock.into(),
                ..Default::default()
            },
            seed,
            orders: vec![None; buyers as usize],
        };
        for id in 0..buyers {
            m.reserve(id)?;
        }
        Ok(m)
    }
    pub fn restock(&mut self, time: u64, quantity: u32) -> Result<Ticket, &'static str> {
        self.queue.schedule(time, 0, Event::Restock(quantity))
    }
    fn reserve(&mut self, id: u32) -> Result<(), &'static str> {
        let now = self.queue.now();
        let delay = 1 + sample(self.seed, now, id, 5, 32) as u64;
        let t = now.checked_add(delay).ok_or("time overflow")?;
        self.orders[id as usize] = Some(self.queue.schedule(t, 1, Event::Buy(id))?);
        Ok(())
    }
    pub fn leave(&mut self, id: u32) -> bool {
        self.orders
            .get_mut(id as usize)
            .and_then(Option::take)
            .and_then(|k| self.queue.cancel(k))
            .is_some()
    }
    pub fn next_event(&mut self) -> Result<Option<(u64, Event)>, &'static str> {
        let Some((time, event)) = self.queue.pop() else {
            return Ok(None);
        };
        self.stats.time = time;
        self.stats.processed += 1;
        match event {
            Event::Restock(n) => {
                self.stats.stock += u64::from(n);
                self.stats.supplied += u64::from(n);
            }
            Event::Buy(id) => {
                if self.stats.stock > 0 {
                    self.stats.stock -= 1;
                    self.stats.sold += 1;
                } else {
                    self.stats.missed += 1;
                }
                self.reserve(id)?;
            }
        }
        Ok(Some((time, event)))
    }
    /// Current simulation time: the last processed event or `run_until` boundary.
    pub fn time(&self) -> u64 {
        self.stats.time
    }
    /// Process every event scheduled at or before `time` and advance the clock to `time`.
    ///
    /// Events after `time` stay queued, so restock priority and FIFO order are kept
    /// when the run continues. Afterwards `stats.time == time` even if no event fell
    /// on that instant, and restocks can be scheduled at `time` or later. Calling it
    /// again with the same `time` processes only events added at that instant since.
    /// A boundary before the current time is an error and leaves the market unchanged.
    pub fn run_until(&mut self, time: u64) -> Result<MarketStats, &'static str> {
        if time < self.queue.now() {
            return Err("cannot run until a past time");
        }
        while self.queue.peek().is_some_and(|(at, _, _)| at <= time) {
            self.next_event()?;
        }
        self.queue.advance(time)?;
        self.stats.time = time;
        Ok(self.stats.clone())
    }
    pub fn run_events(&mut self, limit: u32) -> Result<MarketStats, &'static str> {
        for _ in 0..limit {
            if self.next_event()?.is_none() {
                break;
            }
        }
        Ok(self.stats.clone())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn conservation() {
        let mut m = Exchange::new(80, 2, 73).unwrap();
        for _ in 0..100 {
            m.step();
            assert!(m.balances().iter().all(|&x| x > 0));
            assert_eq!(m.balances().iter().sum::<u64>(), 800);
        }
        assert!((0.0..=1.0).contains(&m.observe().gini));
        assert_eq!(Exchange::new(2, 1, 0).unwrap().run(12).gini, 0.0);
    }
    #[test]
    fn timing() {
        let mut m = Market::new(2, 0, 9).unwrap();
        assert!(m.leave(1));
        assert!(!m.leave(1));
        let time = 1 + u64::from(sample(9, 0, 0, 5, 32));
        m.restock(time, 1).unwrap();
        assert_eq!(m.next_event().unwrap(), Some((time, Event::Restock(1))));
        assert_eq!(m.next_event().unwrap(), Some((time, Event::Buy(0))));
        let r = m.run_events(100).unwrap();
        assert_eq!((r.stock, r.sold, r.missed), (0, 1, 100));
        assert_eq!(r.stock + r.sold, r.supplied);
        assert!(m.leave(0));
        assert_eq!(m.next_event().unwrap(), None);
    }
    #[test]
    fn run_until_boundaries() {
        let mut m = Market::new(0, 2, 1).unwrap();
        let r = m.run_until(10).unwrap();
        assert_eq!((r.time, r.processed, r.stock), (10, 0, 2));
        assert_eq!(m.run_until(10).unwrap(), r);
        assert!(m.run_until(9).is_err());
        assert_eq!(m.time(), 10);
        assert!(m.restock(9, 1).is_err());
        m.restock(10, 3).unwrap();
        m.restock(12, 4).unwrap();
        let r = m.run_until(10).unwrap();
        assert_eq!((r.time, r.processed, r.stock), (10, 1, 5));
        let r = m.run_until(11).unwrap();
        assert_eq!((r.time, r.processed, r.stock), (11, 1, 5));
        assert_eq!(m.next_event().unwrap(), Some((12, Event::Restock(4))));
        assert_eq!(m.run_until(u64::MAX).unwrap().time, u64::MAX);
    }
}
