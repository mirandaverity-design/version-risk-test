# Version Risk change test (v0.3)

This tool tests whether changing an AI model, or one of its settings, materially changes the scores and decisions of an AI-assisted investment screening system. It is the first component of the Version Risk controls framework: version logging, change detection, drift thresholds, reproducibility testing, source traceability, an audit/verification layer, a decision ladder, and revalidation records.

How it works:

1. A fixed set of inputs is frozen and hashed, so the same inputs are used before and after the change.
2. Each input is scored several times on the **baseline** configuration. This measures normal run-to-run noise.
3. Each input is scored several times on the **changed** configuration. Exactly one thing differs.
4. The tool classifies the change **GREEN / YELLOW / RED** using the Basel construction. The baseline's own disagreement rate p0 defines pure noise. The zone follows from the cumulative binomial probability of the observed number of disagreeing decisions: green below 95%, red at 99.99% or above. Two pre-registered materiality overrides apply on top (see `config/thresholds.json`).
5. The reviewer records an approve, approve-with-conditions, or reject-and-revalidate decision in the report.

Every call is logged with a UTC timestamp, the model version the API returned, and a hash of the raw output.

## Quick start: the venture due-diligence version test (Windows PowerShell)

This is one study run three times on the same 30 frozen company profiles, 3 runs each, 90 calls per run:
1. **Baseline:** `claude-sonnet-4-6`.
2. **Placebo:** the same model again. The approval test should come out GREEN; if it doesn't, the test raises false alarms.
3. **Candidate:** `claude-sonnet-5-5`, the version change.

ScopeIQ's March 2026 model, `claude-sonnet-4-20250514`, was retired on June 15, 2026, so it cannot be the baseline. Record that forced migration in the report.

```powershell
cd version-risk-test
git init; git add .; git commit -m "vrtest v0.3: tool, frozen inputs, rubric, studies"
python vrtest.py freeze
git add inputs; git commit -m "Freeze 30 company profiles"
git add config; git commit -m "Pre-register configurations, thresholds and allocation policy"   # no edits after this
$env:ANTHROPIC_API_KEY = "your key"

python vrtest.py run --config config\baseline.json --repeats 3
git add runs; git commit -m "Baseline run"
python vrtest.py run --config config\placebo.json --repeats 3
git add runs; git commit -m "Placebo run (same model)"
python vrtest.py run --config config\changed.json --repeats 3
git add runs; git commit -m "Candidate run (new model version)"

python vrtest.py analyze --baseline runs\baseline_<ts> --changed runs\placebo_<ts> --key studies\answer_keys\screening_key.json
python vrtest.py analyze --baseline runs\baseline_<ts> --changed runs\changed_<ts> --key studies\answer_keys\screening_key.json
git add results; git commit -m "Analysis: placebo and version change"
git remote add origin https://github.com/<you>/version-risk-test.git; git push -u origin main
```

**What the analysis reports:**
- **The problem.** Baseline noise; disagreement after the change; excess disagreement over noise, with a 95% confidence interval clustered by company; two-step reversals; flips between investable and non-investable decisions; ranking change (Spearman correlation, rank shift, top-quintile overlap).
- **The solution.** The approval zone for the placebo, which should be green, and for the real change.
- **Financial materiality.** Decision exposure: the capital that would be allocated differently under the two versions, using the pre-registered seed-fund policy in `config/thresholds.json` ($500K for PROCEED, $250K for LEAN). This is allocation exposure, not realised loss.
- **Better or worse.** The answer key in `studies/answer_keys/` records which profiles were designed as strong, borderline, weak, or containing a planted contradiction. It is never shown to the model. The analysis checks whether each version caught the planted contradictions and ranked the tiers sensibly.

Send both `summary.json` files and both `results.csv` files.

**About the inputs and prompts.** All inputs are fictional and were written to span good to poor risks, with deliberate contradictions. A version test measures whether the model changes its answers, not whether it is right, so synthetic inputs are valid and raise no confidentiality issues. `prompts/scoring_prompt.txt` is a condensed single-call version of the ScopeIQ rubric and does not reproduce the proprietary multi-agent prompts. An optional insurance underwriting set (`inputs_underwriting/`, `config/underwriting/`) is included for future work. It is not part of the current study.

**Supporting studies in `studies/`.**
- `ml_retrain/`: the in-house model update tests reported in the paper (Dow Jones constituents, XGBoost, six annual retrains).
- `model_lifespans/`: release, deprecation and retirement dates for 52 pinned model versions, taken from vendor documentation, with the summary statistics.

## Requirements
Python 3.9+, no extra packages. A Gemini API key (Google AI Studio) if you use the `gemini` adapter.

## Steps

```bash
# 0. One-time setup: create a new GitHub repo and push this folder
git init && git add . && git commit -m "Version Risk change test v0.1: tool and method"

# 1. Inputs: put 10-15 shareable company profiles in inputs/ (one .txt per company), delete the samples
python vrtest.py freeze
git add inputs && git commit -m "Freeze test inputs"

# 2. Paste the production ScopeIQ v6 scoring prompt into prompts/scoring_prompt.txt
#    Fill in config/baseline.json and config/changed.json (only ONE setting should differ, ideally the model)
#    Set thresholds in config/thresholds.json
git add prompts config && git commit -m "Pre-register configurations and thresholds"

# 3. Baseline run
export GEMINI_API_KEY="your key"        # Windows PowerShell: $env:GEMINI_API_KEY="your key"
python vrtest.py run --config config/baseline.json --repeats 3
git add runs && git commit -m "Baseline run"

# 4. Changed run
python vrtest.py run --config config/changed.json --repeats 3
git add runs && git commit -m "Changed run"

# 5. Analysis -> results/<...>/summary.json, results.csv, report_draft.md
python vrtest.py analyze --baseline runs/baseline_<timestamp> --changed runs/changed_<timestamp>
git add results && git commit -m "Analysis"
```

Then complete the bracketed parts of `report_draft.md` (purpose, flagged cases, review decision), sign and date it, and export it to PDF. The commit timestamps are the dated evidence that each step happened in this order.

## Dry run without an API key
```bash
python vrtest.py freeze
python vrtest.py run --config config/dryrun/baseline.json
python vrtest.py run --config config/dryrun/changed.json
python vrtest.py analyze --baseline runs/dryrun-baseline_<ts> --changed runs/dryrun-changed_<ts>
```
The mock adapter produces fake scores and is only for checking the pipeline. Delete `runs/`, `results/` and `inputs/manifest.json` afterwards, and never report mock results.

## Using ScopeIQ's own endpoint instead
Set `"adapter": "http"` and `"endpoint_url"` in the configs. Your endpoint must accept `{"input", "model", "settings", "prompt_version"}` and return JSON with `overall_score`, `decision` and `agent_scores` (plus `model_version` if available). This tests the production pipeline itself, which is stronger evidence than calling the model directly.

## Honest-use rules
- Do not edit inputs, prompts, configs or thresholds after you have seen results. The hash checks and commit history make any change visible.
- Report failed calls; do not rerun selectively.
- Describe the tool as v0.1, started in December 2026.
