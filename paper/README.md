# SATO paper reproduction

From the repository root with Python 3.10+, install the plotting dependencies and put Poppler pdftoppm on PATH. Arial reproduces the manuscript typography. Run with assertions enabled.

    python -m pip install -r benchmark/setup_harness/requirements-plot.txt
    python paper/split_example.py "Inspect the shipping carton and label it."
    python paper/reproduce.py
    python benchmark/setup_harness/test_replay.py

Results go to paper/results. The build is offline and uses no credentials. The five PNGs in artwork are the approved manuscript layouts. Regenerated plots show the computed data. Typography and placement can differ from the edited layouts. The current reproduction release is revision 21a9e6a (the original scheduling release was 423461d). For new API selections see [the harness](../benchmark/setup_harness/README.md).

## Panel-by-panel provenance

| Item | Input and calculation | Evidence |
|---|---|---|
| Fig. 1 | ImageGen schematic of the reviewed pipeline | Artwork only. No quantitative data. |
| Fig. 2a | Human-edited illustration of task 1004, line 61. Original ID BASE-01 denotes A. | Registry and ports verify units 4 and 8, shared object 100047, methods 4 and 5 and the data link. The build embeds the approved panel. |
| Fig. 2b–e | Registry timings, method IDs, external bindings, upstream links within setup and declared outputs from inputs/ports.json | figure2.csv and intersections.csv. Counts refer to positions, and intersections to distinct operation classes. |
| Fig. 3a,b and Table 1 | search.py enumerates whole and split patterns with an 8 h limit, then checks node sequences. The published one-B workload search ranks feasible mixes by labor. | base02_once/, setup_work_orders.csv, collection_clocks.csv and table1.csv |
| Fig. 3c and Table S1 | inputs/power.json and tariff.py, priced by calendar minute until each last setup | table_s1.csv and electricity.csv, including peak/flat/valley kWh and CNY. Continuous rated load and December scenario rates are assumptions. The clock starts on the first working Monday of the modeled month. |
| Fig. 4a and version counts | inputs/versions.json contains archived change flags, task IDs, setup boundaries and source IDs. The child count is the sum of flags. The parent count equals parent length minus retained child positions. | versions.csv. The original flag assignment algorithm is unavailable. Recounting these annotations does not establish historical descent. |
| Fig. 4b–e | decisions.json, selections.csv, registry.csv, run.py and plot.py. Each selection is validated against the feasible menu. The Fig. 3b daily labor series is independently checked. | Three node tables, plan files, collection tables and daily_labor.csv. Replay uses recorded selections. New calls can differ. |
| Fig. S1 | merge.py applies the assumed multiplier to matching assignments with the shift plan held fixed | merge_trial/work_orders.csv, comparison.csv and collection_clocks.csv. Modeled savings are 0, 20 and 38.5 min. |

## Scope and source versions

The harness reads reviewed nodes. split_example.py illustrates clause splitting, pronoun resolution, typed state transitions and links to source character spans in a deliberately limited packaging grammar. Unsupported sentences fail explicitly. Timing and checkpoint fields remain null for review. The example was added after the case study. The original LLM-assisted decomposition has no replayable extraction trace or independent accuracy evaluation.

The historical A v1.1 comparison contains 173 positions. The later timing export contains 177. The four additional records belong to task 2010, outside both setup ranges. The comparison uses archived flags and the setup count uses the timing export. Both task-ID sequences are supplied for verification.

The input snapshots expose the fields needed for the calculations. Source export checksums are in inputs/source_hashes.json. Original workplace documents, private API responses and worker identities are outside the release. Model feasibility comes from the host search. Figure 4 uses a 9 h maximum per shift and Figure 3 uses 8 h.
The build compares 14 reconstructed tables with canonical row hashes from the original CSV exports in inputs/result_hashes.json. Electricity values are rounded to five decimal places for this comparison.

[December tariff periods and itemized SATO electricity costs (Tables S2 and S3)](tariff_tables.md). The build writes tariff_breakdown.csv for both plans and verifies each total. The public node registry includes equipment_min. Reproduction verifies the maximum of labor and equipment time for every row.
