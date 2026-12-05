# Pulse Opportunities Engine v0.1.0

An additive extension for `mvanhorn/last30days-skill` commit `f9dadcaf1797cf5ed38f2c1eb50841f37c2d46c7` (upstream skill 4.9.0, standard agent JSON 1.4). It does not replace or modify the upstream engine, source adapters, setup or existing tests. The archive contains added files, not a complete fork or vendor copy of upstream. The extension uses the Python standard library only; the upstream engine must be installed/configured for live retrieval.

## Goal
Prioritize **what people are talking about**, sample momentum, opportunities and actionable work. This is not a truth-verification engine. It never claims engagement proves a fact, but does not exclude discussion because the claim is unverified.

## Install
Create a GitHub fork at https://github.com/mvanhorn/last30days-skill/fork, then clone it, or use an existing local checkout. For a reproducible comparison, start from the upstream commit above. Extract this ZIP into the checkout root (all paths are additive). Run the tests before committing.

```sh
python3 -m unittest discover -s tests -p test_pulse_opportunities.py -v
# stage the added files on your fork, not the upstream owner's repo:
git add skills/last30days/scripts/pulse_opportunities.py tests/test_pulse_opportunities.py docs/PULSE_OPPORTUNITIES.md docs/PULSE_AGENT_PROMPT.md docs/PULSE_TEST_RESULTS.txt
git commit -m "Add conversation pulse, opportunity and action analysis engine"
git push
```

## Run a real investigation
Set up upstream using its own instructions first. Use the most recent **completed UTC day** as `--as-of` to avoid incomplete-day bias. The example below is a command, not an assertion of a completed live investigation. `--sources` is optional; specify the same explicit list across periods for a stable retrieval configuration. Use upstream-supported source names and configure credentials as appropriate. `--auto-resolve` lets upstream plan without the host's web-search handoff. The upstream provider can still have source access limitations.

```sh
python3 skills/last30days/scripts/pulse_opportunities.py run \
  'AI coding agents' --as-of 2026-12-04 --days 30 --depth deep \
  --output pulse.json --markdown pulse.md --save-inputs pulse-inputs
```

The wrapper makes two real upstream CLI calls with matching depth and source flags, date endpoints 2026-12-04 and 2026-11-04, and upstream `--days 29` (30 inclusive UTC calendar dates). It rejects nonzero subprocess exits and invalid or incompatible JSON. It does not use `--mock`. `--timeout` defaults to 600 seconds per upstream process, not a global SLA. Source auth, data coverage, time-window support and possible provider costs depend on upstream. The optional `--save-inputs` directory must not exist; it preserves both original JSON inputs and a window manifest. Do not share sensitive research inputs.

## Analyze existing real agent JSON without API calls

```sh
python3 skills/last30days/scripts/pulse_opportunities.py analyze \
  --current pulse-inputs/current.json --previous pulse-inputs/previous.json \
  --as-of 2026-12-04 --days 30 --output pulse-reanalysis.json --markdown pulse-reanalysis.md
```

Supply standard single-topic schema 1.4 exports with matching `query`, `window_days=29` and the specified date windows. The standard export does not include exact window endpoints; dates supplied to the analyzer are operator assertions. The analyzer checks dated rows against those windows and rejects incompatible contracts.

## Output contract
- `source_comparison`: retrieved counts for each source and both status values. A source is comparable only if both status values are clean and consistent with the eligible rows.
- `total_comparable_change`: count change over the same eligible sources; null if no common source. New observations from a zero baseline have no percentage. Minimum sample 3 by default.
- `current_themes`, `theme_changes`: clusters ranked by observed result count; cross-window matching requires exact normalized titles. A changed upstream label may look new; do not call it a global trend.
- `popular_by_source`: top results using a single native metric chosen per source by metric coverage then priority. No cross-platform totals; missing metrics are recorded separately. Current counters may be cumulative rather than window-local.
- `category_signals`: multilingual lexical matches on title/summary. Categories overlap; counts must not be added together. Matching a term alone does not establish buying intent or sentiment.
- `opportunities`: opportunities grouped by theme and category, ordered first by observed post count, then heuristic score. The score is `10*ln(1+posts) + 2*source_count + capped_positive_momentum` (0–5). No calibration or probability claim. Unclustered signals have no cross-window theme comparison.
- `task`: proposed action, owner role, focus, excerpt, deliverable, acceptance criteria, KPI, and evidence URLs. No execution or publication occurs. Excerpts are upstream titles/summaries, not necessarily original verbatim user quotations.
- `rejected`, `limitations`: audit counts and explicit coverage/measurement caveats.

## Scope / known limits
This v0.1.0 is a working analysis layer over upstream ranked results. It does not measure platform-wide volume, unique authors, time-series velocity of cumulative engagement, market size, actual revenue or true conversion. It is not an independent live crawler, autonomous scheduler, embedding-based multilingual classifier, global discovery replacement, or self-learning system. Exact theme titles and six-language dictionaries are intentionally conservative baselines. Full upstream live tests, all-provider coverage, quality benchmarks, Windows compatibility and real fork publication were not verified in the delivery environment. No platform-wide traffic or performance figures are claimed.

Upstream source: https://github.com/mvanhorn/last30days-skill/blob/f9dadcaf1797cf5ed38f2c1eb50841f37c2d46c7/docs/reference/json-export.md
