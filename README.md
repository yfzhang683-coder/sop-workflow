# SATO — SOPs through AI To Orders

A scheduling harness that turns reviewed SOP nodes into batch-specific work orders. The repository is organized into a **reproduction core** (everything the paper's quantitative results depend on) and a **prototype** area (earlier engineering artifacts the paper does not use).

## Reproduction core

| Path | Purpose |
|---|---|
| `paper/` | Rebuilds Figures 2–4, Figure S1, Table 1 and Tables S1–S3 from archived inputs. See [paper/README.md](paper/README.md). |
| `benchmark/setup_harness/` | Reviewed node registry, recorded model selections, offline replay harness and the Figure 4 plotter. See [benchmark/setup_harness/README.md](benchmark/setup_harness/README.md). |
| `scheduler/` | Single-worker scheduler and collection-clock generator used by the reproduction scripts, plus unit tests. |

## Reproduce the paper (offline, no credentials)

Requires Python 3.10+ and Poppler `pdftoppm` on PATH:

    python -m pip install -r benchmark/setup_harness/requirements-plot.txt
    python paper/split_example.py "Inspect the shipping carton and label it."
    python paper/reproduce.py
    python benchmark/setup_harness/test_replay.py
    python -m unittest scheduler.test_single_worker

`python paper/reproduce.py` checks 14 archived tables and prints "All publication data checks passed." The current reproduction release is revision `21a9e6a` (the original scheduling release was `423461d`).

## Prototype area (`prototype/`)

Kept for reference only; the paper does not use these.

| Path | What it is |
|---|---|
| `prototype/collector/` | Mobile timing-collection service (SQLite + HTTP) used for operator review. |
| `prototype/scheduler-js/` | Multi-worker, resource-constrained minute scheduler prototype (Node.js). |
| `prototype/viewer/` | Workflow node canvas for inspecting typed node JSON. |
| `prototype/presentation/` | Standalone HTML slides showing an accepted project case (not part of the eleven-batch study). |
| `prototype/benchmark-scheduling/` | Independent cross-model planning benchmark (single-lane abstraction). |
| `prototype/docs/`, `prototype/examples/` | Node-specification draft and example workflow JSON. |
