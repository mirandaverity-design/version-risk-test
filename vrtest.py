#!/usr/bin/env python3
"""
vrtest - Version Risk change test (v0.1)

Runs a fixed set of inputs through an AI scoring model under two configurations
(baseline and changed), measures normal run-to-run noise, and classifies the
effect of the change as GREEN / YELLOW / RED against thresholds that were
committed before the test.

Commands
  python vrtest.py freeze                      hash every file in inputs/ -> inputs/manifest.json
  python vrtest.py run --config config/baseline.json [--repeats 3]
  python vrtest.py analyze --baseline runs/<baseline_run> --changed runs/<changed_run>

No third-party packages required (Python 3.9+).
"""
import argparse, hashlib, json, os, random, statistics, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUTS = ROOT / "inputs"
DEFAULT_LADDER = ["DECLINE", "REVIEW", "LEAN", "PROCEED"]
RUNS = ROOT / "runs"
LADDER = ["DECLINE", "REVIEW", "LEAN", "PROCEED"]  # ordered worst -> best


def binom_cdf(x, n, p):
    from math import lgamma, log, exp
    if p <= 0: return 1.0
    if p >= 1: return 1.0 if x >= n else 0.0
    lp, lq = log(p), log(1 - p)
    return min(1.0, sum(exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1) + k * lp + (n - k) * lq) for k in range(0, x + 1)))


