import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import init, {Graph, DirectedGraph} from "../../target/web/abmseed.js";
await init({module_or_path: readFileSync("target/web/abmseed_bg.wasm")});
for (const item of JSON.parse(readFileSync("tests/graph_bindings/cases.json", "utf8"))) {
    const graph = item.directed ? new DirectedGraph() : new Graph();
    for (let i = 0; i < item.nodes; i++) graph.add_node();
    for (const [a, b] of item.edges) graph.add_edge(a, b);
    for (const node of item.remove) assert.equal(graph.remove_node(node), true);
    for (const [a, b, expected] of item.paths) {
        const path = graph.shortest_path(a, b);
        assert.deepEqual(path === undefined ? null : Array.from(path), expected);
    }
    const result = item.directed ? graph.weakly_connected_components() : graph.connected_components();
    assert.deepEqual(JSON.parse(result), item.components);
    graph.free();
}
console.log("WebAssembly graph vectors passed");
