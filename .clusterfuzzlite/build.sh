#!/bin/bash -eu
# ClusterFuzzLite build script for the Ominis-OSINT Atheris fuzz target.
# Dependencies are hash-pinned in install/requirements-fuzz.txt.

python3 -m pip install --require-hashes -r install/requirements-fuzz.txt
compile_python_fuzzer fuzz/fuzz_parsers.py