def binomial_zone(x, n, p0, green_cut=0.95, red_cut=0.9999):
    """Basel-style zone: cumulative probability of observing <= x flips if the change were pure noise."""
    c = binom_cdf(x, n, p0)
    zone = "GREEN" if c < green_cut else ("YELLOW" if c < red_cut else "RED")
    g = max([k for k in range(n + 1) if binom_cdf(k, n, p0) < green_cut], default=-1)
    r = min([k for k in range(n + 1) if binom_cdf(k, n, p0) >= red_cut], default=n + 1)
    return zone, c, g, r


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def write_json(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- freeze
def cmd_freeze(args):
    global INPUTS
    if getattr(args, "inputs", None): INPUTS = ROOT / args.inputs
    files = sorted(p for p in INPUTS.iterdir() if p.is_file() and p.name != "manifest.json")
    if not files:
        sys.exit("No input files in inputs/. Add one .txt or .json file per company profile.")
    manifest = {"frozen_at_utc": utc_now(),
                "inputs": [{"id": p.stem, "file": p.name, "sha256": sha256_bytes(p.read_bytes())} for p in files]}
    write_json(INPUTS / "manifest.json", manifest)
    print(f"Froze {len(files)} inputs -> {INPUTS.name}/manifest.json. Commit this file now.")


def check_manifest():
    mpath = INPUTS / "manifest.json"
    if not mpath.exists():
        sys.exit("inputs/manifest.json missing. Run: python vrtest.py freeze")
    m = load_json(mpath)
    for item in m["inputs"]:
        actual = sha256_bytes((INPUTS / item["file"]).read_bytes())
        if actual != item["sha256"]:
            sys.exit(f"Input {item['file']} changed since freeze (hash mismatch). Inputs must stay fixed.")
    return m


# ---------------------------------------------------------------- adapters
def call_gemini(cfg, prompt_text):
    key = os.environ.get(cfg.get("api_key_env", "GEMINI_API_KEY"))
    if not key:
        sys.exit(f"Set the environment variable {cfg.get('api_key_env', 'GEMINI_API_KEY')} with your API key.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent"
    gen = {"temperature": cfg.get("temperature", 0), "responseMimeType": "application/json"}
    for src, dst in (("top_p", "topP"), ("seed", "seed"), ("max_output_tokens", "maxOutputTokens")):
        if cfg.get(src) is not None:
            gen[dst] = cfg[src]
    body = {"contents": [{"role": "user", "parts": [{"text": prompt_text}]}], "generationConfig": gen}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=180) as r:
        resp = json.loads(r.read())
    text = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"])
    return text, resp.get("modelVersion", ""), body


def call_anthropic(cfg, prompt_text):
    key = os.environ.get(cfg.get("api_key_env", "ANTHROPIC_API_KEY"))
    if not key:
        sys.exit(f"Set the environment variable {cfg.get('api_key_env', 'ANTHROPIC_API_KEY')} with your API key.")
    body = {"model": cfg["model"], "max_tokens": cfg.get("max_output_tokens", 1024),
            "messages": [{"role": "user", "content": prompt_text}]}
    if cfg.get("temperature", 0) is not None:
        body["temperature"] = cfg.get("temperature", 0)
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-api-key": key,
                                          "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=180) as r:
        resp = json.loads(r.read())
    text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    return text, resp.get("model", ""), body


def call_http(cfg, prompt_text, input_text):
    """Calls your own scoring endpoint (e.g. a ScopeIQ Supabase function).
    The endpoint must accept {"input": ..., "model": ..., "settings": {...}} and
    return JSON containing overall_score, decision, agent_scores (optionally model_version)."""
    headers = {"Content-Type": "application/json"}
    tok = os.environ.get(cfg.get("auth_env", "SCOPEIQ_TOKEN"))
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    body = {"input": input_text, "model": cfg["model"],
            "settings": {k: cfg.get(k) for k in ("temperature", "top_p", "seed", "max_output_tokens")},
            "prompt_version": cfg.get("prompt_version")}
    req = urllib.request.Request(cfg["endpoint_url"], data=json.dumps(body).encode(), method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=180) as r:
        raw = r.read().decode()
    try:
        mv = json.loads(raw).get("model_version", "")
    except Exception:
        mv = ""
    return raw, mv, body


def call_mock(cfg, prompt_text, input_id):
    """Offline dry run: fake but stable scores so you can test the pipeline without an API key."""
    rng = random.Random(f"{input_id}-{cfg['model']}-{time.time_ns() % 7}")
    base = (int(sha256_bytes(input_id.encode())[:4], 16) % 60) + 25
    shift = cfg.get("mock_shift", 0)
    score = max(0, min(100, base + shift + rng.uniform(-2, 2)))
    decision = LADDER[3] if score >= 75 else LADDER[2] if score >= 60 else LADDER[1] if score >= 45 else LADDER[0]
    out = {"overall_score": round(score, 1), "decision": decision,
           "agent_scores": {"team": round(score + rng.uniform(-5, 5), 1), "market": round(score + rng.uniform(-5, 5), 1)}}
    return json.dumps(out), f"mock-{cfg['model']}", {"mock": True}


def parse_output(text):
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    t = t[t.find("{"): t.rfind("}") + 1]
    obj = json.loads(t)
    score = float(obj["overall_score"])
    decision = str(obj["decision"]).upper().strip()
    if decision not in LADDER:
        raise ValueError(f"decision '{decision}' not in {LADDER}")
    flag = obj.get("high_severity_contradiction", obj.get("contradiction_found"))
    return {"overall_score": score, "decision": decision, "agent_scores": obj.get("agent_scores", {}),
            "contradiction_flag": (bool(flag) if flag is not None else None)}


# ---------------------------------------------------------------- run
def cmd_run(args):
    global INPUTS, LADDER
    cfg = load_json(args.config)
    INPUTS = ROOT / cfg.get("inputs_dir", "inputs")
    LADDER = cfg.get("ladder", DEFAULT_LADDER)
    manifest = check_manifest()
    prompt_tpl = (ROOT / cfg["prompt_file"]).read_text(encoding="utf-8") if cfg.get("prompt_file") else "{input}"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = RUNS / f"{cfg['label']}_{stamp}"
    out_dir.mkdir(parents=True)
    meta = {"label": cfg["label"], "started_utc": utc_now(), "config": cfg,
            "config_sha256": sha256_bytes(Path(args.config).read_bytes()),
            "prompt_sha256": sha256_bytes(prompt_tpl.encode()), "repeats": args.repeats,
            "inputs_manifest": manifest}
    rows = []
    for rep in range(1, args.repeats + 1):
        for item in manifest["inputs"]:
            input_text = (INPUTS / item["file"]).read_text(encoding="utf-8")
            prompt = prompt_tpl.replace("{input}", input_text)
            t0 = time.time()
            rec = {"input_id": item["id"], "repeat": rep, "requested_model": cfg["model"], "called_utc": utc_now()}
            try:
                if cfg["adapter"] == "gemini":
                    raw, mv, _ = call_gemini(cfg, prompt)
                elif cfg["adapter"] == "anthropic":
                    raw, mv, _ = call_anthropic(cfg, prompt)
                elif cfg["adapter"] == "http":
                    raw, mv, _ = call_http(cfg, prompt, input_text)
                elif cfg["adapter"] == "mock":
                    raw, mv, _ = call_mock(cfg, prompt, item["id"])
                else:
                    sys.exit(f"Unknown adapter {cfg['adapter']}")
                rec.update({"returned_model_version": mv, "raw_output": raw, "output_sha256": sha256_bytes(raw.encode())})
                rec.update(parse_output(raw))
                rec["ok"] = True
            except (urllib.error.URLError, ValueError, KeyError, IndexError, json.JSONDecodeError, TimeoutError) as e:
                rec.update({"ok": False, "error": repr(e)[:500]})
            rec["latency_s"] = round(time.time() - t0, 2)
            rows.append(rec)
            status = f"{rec.get('overall_score', 'ERR')} {rec.get('decision', '')}" if rec["ok"] else rec["error"][:80]
            print(f"[{cfg['label']}] rep {rep} {item['id']}: {status}")
            if cfg.get("sleep_s"):
                time.sleep(cfg["sleep_s"])
    meta["finished_utc"] = utc_now()
    write_json(out_dir / "run_meta.json", meta)
    with open(out_dir / "outputs.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    bad = sum(not r["ok"] for r in rows)
    print(f"\nSaved {len(rows)} calls ({bad} failed) -> {out_dir.relative_to(ROOT)}")


# ---------------------------------------------------------------- analyze
def load_run(d):
    d = Path(d)
    meta = load_json(d / "run_meta.json")
    rows = [json.loads(l) for l in open(d / "outputs.jsonl", encoding="utf-8")]
    return meta, [r for r in rows if r.get("ok")], rows


def modal(xs):
    counts = {x: xs.count(x) for x in set(xs)}
    best = max(counts.values())
    # tie -> the more cautious (worse) decision, so ties never hide risk
    return min((x for x in counts if counts[x] == best), key=LADDER.index)


def summarize(rows):
    by = {}
    for r in rows:
        by.setdefault(r["input_id"], []).append(r)
    out = {}
    for k, rs in by.items():
        s = [r["overall_score"] for r in rs]
        out[k] = {"scores": s, "mean": statistics.mean(s), "range": max(s) - min(s),
                  "decisions": [r["decision"] for r in rs], "modal": modal([r["decision"] for r in rs]),
                  "hashes": {r["output_sha256"] for r in rs},
                  "versions": sorted({r.get("returned_model_version", "") for r in rs})}
    return out


def cmd_analyze(args):
    global LADDER
    th = load_json(ROOT / "config" / "thresholds.json")
    bmeta, b_ok, b_all = load_run(args.baseline)
    LADDER = bmeta["config"].get("ladder", DEFAULT_LADDER)
    cmeta, c_ok, c_all = load_run(args.changed)
    if bmeta["inputs_manifest"]["inputs"] != cmeta["inputs_manifest"]["inputs"]:
        sys.exit("Baseline and changed runs used different inputs. The test requires identical inputs.")
    B, C = summarize(b_ok), summarize(c_ok)
    ids = [i["id"] for i in bmeta["inputs_manifest"]["inputs"]]

    noise_ranges = sorted(B[i]["range"] for i in ids if i in B)
    pct = th.get("noise_percentile", 95) / 100
    noise_band = noise_ranges[min(len(noise_ranges) - 1, int(round(pct * (len(noise_ranges) - 1))))] if noise_ranges else 0.0
    trigger = max(noise_band * th.get("noise_multiplier", 1.0), th.get("min_score_delta", 0))
    b_flips = sum(len(set(B[i]["decisions"])) > 1 for i in ids if i in B)

    results = []
    for i in ids:
        if i not in B or i not in C:
            results.append({"input_id": i, "status": "MISSING"})
            continue
        delta = C[i]["mean"] - B[i]["mean"]
        flip = B[i]["modal"] != C[i]["modal"]
        steps = LADDER.index(C[i]["modal"]) - LADDER.index(B[i]["modal"])
        exceeds = abs(delta) > trigger
        results.append({"input_id": i, "baseline_mean": round(B[i]["mean"], 2), "changed_mean": round(C[i]["mean"], 2),
                        "delta": round(delta, 2), "baseline_range": round(B[i]["range"], 2),
                        "baseline_decision": B[i]["modal"], "changed_decision": C[i]["modal"],
                        "decision_flip": flip, "ladder_steps": steps, "exceeds_noise": exceeds,
                        "identical_outputs": B[i]["hashes"] == C[i]["hashes"],
                        "flagged": flip or exceeds})

    valid = [r for r in results if r.get("status") != "MISSING"]
    n = len(valid)
    flips = sum(r["decision_flip"] for r in valid)
    exceed = sum(r["exceeds_noise"] for r in valid)
    multi_step = sum(abs(r["ladder_steps"]) >= 2 for r in valid)
    mean_abs = statistics.mean(abs(r["delta"]) for r in valid) if valid else 0
    exceed_share = exceed / n if n else 0

    # Basel-style binomial test on replicate-level decisions
    b_dec = [(i, d) for i in ids if i in B for d in B[i]["decisions"]]
    b_dis = sum(d != B[i]["modal"] for i, d in b_dec)
    p0_raw = b_dis / len(b_dec) if b_dec else 0.0
    p0 = max(p0_raw, th.get("p0_floor", 0.01))
    c_dec = [(i, d) for i in ids if i in B and i in C for d in C[i]["decisions"]]
    X = sum(d != B[i]["modal"] for i, d in c_dec)
    N = len(c_dec)
    bz, cumprob, g_max, r_min = binomial_zone(X, N, p0, th.get("green_cut", 0.95), th.get("red_cut", 0.9999))

    order = ["GREEN", "YELLOW", "RED"]
    light, reasons = bz, [f"binomial zone {bz}"]
    if multi_step >= th["overrides"]["red_if_multi_step_flips_at_least"]:
        light = "RED"; reasons.append("multi-step ladder flip")
    if exceed_share >= th["overrides"]["at_least_yellow_if_exceed_share_at_least"] and order.index(light) < 1:
        light = "YELLOW"; reasons.append("score shift beyond tolerance")
    flip_share = flips / n if n else 0


    # ---- extended measures: excess disagreement, ranking, decision exposure (clustered bootstrap over inputs)
    import random as _r
    rng = _r.Random(2026)
    common = [i for i in ids if i in B and i in C]
    def excess_for(sample):
        bd = [(i, d) for i in sample for d in B[i]["decisions"]]
        cd = [(i, d) for i in sample for d in C[i]["decisions"]]
        pb = sum(d != B[i]["modal"] for i, d in bd) / len(bd)
        pc = sum(d != B[i]["modal"] for i, d in cd) / len(cd)
        return pc - pb
    alloc = th.get("allocation_usd", {})
    def exposure_for(sample):
        return sum(abs(alloc.get(C[i]["modal"], 0) - alloc.get(B[i]["modal"], 0)) for i in sample)
    boots_ex, boots_exp = [], []
    for _ in range(2000):
        smp = [rng.choice(common) for _ in common]
        boots_ex.append(excess_for(smp)); boots_exp.append(exposure_for(smp))
    boots_ex.sort(); boots_exp.sort()
    ci = lambda v: [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)]
    def ranks(vals):
        order = sorted(range(len(vals)), key=lambda k: vals[k]); r = [0] * len(vals)
        for pos, k in enumerate(order): r[k] = pos + 1
        return r
    bs = [B[i]["mean"] for i in common]; cs = [C[i]["mean"] for i in common]
    rb, rc = ranks(bs), ranks(cs); n_ = len(common)
    spearman = 1 - 6 * sum((a - b) ** 2 for a, b in zip(rb, rc)) / (n_ * (n_ ** 2 - 1)) if n_ > 2 else None
    top_k = max(1, n_ // 5)
    top_b = {common[k] for k in sorted(range(n_), key=lambda k: -bs[k])[:top_k]}
    top_c = {common[k] for k in sorted(range(n_), key=lambda k: -cs[k])[:top_k]}
    investable = set(th.get("investable_decisions", []))
    inv_flips = sum((B[i]["modal"] in investable) != (C[i]["modal"] in investable) for i in common) if investable else None
    base_alloc_total = sum(alloc.get(B[i]["modal"], 0) for i in common)
    extended = {"excess_disagreement": round(excess_for(common), 4), "excess_disagreement_95ci_clustered": ci(boots_ex),
                "spearman_rank_correlation": (round(spearman, 4) if spearman is not None else None),
                "mean_abs_rank_shift": round(sum(abs(a - b) for a, b in zip(rb, rc)) / n_, 2),
                f"top_{top_k}_overlap": f"{len(top_b & top_c)}/{top_k}",
                "investability_flips": inv_flips,
                "decision_exposure_usd": exposure_for(common), "decision_exposure_95ci_clustered": ci(boots_exp),
                "baseline_allocated_usd": base_alloc_total,
                "decision_exposure_share_of_baseline_allocation": (round(exposure_for(common) / base_alloc_total, 4) if base_alloc_total else None)}
    # ---- optional answer key: did each version catch the planted contradictions?
    if getattr(args, "key", None):
        key = load_json(args.key)["tiers"]
        def flags(S, i):
            f = [r for r in (b_ok if S is B else c_ok) if r["input_id"] == i and r.get("contradiction_flag") is not None]
            return sum(r["contradiction_flag"] for r in f) / len(f) if f else None
        acc = {}
        for lab, S in (("baseline", B), ("changed", C)):
            con = [flags(S, i) for i in common if key.get(i) == "contradiction"]
            oth = [flags(S, i) for i in common if key.get(i) != "contradiction"]
            con = [x for x in con if x is not None]; oth = [x for x in oth if x is not None]
            by_tier = {}
            for t in sorted(set(key.values())):
                v = [S[i]["mean"] for i in common if key.get(i) == t]
                if v: by_tier[t] = round(statistics.mean(v), 1)
            acc[lab] = {"contradiction_detection_rate": (round(statistics.mean(con), 3) if con else None),
                        "false_contradiction_rate": (round(statistics.mean(oth), 3) if oth else None),
                        "mean_score_by_design_tier": by_tier}
        extended["answer_key_checks"] = acc
    summary = {"analyzed_utc": utc_now(), "extended": extended, "traffic_light": light, "zone_reasons": reasons, "inputs": n,
               "binomial": {"baseline_decisions": len(b_dec), "baseline_disagreements": b_dis, "p0_raw": round(p0_raw, 4),
                            "p0_used": round(p0, 4), "candidate_decisions": N, "candidate_disagreements_X": X,
                            "cum_prob_P(Bin<=X)": round(cumprob, 6), "green_max_X": g_max, "red_min_X": r_min}, "repeats_baseline": bmeta["repeats"],
               "repeats_changed": cmeta["repeats"], "baseline_label": bmeta["label"], "changed_label": cmeta["label"],
               "baseline_model_requested": bmeta["config"]["model"], "changed_model_requested": cmeta["config"]["model"],
               "baseline_versions_returned": sorted({v for i in B for v in B[i]["versions"]}),
               "changed_versions_returned": sorted({v for i in C for v in C[i]["versions"]}),
               "noise_band": round(noise_band, 3), "trigger_score_delta": round(trigger, 3),
               "baseline_inputs_with_internal_decision_change": b_flips,
               "decision_flips": flips, "multi_step_flips": multi_step, "inputs_exceeding_noise": exceed,
               "mean_abs_score_delta": round(mean_abs, 3),
               "failed_calls": {"baseline": len(b_all) - len(b_ok), "changed": len(c_all) - len(c_ok)},
               "thresholds": th}

    out = ROOT / "results" / f"{bmeta['label']}_vs_{cmeta['label']}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    out.mkdir(parents=True)
    write_json(out / "summary.json", summary)
    cols = ["input_id", "baseline_mean", "changed_mean", "delta", "baseline_range", "baseline_decision",
            "changed_decision", "decision_flip", "ladder_steps", "exceeds_noise", "identical_outputs", "flagged"]
    with open(out / "results.csv", "w", encoding="utf-8") as f:
        f.write(",".join(cols) + "\n")
        for r in results:
            f.write(",".join(str(r.get(c, "")) for c in cols) + "\n")
    write_report(out, summary, results, bmeta, cmeta)
    print(f"\nTraffic light: {light}")
    print(f"Decision flips {flips}/{n} | inputs beyond noise {exceed}/{n} | noise band {noise_band:.2f} | trigger {trigger:.2f}")
    print(f"Saved -> {out.relative_to(ROOT)} (summary.json, results.csv, report_draft.md)")


def write_report(out, s, results, bmeta, cmeta):
    bc, cc = bmeta["config"], cmeta["config"]
    keys = ["adapter", "model", "temperature", "top_p", "seed", "max_output_tokens", "prompt_file", "prompt_version"]
    cfg_rows = "\n".join(f"| {k} | {bc.get(k, '')} | {cc.get(k, '')} |" for k in keys)
    res_rows = "\n".join(
        f"| {r['input_id']} | {r['baseline_mean']} | {r['changed_mean']} | {r['delta']:+} | {r['baseline_decision']} | "
        f"{r['changed_decision']} | {'yes' if r['flagged'] else ''} |" for r in results if r.get("status") != "MISSING")
    th = s["thresholds"]
    md = f"""# Version-Change Test Report

**Test date (UTC):** baseline {bmeta['started_utc']} to {bmeta['finished_utc']}; changed {cmeta['started_utc']} to {cmeta['finished_utc']}
**Analysed (UTC):** {s['analyzed_utc']}
**Result:** {s['traffic_light']} ({'; '.join(s['zone_reasons'])})

## 1. Purpose
[One paragraph: what system was tested, which change, and why it matters.]

## 2. Fixed test inputs (a)
{s['inputs']} inputs, frozen {bmeta['inputs_manifest']['frozen_at_utc']}. SHA-256 hashes are listed in the appendix; hashes were re-checked before each run.

## 3. Configurations (b) and the change (c)
| Setting | Baseline | Changed |
| --- | --- | --- |
{cfg_rows}
| Model version returned by API | {', '.join(s['baseline_versions_returned'])} | {', '.join(s['changed_versions_returned'])} |
| Repeats per input | {s['repeats_baseline']} | {s['repeats_changed']} |

Config file hashes: baseline `{bmeta['config_sha256'][:16]}`, changed `{cmeta['config_sha256'][:16]}`. Prompt hashes: baseline `{bmeta['prompt_sha256'][:16]}`, changed `{cmeta['prompt_sha256'][:16]}`.

## 4. Pre-registered thresholds
Committed before the changed run (see `config/thresholds.json` and its commit timestamp).
- Binomial zone (Basel construction): under the null that the change is pure noise, each candidate decision disagrees with the baseline modal decision with probability p0, estimated from baseline replicates (floor {th.get('p0_floor', 0.01)}). GREEN if P(Bin(N, p0) <= X) < {th.get('green_cut', 0.95)}; RED if >= {th.get('red_cut', 0.9999)}; YELLOW otherwise.
- Overrides: RED if {th['overrides']['red_if_multi_step_flips_at_least']}+ inputs flip two or more ladder steps; at least YELLOW if {th['overrides']['at_least_yellow_if_exceed_share_at_least']:.0%} or more of inputs move beyond the score tolerance.
- Score tolerance = {th.get('noise_percentile', 95)}th percentile of baseline score ranges times {th.get('noise_multiplier', 1.0)}, floor {th.get('min_score_delta', 0)} points.

## 5. Differences in outputs (d)
- Baseline noise band: {s['noise_band']} points; trigger for a material score change: {s['trigger_score_delta']} points.
- Inputs whose decision varied within the baseline repeats alone: {s['baseline_inputs_with_internal_decision_change']}.
- Binomial test: baseline disagreement rate p0 = {s['binomial']['p0_used']} (raw {s['binomial']['p0_raw']}); candidate decisions disagreeing with baseline X = **{s['binomial']['candidate_disagreements_X']} of {s['binomial']['candidate_decisions']}**; P(Bin <= X) = {s['binomial']['cum_prob_P(Bin<=X)']}; green up to {s['binomial']['green_max_X']}, red from {s['binomial']['red_min_X']}.
- Decision flips (modal decision changed): **{s['decision_flips']} of {s['inputs']}**; of which two or more ladder steps: {s['multi_step_flips']}.
- Inputs whose mean score moved beyond the trigger: **{s['inputs_exceeding_noise']} of {s['inputs']}**.
- Mean absolute score change: {s['mean_abs_score_delta']} points.
- Excess disagreement over baseline noise: {s['extended']['excess_disagreement']} (95% CI, clustered by input: {s['extended']['excess_disagreement_95ci_clustered']}).
- Ranking: Spearman correlation {s['extended']['spearman_rank_correlation']}; mean absolute rank shift {s['extended']['mean_abs_rank_shift']}; top-quintile overlap {[v for k, v in s['extended'].items() if k.startswith('top_')][0]}.
- Investability flips (between investable and non-investable decisions): {s['extended']['investability_flips']}.
- Decision exposure: ${s['extended']['decision_exposure_usd']:,} of capital would be allocated differently (95% CI {s['extended']['decision_exposure_95ci_clustered']}); {s['extended']['decision_exposure_share_of_baseline_allocation']} of baseline allocation.
- Failed calls: baseline {s['failed_calls']['baseline']}, changed {s['failed_calls']['changed']}.

| Input | Baseline mean | Changed mean | Change | Baseline decision | Changed decision | Flagged |
| --- | --- | --- | --- | --- | --- | --- |
{res_rows}

[Describe one or two flagged cases in plain words: what moved and why it matters for an investment decision.]

## 6. Review decision (e)
Traffic light: **{s['traffic_light']}**
Decision: [Approve / Approve with conditions / Reject and revalidate]
Reasoning: [2-4 sentences.]
Reviewed by: Miranda Marwenze    Date: [YYYY-MM-DD]    Signature: ____________

## Appendix
- Raw outputs: `runs/` (one JSON line per call, with timestamps and output hashes)
- Repository commit: [hash and link]
- Input hashes:
""" + "\n".join(f"  - {i['file']}: `{i['sha256']}`" for i in bmeta["inputs_manifest"]["inputs"]) + "\n"
    (out / "report_draft.md").write_text(md, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Version Risk change test")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze"); f.add_argument("--inputs", default="inputs")
    r = sub.add_parser("run"); r.add_argument("--config", required=True); r.add_argument("--repeats", type=int, default=3)
    a = sub.add_parser("analyze"); a.add_argument("--baseline", required=True); a.add_argument("--changed", required=True); a.add_argument("--key")
    args = ap.parse_args()
    {"freeze": cmd_freeze, "run": cmd_run, "analyze": cmd_analyze}[args.cmd](args)


if __name__ == "__main__":
    main()
