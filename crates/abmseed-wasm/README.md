# abmseed-wasm

WebAssembly bindings for [abmseed](https://github.com/kent-tokyo/abmseed), an agent-based modeling (ABM) and simulation library written in Rust. Run models such as Schelling segregation, Boids, SIR epidemics, Sugarscape and traffic in the browser. The API is still evolving.

```sh
npm install abmseed-wasm
```

```js
import init, { Schelling } from "abmseed-wasm";

await init();
const town = new Schelling(256, 256, 80, 30, 17n);
console.log(JSON.parse(town.step(100)));
const cells = town.snapshot(); // Uint8Array: 0 vacant, 1 and 2 groups
town.free();
```

Seeds are `BigInt` values. The build runs on one thread. For long simulations, call `step` in small batches and yield to the browser between them.

The same seed gives the same result in native Rust, [Python](https://pypi.org/project/abmseed/) and WebAssembly.

- [Built-in models](https://github.com/kent-tokyo/abmseed/blob/main/docs/models.md)
- [Model Gallery demo](https://kent-tokyo.github.io/abmseed/gallery/)
- [Feature matrix](https://github.com/kent-tokyo/abmseed/blob/main/docs/feature-matrix.md)

License: MIT or Apache-2.0.
