import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import init, { Schelling } from "abmseed-wasm";

const packageEntry = import.meta.resolve("abmseed-wasm");
const fromPackage = name => readFileSync(new URL(name, packageEntry));
await init({ module_or_path: fromPackage("./abmseed_bg.wasm") });
const expected = JSON.parse(readFileSync(process.env.ABMSEED_REFERENCE, "utf8"));
const town = new Schelling(19, 13, 80, 45, 2n ** 64n - 1n);
assert.deepEqual(JSON.parse(town.step(100)), expected.stats);
assert.deepEqual([...town.snapshot()], expected.cells);
town.free();
const metadata = JSON.parse(fromPackage("./package.json"));
assert.equal(metadata.license, "MIT OR Apache-2.0");
for (const name of ["LICENSE-MIT", "LICENSE-APACHE"]) {
  assert.deepEqual(fromPackage(`./${name}`), readFileSync(`${process.env.ABMSEED_LICENSE_DIR}/${name}`));
}
console.log("Installed npm package matches Rust and includes licenses");
