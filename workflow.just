set positional-arguments
set shell := ["bash", "-euo", "pipefail", "-c"]

default:
    @just --justfile workflow.just --list

# Run a recipe from the project's Justfile in its development shell.
task recipe *args:
    #!/usr/bin/env bash
    set -euo pipefail
    case "$1" in
        test-browser|test-platform|ci|ci-web)
            if [[ ! -d node_modules ]]; then
                nix develop --command just dependencies
            fi
            ;;
    esac
    case "$1" in
        check-bundle|test-browser|test-platform|serve)
            if [[ ! -f dist/nibli-learn/index.html ]]; then
                nix develop --command just build
            fi
            ;;
    esac
    exec nix develop --command just --justfile Justfile -- "$@"

build: (task "build")

test: (task "test")

check-content: (task "check-content")

test-browser: (task "test-browser")

ci: (task "ci")

ci-native: (task "ci-native")

ci-web: (task "ci-web")

# Serve the built site on loopback.
serve port="8080": (task "serve" port)
