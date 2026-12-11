# SATO: A Scheduling Harness for Turning SOPs into Single-Worker Work Orders

Yanfei Zhang<sup>†</sup>, Tong Zhu<sup>†</sup>, Changhui Lv, Zehua Lu, Jiaqi Shen<sup>*</sup>, Yuming Lu<sup>*</sup>, Ze-Hua Guo<sup>*</sup>

<sup>†</sup> Equal contribution. <sup>*</sup> Corresponding authors.

**arXiv:2612.14434 · Preprint v1 · 9 December 2026**

[Preprint PDF](https://arxiv.org/pdf/2612.14434) · [Read online (HTML)](https://arxiv.org/html/2612.14434v1) · [Reproduce the figures](paper/README.md) · [Scheduling harness](benchmark/setup_harness/README.md)

Standard operating procedures describe individual processes, but do not by themselves determine how one worker should allocate setup tasks across batches and shifts. SATO takes reviewer-approved SOP nodes and requested batch counts, offers shift options with feasible continuations, and turns model selections into validated, batch-specific work orders.

![SATO workflow from SOP text and operator review through feasible shift selection to validated work orders](paper/artwork/Figure_1.png)

**Figure 1.** Reviewed SOP nodes and batch counts enter the SATO scheduling harness. The host filters shift options for feasibility, a language model selects an offered option, and the saved selections can be replayed to generate validated work orders.

## Case study

Figure 3 compares whole-batch scheduling with SATO for eleven solid-state fermentation setup batches. With an approved overnight pause after node 14 of workflow C, the same workload fits into five rather than six shifts under an eight-hour shift limit. The electricity comparison is a time-of-use scenario using an assumed continuous equipment load, not a measurement of energy savings.

![Whole-batch reference and SATO schedules for eleven setup batches, with scenario-based electricity costs](paper/artwork/Figure_3.png)

**Figure 3.** Whole-batch reference (a) and checkpoint-based SATO allocation (b), with estimated electricity costs over each schedule's calendar window (c).

## Reproduce the paper

From the repository root, use Python 3.10+ and Poppler `pdftoppm` on `PATH`:

```bash
python -m pip install -r benchmark/setup_harness/requirements-plot.txt
python paper/split_example.py "Inspect the shipping carton and label it."
python paper/reproduce.py
python benchmark/setup_harness/test_replay.py
python -m unittest scheduler.test_single_worker
```

The offline reproduction checks 14 archived tables and requires no API credentials. See [paper reproduction details](paper/README.md) and the [single-worker scheduling harness](benchmark/setup_harness/README.md).

## Repository

| Path | Contents |
|---|---|
| `paper/` | Figure and table reproduction scripts, archived inputs, and provenance documentation |
| `benchmark/setup_harness/` | Reviewed node registry, recorded model selections, offline replay harness, and Figure 4 plotter |
| `scheduler/` | Single-worker scheduler and collection-clock generator used by the reproduction scripts |

## Cite this work

Zhang, Y., Zhu, T., Lv, C., Lu, Z., Shen, J., Lu, Y., & Guo, Z.-H. (2026). *SATO: A Scheduling Harness for Turning SOPs into Single-Worker Work Orders*. arXiv:2612.14434. https://arxiv.org/abs/2612.14434

<details>
<summary>Earlier prototypes (not used in the paper)</summary>

| Path | Contents |
|---|---|
| `prototype/collector/` | Mobile timing-collection service (SQLite + HTTP) used for operator review |
| `prototype/scheduler-js/` | Multi-worker, resource-constrained minute scheduler prototype |
| `prototype/viewer/` | Workflow node canvas for inspecting typed node JSON |
| `prototype/presentation/` | Standalone slides showing a separate accepted project case |
| `prototype/benchmark-scheduling/` | Independent cross-model planning benchmark |
| `prototype/docs/`, `prototype/examples/` | Node-specification draft and example workflow JSON |

</details>
