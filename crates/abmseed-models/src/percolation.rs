//! Site percolation on a square lattice, opened one site at a time
//! (Newman-Ziff). After k steps the open set is a uniformly random k-subset.
use abmseed::{Model, sample};
use serde::Serialize;

/// Random stream for the opening order.
const STREAM: u32 = 13;
const MAX_CELLS: u32 = 4_194_304;

#[derive(Debug, Clone)]
pub struct Percolation {
    width: u32,
    height: u32,
    order: Vec<u32>,
    open: Vec<bool>,
    /// Union-find over sites for cluster sizes.
    parent: Vec<u32>,
    size: Vec<u32>,
    /// Separate union-find for spanning. Index `n` is a virtual top node and
    /// `n + 1` a virtual bottom node. They are kept out of `parent` because
    /// they would merge distinct clusters that both touch a boundary.
    boundary: Vec<u32>,
    opened: u32,
    clusters: u32,
    largest: u32,
    spanning: bool,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct PercolationStats {
    pub open_sites: u32,
    /// Fraction of open sites, the occupation probability p of the canonical ensemble.
    pub occupation: f64,
    /// Number of open clusters under 4-neighbor adjacency (open boundaries).
    pub clusters: u32,
    pub largest_cluster: u32,
    /// Whether an open path connects the top row to the bottom row.
    pub spanning: bool,
}

impl Percolation {
    pub fn new(width: u32, height: u32, seed: u64) -> Result<Self, &'static str> {
        let n = match width.checked_mul(height) {
            Some(n) if width >= 1 && height >= 1 && n <= MAX_CELLS => n,
            _ => return Err("grid out of range"),
        };
        let mut order: Vec<u32> = (0..n).collect();
        for i in (1..n).rev() {
            order.swap(i as usize, sample(seed, 0, i, STREAM, i + 1) as usize);
        }
        Self::with_order(width, height, order)
    }
    /// Use a caller-supplied permutation of `0..width * height` as the opening order.
    pub fn with_order(width: u32, height: u32, order: Vec<u32>) -> Result<Self, &'static str> {
        let n = match width.checked_mul(height) {
            Some(n) if width >= 1 && height >= 1 && n <= MAX_CELLS => n,
            _ => return Err("grid out of range"),
        };
        let mut seen = vec![false; n as usize];
        if order.len() != n as usize
            || order
                .iter()
                .any(|&c| c >= n || std::mem::replace(&mut seen[c as usize], true))
        {
            return Err("order must be a permutation of the cells");
        }
        Ok(Self {
            width,
            height,
            order,
            open: vec![false; n as usize],
            parent: (0..n).collect(),
            size: vec![1; n as usize],
            boundary: (0..n + 2).collect(),
            opened: 0,
            clusters: 0,
            largest: 0,
            spanning: false,
        })
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
    /// 1 for open sites and 0 for closed sites in row-major order.
    pub fn snapshot(&self) -> Vec<u8> {
        self.open.iter().map(|&o| u8::from(o)).collect()
    }
    pub fn opening_order(&self) -> &[u32] {
        &self.order
    }
    /// Cluster label of every site: the smallest cell index in its cluster, or None if closed.
    pub fn labels(&self) -> Vec<Option<u32>> {
        let mut parent = self.parent.clone();
        let mut smallest = vec![u32::MAX; parent.len()];
        let roots: Vec<u32> = (0..self.open.len() as u32)
            .map(|c| find(&mut parent, c))
            .collect();
        for (cell, &root) in roots.iter().enumerate() {
            if self.open[cell] {
                smallest[root as usize] = smallest[root as usize].min(cell as u32);
            }
        }
        roots
            .iter()
            .enumerate()
            .map(|(cell, &root)| self.open[cell].then(|| smallest[root as usize]))
            .collect()
    }
    fn union(&mut self, a: u32, b: u32) {
        let (mut a, mut b) = (find(&mut self.parent, a), find(&mut self.parent, b));
        if a == b {
            return;
        }
        if self.size[a as usize] < self.size[b as usize] {
            std::mem::swap(&mut a, &mut b);
        }
        self.clusters -= 1;
        self.parent[b as usize] = a;
        self.size[a as usize] += self.size[b as usize];
        self.largest = self.largest.max(self.size[a as usize]);
    }
}

fn link(parent: &mut [u32], a: u32, b: u32) {
    let (a, b) = (find(parent, a), find(parent, b));
    parent[a.max(b) as usize] = a.min(b);
}

fn find(parent: &mut [u32], mut x: u32) -> u32 {
    while parent[x as usize] != x {
        let next = parent[x as usize];
        parent[x as usize] = parent[next as usize];
        x = next;
    }
    x
}

impl Model for Percolation {
    type Output = PercolationStats;
    /// Open the next site. Does nothing once every site is open.
    fn step(&mut self) {
        let Some(&cell) = self.order.get(self.opened as usize) else {
            return;
        };
        self.opened += 1;
        self.open[cell as usize] = true;
        self.clusters += 1;
        self.largest = self.largest.max(1);
        let (w, h, n) = (self.width, self.height, self.open.len() as u32);
        let (x, y) = (cell % w, cell / w);
        let mut adjacent = Vec::with_capacity(4);
        if x > 0 {
            adjacent.push(cell - 1);
        }
        if x + 1 < w {
            adjacent.push(cell + 1);
        }
        if y > 0 {
            adjacent.push(cell - w);
        }
        if y + 1 < h {
            adjacent.push(cell + w);
        }
        for other in adjacent {
            if self.open[other as usize] {
                self.union(cell, other);
                link(&mut self.boundary, cell, other);
            }
        }
        if y == 0 {
            link(&mut self.boundary, cell, n);
        }
        if y + 1 == h {
            link(&mut self.boundary, cell, n + 1);
        }
        self.spanning = find(&mut self.boundary, n) == find(&mut self.boundary, n + 1);
    }
    fn observe(&self) -> PercolationStats {
        let n = self.open.len() as u32;
        PercolationStats {
            open_sites: self.opened,
            occupation: f64::from(self.opened) / f64::from(n),
            clusters: self.clusters,
            largest_cluster: self.largest,
            spanning: self.spanning,
        }
    }
}
