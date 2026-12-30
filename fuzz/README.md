# Fuzzing

`fuzz_parsers.py` is an [Atheris](https://github.com/google/atheris) fuzz target
for the pure URL normalizer, report filename slugger and page-validation
helpers. It does not touch the network or write files.

- Run in CI: the `.github/workflows/fuzz.yml` workflow installs hash-pinned
  dependencies and smoke-fuzzes for 60 seconds on every relevant push/PR.
- Run locally on Linux:

  ```sh
  python -m pip install --require-hashes -r requirements/requirements-fuzz.txt
  python fuzz/fuzz_parsers.py -max_total_time=60 -print_final_stats=1
  ```

- ClusterFuzzLite configuration lives in `.clusterfuzzlite/` (`Dockerfile` and
  `build.sh`).
