from collections import Counter
import re
from pathlib import Path
import json
import pandas as pd
from analysis import clean,forecast

path=Path("evaluated.jsonl")
rows=[json.loads(x) for x in path.read_text().splitlines()]
assert len({str(r["facts"]) for r in rows})==50
stats=json.loads(Path("metrics.json").read_text())
def extra_digits(r):
    if not r["schema"]:
        return False
    topic,fact = next(iter(r["facts"].items()))
    line = r["raw"][topic]
    pattern = r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?"
    return bool(re.search(r"\d",line["host"]) or
                Counter(re.findall(pattern,line["analyst"])) - Counter(re.findall(pattern,fact)))


stats["extra_figures"] = sum(extra_digits(r) for r in rows)
stats["fallback"]=sum(bool(r["fallback"]) for r in rows)
stats["initial_fallback"]=sum(bool(r["initial_fallback"]) for r in rows)
Path("metrics.json").write_text(json.dumps(stats,indent=2))
daily=clean(pd.read_csv("retail.csv"),"date","Gross sales GBP",False)[0].iloc[:-1].asfreq("D",fill_value=0)
_,scores,name=forecast(daily)
scores.loc["Mean"]=scores.mean()
scores.to_csv("backtest.csv")
lines=["Measured results", "----------------", "", "CPU-only Qwen 2.5 3B Instruct. Each distinct prompt produces one host question and one analyst reply.", "",
       "| Check | Count | Rate |","|---|---:|---:|"]
for k,label in [("schema","First-pass schema adherence"),("numeric","Ordered numeric check triggered"),("reordered","Order only"),("changed","Token change or omission"),("added","Extra or substituted token"),("extra_figures","Unmatched digit-based figures"),("fallback","Any fallback under final rules")]:
    n=stats[k]
    lines.append(f"| {label} | {n}/50 | {n/50:.0%} |")
lines+=["",f"Mean {stats['mean']:.2f} s and median {stats['median']:.2f} s per voice exchange. One five-topic generation took {stats['full_seconds']:.2f} s including WAV creation.",
        "", "The final checks replay the original first responses, including a stricter check against analyst questions. Latencies reflect original live runs. See [raw runs](benchmark.jsonl), [extra inputs](additional.jsonl) and [replayed results](evaluated.jsonl).",
        "", "[Rolling backtest](backtest.csv) on UCI gross sales through December 8, 2011. Mean daily MAE in GBP.", ""]
for model,value in scores.loc["Mean"].items():
    lines.append(f"- {model} {value:,.2f}")
readme=Path("TECHNICAL.md")
readme.write_text(readme.read_text(encoding="utf8").split("\nMeasured results\n")[0]+"\n"+"\n".join(lines)+"\n",encoding="utf8")
print(stats)
