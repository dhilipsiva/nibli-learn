set shell := ["bash", "-euo", "pipefail", "-c"]

default:
    @just --list

fmt-check:
    cargo fmt --all -- --check

clippy:
    cargo clippy --locked --workspace --all-targets -- -D warnings

test:
    cargo test --locked --workspace --lib
    cargo test --locked -p nibli-learn-app --bins
    cargo test --locked -p nibli-learn-worker --test curriculum --test references

check-web:
    cargo check --locked --workspace --target wasm32-unknown-unknown

check-content:
    python3 scripts/check_content.py
    python3 scripts/test_studio_review.py

check-labs:
    cargo fmt --manifest-path labs/native/Cargo.toml -- --check
    CARGO_TARGET_DIR=target/learning-labs cargo clippy --locked --manifest-path labs/native/Cargo.toml --all-targets -- -D warnings
    python3 scripts/check_native_labs.py

dependencies:
    npm ci --ignore-scripts

build:
    bash scripts/build.sh

check-bundle:
    python3 scripts/check_bundle.py dist/nibli-learn

test-browser:
    npm run test:browser

test-platform:
    npm exec -- playwright test --config tests/platform.config.mjs

ci-native: fmt-check clippy test check-web check-content check-labs

ci-web: build check-bundle test-browser test-platform

ci: ci-native ci-web

serve PORT="8080":
    python3 -m http.server {{PORT}} --bind 127.0.0.1 --directory dist
