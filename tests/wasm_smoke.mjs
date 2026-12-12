import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import init, { Crowd, Schelling, market, exchange, compare, paired_bootstrap } from "../target/web/abmseed.js";
await init({ module_or_path: readFileSync("target/web/abmseed_bg.wasm") });
const expected = JSON.parse(readFileSync("target/reference.json", "utf8"));
const paired = JSON.parse(paired_bootstrap(Float64Array.of(10,20,50), Float64Array.of(12,22,52), 17n, 0.95, 100));
assert.deepEqual(paired, {mean: 2, lower: 2, upper: 2, observations: 3, confidence: 0.95, resamples: 100, seed: "17"});
assert.throws(() => paired_bootstrap(Float64Array.of(1,2), Float64Array.of(1), 17n, 0.95, 100), /invalid paired/);
const seed = 2n ** 64n - 1n;
const town = new Schelling(19, 13, 80, 45, seed);
const small = Schelling.from_cells(3, 3, Uint8Array.of(1,1,2,2,2,2,0,0,0), 30, 17n);
assert.deepEqual(JSON.parse(small.first_divergence(20, 5)), expected.divergence);
assert.deepEqual(JSON.parse(small.step_traced()), expected.actions);
assert.deepEqual([...small.snapshot()], expected.small);
assert.deepEqual(JSON.parse(town.step(100)), expected.stats);
assert.deepEqual([...town.snapshot()], expected.cells);
assert.deepEqual(JSON.parse(market(7, 5, 17n, 100)), expected.market);
assert.deepEqual(JSON.parse(exchange(64, 2n, 17n, 100)), expected.exchange);
assert.deepEqual(JSON.parse(compare(15,18,80,Uint8Array.of(30,40),BigUint64Array.of(17n,seed),10)),expected.comparison);
assert.throws(() => new Schelling(2,3,80,40,seed), /invalid grid dimensions/);
small.free();
town.free();


const {create_record: wasmCreate, replay_record: wasmReplay} = await import("../target/web/abmseed.js");
const record = JSON.parse(wasmCreate(256,256,80,Uint8Array.of(30,40),75n,2));
assert.equal(record.seed, "75");
const replay = JSON.parse(wasmReplay(JSON.stringify(record)));
assert.equal(replay.first_decision.baseline.id, 4);
assert.equal(replay.first_decision.tick, 1);
record.rng = "unsupported";
assert.throws(() => wasmReplay(JSON.stringify(record)), /random algorithm mismatch/);

const crowdCase = JSON.parse(readFileSync("tests/crowd.json", "utf8"));
const crowd = new Crowd(JSON.stringify(crowdCase.config), JSON.stringify(crowdCase.people));
assert.deepEqual(JSON.parse(crowd.step(20)), expected.crowd);
assert.deepEqual(JSON.parse(crowd.snapshot()), expected.crowd_states);
crowd.free();
console.log("Wasm matches Rust");
