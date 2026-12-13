import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import init, {random_draw, random_draws, random_sample, random_samples} from '../../target/web/abmseed.js';

await init({module_or_path: readFileSync('target/web/abmseed_bg.wasm')});
const cases = JSON.parse(readFileSync('tests/random_bindings/cases.json', 'utf8'));
for (const item of cases) {
    const seed = BigInt(item.seed), tick = BigInt(item.tick);
    const agents = Uint32Array.of(item.agent, item.agent);
    assert.equal(random_draw(seed, tick, item.agent, item.stream).toString(), item.draw);
    assert.equal(random_sample(seed, tick, item.agent, item.stream, item.bound), item.sample);
    assert.deepEqual([...random_draws(seed, tick, agents, item.stream)], [BigInt(item.draw), BigInt(item.draw)]);
    assert.deepEqual([...random_samples(seed, tick, agents, item.stream, item.bound)], [item.sample, item.sample]);
}
console.log(`Wasm random vectors passed (${cases.length} cases)`);
