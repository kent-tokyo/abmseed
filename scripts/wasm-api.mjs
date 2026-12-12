// Inspect the same generated module imported by the Node smoke test.
import * as wasm from "../target/web/abmseed.js";

const names = [];
for (const [name, value] of Object.entries(wasm)) {
    if (["default", "initSync"].includes(name) || name.startsWith("_")) continue;
    names.push(name);
    if (typeof value !== "function" || !/^[A-Z]/.test(name)) continue;
    for (const target of [value, value.prototype]) {
        for (const key of Object.getOwnPropertyNames(target)) {
            if (key.startsWith("_")) continue;
            if (target === value && ["name", "length", "prototype"].includes(key)) continue;
            if (target !== value && ["constructor", "free"].includes(key)) continue;
            names.push(name + "." + key);
        }
    }
}
console.log(JSON.stringify(names.sort()));
