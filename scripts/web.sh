#!/bin/sh
set -eu
for mode in web demo; do
    set --
    if [ "$mode" = demo ]; then set -- --features demo; fi
    cargo build -p abmseed-wasm --target wasm32-unknown-unknown --release --locked "$@"
    wasm-bindgen --target web --out-dir "target/$mode" --out-name abmseed \
      target/wasm32-unknown-unknown/release/abmseed_wasm.wasm
done
cp crates/abmseed-wasm/package.json LICENSE-MIT LICENSE-APACHE target/web/
cp crates/abmseed-wasm/index.html target/demo/
# Use the same generated ES module inline so that file:// needs no server.
{
    sed '/<script type="module">/,$d' target/demo/index.html
    echo '<script type="module">'
    cat target/demo/abmseed.js
    printf 'initSync({module:Uint8Array.from(atob("'
    base64 <target/demo/abmseed_bg.wasm | tr -d '\n\r'
    echo '"), c=>c.charCodeAt(0))}); mount();'
    echo '</script></html>'
} >target/abmseed-demo.html
