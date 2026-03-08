#!/usr/bin/env bash
# Run all EasyKaraoke tests.

set -e
cd "$(dirname "$0")"
python -m pytest tests/ -v "$@"
