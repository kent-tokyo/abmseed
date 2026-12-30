#!/bin/sh
set -eu
for mode in web demo; do
    set --
    if [ "$mode" = demo ]; then set -- --features demo; fi
    cargo build -p abmseed-wasm --target wasm32-unknown-unknown --release --locked "$@"
    wasm-bindgen --target web --out-dir "target/$mode" --out-name abmseed \
      target/wasm32-unknown-unknown/release/abmseed_wasm.wasm
done
cargo build -p abmseed-housing-wasm --target wasm32-unknown-unknown --release --locked
wasm-bindgen --target web --out-dir target/demo/housing --out-name housing \
  target/wasm32-unknown-unknown/release/abmseed_housing_wasm.wasm
cp crates/abmseed-wasm/package.json crates/abmseed-wasm/README.md LICENSE-MIT LICENSE-APACHE target/web/
cp crates/abmseed-wasm/index.html target/demo/
mkdir -p target/demo/gallery
cp crates/abmseed-wasm/gallery.html target/demo/gallery/index.html
cp crates/abmseed-housing-wasm/index.html target/demo/housing/
cp site/llms.txt site/????????????????????????????????.txt target/demo/

# Use the same generated ES module inline so that file:// needs no server.
# Arguments: page directory, module name, JavaScript run after initSync.
bundle() {
    sed '/<script type="module">/,$d' "$1/index.html"
    echo '<script type="module">'
    cat "$1/$2.js"
    printf 'initSync({module:Uint8Array.from(atob("'
    base64 <"$1/${2}_bg.wasm" | tr -d '\n\r'
    printf '"), c=>c.charCodeAt(0))}); %s\n' "$3"
    echo '</script></html>'
}
bundle target/demo abmseed 'mount();' >target/abmseed-demo.html
bundle target/demo/housing housing \
  'housingApp({default_settings, simulate_json});' >target/abmseed-housing-demo.html
