import pandas as pd, numpy as np, json
# vendor, model, release (snapshot date or published release), announced (deprecation notice), retirement; source: vendor deprecation / lifecycle pages retrieved Dec 14-15, 2026
rows = [
# Anthropic (release = snapshot date in model ID)
("Anthropic","claude-opus-4-5-20251101","2025-11-01","2026-11-23","2027-01-22"),
("Anthropic","claude-opus-4-1-20250805","2025-08-05","2026-06-05","2026-08-05"),
("Anthropic","claude-opus-4-20250514","2025-05-14","2026-04-14","2026-06-15"),
("Anthropic","claude-sonnet-4-5-20250929","2025-09-29","2026-09-30","2026-11-30"),
("Anthropic","claude-sonnet-4-20250514","2025-05-14","2026-04-14","2026-06-15"),
("Anthropic","claude-3-7-sonnet-20250219","2025-02-19","2025-10-28","2026-02-19"),
("Anthropic","claude-3-5-haiku-20241022","2024-10-22","2025-12-19","2026-02-19"),
("Anthropic","claude-3-haiku-20240307","2024-03-07","2026-02-19","2026-04-20"),
("Anthropic","claude-3-5-sonnet-20240620","2024-06-20","2025-08-13","2025-10-28"),
("Anthropic","claude-3-5-sonnet-20241022","2024-10-22","2025-08-13","2025-10-28"),
("Anthropic","claude-3-opus-20240229","2024-02-29","2025-06-30","2026-01-05"),
("Anthropic","claude-3-sonnet-20240229","2024-02-29","2025-01-21","2025-07-21"),
# OpenAI dated snapshots, general-availability chat/reasoning models (release = date in ID)
("OpenAI","gpt-5-2025-08-07","2025-08-07","2026-06-11","2026-12-11"),
("OpenAI","gpt-5-mini-2025-08-07","2025-08-07","2026-06-11","2026-12-11"),
("OpenAI","gpt-5-nano-2025-08-07","2025-08-07","2026-06-11","2026-12-11"),
("OpenAI","gpt-5-pro-2025-10-06","2025-10-06","2026-06-11","2026-12-11"),
("OpenAI","o3-2025-04-16","2025-04-16","2026-06-11","2026-12-11"),
("OpenAI","o3-pro-2025-06-10","2025-06-10","2026-06-11","2026-12-11"),
("OpenAI","gpt-4o-2024-08-06","2024-08-06","2026-10-14","2027-01-14"),
("OpenAI","gpt-4o-2024-11-20","2024-11-20","2026-10-14","2027-01-14"),
("OpenAI","gpt-4o-mini-2024-07-18","2024-07-18","2026-10-14","2027-01-14"),
("OpenAI","gpt-4.1-2025-04-14","2025-04-14","2026-10-14","2027-01-14"),
("OpenAI","gpt-4.1-mini-2025-04-14","2025-04-14","2026-10-14","2027-01-14"),
("OpenAI","gpt-4.1-nano-2025-04-14","2025-04-14","2026-04-22","2026-10-23"),
("OpenAI","gpt-5.1-2025-11-13","2025-11-13","2026-10-01","2027-04-01"),
("OpenAI","gpt-5.4-nano-2026-03-17","2026-03-17","2026-10-01","2027-04-01"),
("OpenAI","gpt-3.5-turbo-0125","2024-01-25","2026-04-22","2026-10-23"),
("OpenAI","gpt-4-0613","2023-06-13","2026-04-22","2026-10-23"),
("OpenAI","gpt-4-turbo-2024-04-09","2024-04-09","2026-04-22","2026-10-23"),
("OpenAI","gpt-4o-2024-05-13","2024-05-13","2026-04-22","2026-10-23"),
("OpenAI","o1-2024-12-17","2024-12-17","2026-04-22","2026-10-23"),
("OpenAI","o1-pro-2025-03-19","2025-03-19","2026-04-22","2026-10-23"),
("OpenAI","o3-mini-2025-01-31","2025-01-31","2026-04-22","2026-10-23"),
("OpenAI","o4-mini-2025-04-16","2025-04-16","2026-04-22","2026-10-23"),
("OpenAI","gpt-3.5-turbo-1106","2023-11-06","2025-09-26","2026-09-28"),
("OpenAI","gpt-4-0125-preview","2024-01-25","2025-09-26","2026-03-26"),
("OpenAI","gpt-4-32k-0613","2023-06-13","2024-06-06","2025-06-06"),
("OpenAI","gpt-3.5-turbo-0613","2023-06-13","2023-11-06","2024-09-13"),
("OpenAI","gpt-3.5-turbo-0301","2023-03-01","2023-06-13","2024-09-13"),
# Google Vertex AI (published release and retirement dates; no announcement dates listed)
("Google","gemini-2.5-pro","2025-06-17",None,"2026-10-20"),
("Google","gemini-2.5-flash","2025-06-17",None,"2026-10-20"),
("Google","gemini-2.5-flash-lite","2025-07-22",None,"2026-10-20"),
("Google","gemini-2.0-flash","2025-02-05",None,"2026-06-01"),
("Google","gemini-2.0-flash-lite","2025-02-25",None,"2026-06-01"),
("Google","gemini-1.5-pro-001","2024-05-24",None,"2025-05-24"),
("Google","gemini-1.5-pro-002","2024-09-24",None,"2025-09-24"),
("Google","gemini-1.5-flash-001","2024-05-24",None,"2025-05-24"),
("Google","gemini-1.5-flash-002","2024-09-24",None,"2025-09-24"),
("Google","gemini-1.0-pro-001","2024-02-15",None,"2025-04-21"),
("Google","gemini-1.0-pro-002","2024-04-09",None,"2025-04-21"),
("Google","gemini-3.6-flash","2026-07-21",None,"2027-01-28"),
("Google","gemini-3.7-flash","2026-08-13",None,"2027-01-28"),
]
d = pd.DataFrame(rows, columns=["vendor","model","release","announced","retirement"])
for c in ("release","announced","retirement"): d[c] = pd.to_datetime(d[c])
d["life_days"] = (d.retirement - d.release).dt.days
d["notice_days"] = (d.retirement - d.announced).dt.days
d["life_months"] = d.life_days / 30.44
d.to_csv("model_lifespans.csv", index=False)
out = {}
for v, g in list(d.groupby("vendor")) + [("All", d)]:
    out[v] = dict(models=int(len(g)), median_life_months=round(float(g.life_months.median()),1),
                  p25_life_months=round(float(g.life_months.quantile(.25)),1), p75_life_months=round(float(g.life_months.quantile(.75)),1),
                  min_life_months=round(float(g.life_months.min()),1), max_life_months=round(float(g.life_months.max()),1),
                  share_retired_within_12m=round(float((g.life_months<=12).mean()),3),
                  share_retired_within_18m=round(float((g.life_months<=18).mean()),3),
                  median_notice_days=(None if g.notice_days.isna().all() else round(float(g.notice_days.median()))),
                  min_notice_days=(None if g.notice_days.isna().all() else int(g.notice_days.min())))
print(json.dumps(out, indent=1))
# implied burden: institution with 10 material AI processes, each pinned to one model; forced migrations per year = 12/median life * 10
m = d.life_months.median()
print("forced migrations per process per year:", round(12/m,2), "| for 10 processes:", round(120/m,1))
json.dump(out, open("lifespan_summary.json","w"), indent=1)
