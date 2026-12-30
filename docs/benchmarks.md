# abmseed benchmarks: compared with krABMaga, Mesa and NumPy

On a 4 vCPU Linux cloud container, abmseed ran a 256×256 Schelling segregation model for 100 steps in 31.3 ms, against 487 ms for krABMaga 0.6.2 (15.6 times). On 200 runs of the same model it took 1.66 s, against 978 s for Mesa 3.5.3. Both libraries in each pair applied the same synchronous update rules and were checked to give the same grid at every step.

Measured on 2026-12-25 at abmseed `840da47`: Intel Xeon 2.30 GHz, 4 vCPU, 15 GiB, Ubuntu 24.04, rustc 1.100.1 with `--release`, Python 3.13, NumPy 2.4.0, Mesa 3.5.3, mesa-frames `8abb26f`, krABMaga 0.6.2. It was a shared machine, so timings can vary by tens of percent.

## Rust: abmseed and krABMaga

Serial, 100 steps, median of 10 runs.

| Grid | abmseed | krABMaga with its own grid | Time ratio |
| --- | ---: | ---: | ---: |
| 256×256 | 31.3 ms | 487 ms | 15.6 |
| 1024×1024 | 761 ms | 23.8 s | 31 |

200 runs of 256×256 on 4 threads (median of 10 pairs): abmseed 2.00 s, krABMaga 33.4 s.

One million discrete events (10 pairs): abmseed 109 ms and krABMaga 609 ms without cancellations; 134 ms and 197 ms when each buyer books its next event.

## Python: abmseed, Mesa, mesa-frames and NumPy

Built-in Rust model called from Python, 4 workers.

| Condition | Samples | abmseed | Compared with |
| --- | ---: | ---: | ---: |
| 32×32, 20 runs | 10 | 5.5 ms | 567 ms (Mesa) |
| 32×32, 20 runs | 10 | 2.6 ms | 3.28 s (mesa-frames) |
| 256×256, 200 runs | 1 | 1.66 s | 978 s (Mesa, 4 processes) |
| 256×256, 200 runs | 1 | 1.64 s | 849 s (mesa-frames, 4 threads) |
| 256×256, 200 runs | 10 | 1.63 s | 19.7 s (NumPy) |

## What these numbers do not show

- They are for one model with identical rules. They do not carry over to other models or to each library's full feature set.
- A model you write in Python runs at Python speed unless it uses [`abmseed.bulk`](python-bulk.md).
- Agents.jl, NetLogo, macOS, dedicated hardware, GPUs and multiple machines were not measured in this run.

## Reproduce

```sh
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 256 --batch
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 1024
cargo run --release --locked -p benchmarks --bin events
```

The full method and raw data are in [measurements.md](measurements.md) (Japanese).
