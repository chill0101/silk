param([string]$Bindgen = 'wasm-bindgen')
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
$env:CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS = '--cfg getrandom_backend="wasm_js"'
$env:CARGO_PROFILE_RELEASE_OPT_LEVEL = 's'
$target = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { 'rust/target' }
cargo build --locked --release --target wasm32-unknown-unknown --lib --manifest-path rust/Cargo.toml
if ($LASTEXITCODE) { throw 'WASM build failed' }
& $Bindgen "$target/wasm32-unknown-unknown/release/silk_engine.wasm" --out-name silu --target web --out-dir web/dist/wasm
if ($LASTEXITCODE) { throw 'wasm-bindgen failed' }
Set-Location web
npm ci --ignore-scripts --no-fund --no-audit
if ($LASTEXITCODE) { throw 'npm ci failed' }
npm run build
if ($LASTEXITCODE) { throw 'TypeScript build failed' }
} finally {
 Pop-Location
}
