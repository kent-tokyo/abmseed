import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import init, {quantiles, pearson_correlation} from '../../target/web/abmseed.js';

await init({module_or_path: readFileSync('target/web/abmseed_bg.wasm')});
const cases = JSON.parse(readFileSync('tests/statistics_bindings/cases.json', 'utf8'));
for (const item of cases.quantiles) {
    const call = () => quantiles(Float64Array.from(item.values), Float64Array.from(item.probabilities));
    if (item.expected === null) assert.throws(call);
    else assert.deepEqual([...call()], item.expected);
}
for (const item of cases.correlations) {
    const call = () => pearson_correlation(Float64Array.from(item.left), Float64Array.from(item.right));
    if (item.expected === null) assert.throws(call);
    else assert.ok(Math.abs(call() - item.expected) <= 1e-14);
}
console.log('Wasm statistical vectors passed');
