# Cross-model scheduling benchmark

The four cases use anonymized segment spans and active labor totals aggregated from reviewed workflow units. The benchmark tests a single-lane planning abstraction. It does not model incubation release times, parallel equipment or physical execution.

Run the deterministic reference and validator with Python 3.10 or later.

    python benchmark/benchmark.py benchmark/cases.json --out reference.json

For a provider run, keep API credentials in a configuration file outside the repository and supply it using --config. The file expects a top-level llm object with base_url and either api_key or api_key_env. Pass the provider model IDs after --models and direct outputs to a separate file. All provider models receive the same AGENT.md and case JSON, without access to the reference search.

The GPT-assisted exact-search reference is set to 100. An equal objective tuple or correct infeasibility classification earns 100. Invalid, incomplete, failed or timed-out responses earn 0. Other valid responses lose 20 points for omitting a BASE when the reference uses all three, one point per additional 3 minutes of target deviation, and one point per additional shift. The minimum score for a valid result is 1. A single call per model and case is exploratory. This measures instruction-following against a tool-assisted reference, not a controlled estimate of model capability.
