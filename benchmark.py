import json
import statistics
import time
from pathlib import Path
import pandas as pd
from analysis import clean, anomalies, forecast, evidence
from podcast import episode, speech, MODEL

path = Path("benchmark.jsonl")


def run(facts, cutoff):
    log = dict(model=MODEL, cutoff=str(cutoff.date()), facts=facts)
    start = time.perf_counter()
    turns, _ = episode(facts, True, log)
    log["script_seconds"] = time.perf_counter()-start
    audio = speech(turns)
    log.update(seconds=time.perf_counter()-start, wav_bytes=len(audio), turns=turns)
    if log.get("error") in ("URLError", "HTTPError", "TimeoutError"):
        raise RuntimeError(log)
    return log, audio


def replay(rows):
    from unittest.mock import patch
    result = []
    for raw in rows:
        checks = {}
        with patch("podcast.draft", return_value=raw["raw"]):
            turns, _ = episode(raw["facts"], True, checks)
        result.append({**raw,**checks,"turns":turns,"initial_fallback":raw["fallback"]})
    return result


def main():
    daily = clean(pd.read_csv("retail.csv"),"date","Gross sales GBP",False)[0].iloc[:-1].asfreq("D",fill_value=0)
    rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    for offset in range(9,-1,-1):
        s = daily.iloc[:len(daily)-28*offset]
        result = forecast(s)
        facts = evidence(s,anomalies(s),result)
        for i,(key,value) in enumerate(facts.items()):
            if (9-offset)*5+i < len(rows):
                continue
            row,_ = run({key:value},s.index[-1])
            with path.open("a") as f:
                f.write(json.dumps(row)+"\n")
            rows.append(row)
    assert len(rows)==50
    unique = {}
    for item in rows:
        unique.setdefault(str(item["facts"]),item)
    extra = Path("additional.jsonl")
    if extra.exists():
        for line in extra.read_text().splitlines():
            item = json.loads(line)
            unique.setdefault(str(item["facts"]),item)
    for offset in range(9,-1,-1):
        if len(unique)==50:
            break
        window = daily.iloc[:len(daily)-28*offset].tail(28)
        peak = {"peak": f"Over the 28 days ending {window.index[-1]:%B %d, %Y}, the highest daily total was {window.max():,.2f} on {window.idxmax():%B %d, %Y}."}
        if str(peak) not in unique:
            row,_ = run(peak,window.index[-1])
            with extra.open("a") as f:
                f.write(json.dumps(row)+"\n")
            unique[str(peak)] = row
    rows = list(unique.values())
    assert len(rows)==50
    rows = replay(rows)
    Path("evaluated.jsonl").write_text("".join(json.dumps(item)+"\n" for item in rows))
    from collections import Counter
    from podcast import numbers
    mismatched = reordered = added = 0
    for row in rows:
        if not row["numeric"]:
            continue
        k = row["numeric"][0]
        real = numbers(row["facts"][k])
        said = numbers(row["raw"][k]["analyst"])
        if any(c.isdigit() for c in row["raw"][k]["host"]) or Counter(said)!=Counter(real):
            mismatched += 1
            if Counter(said)-Counter(real) or any(c.isdigit() for c in row["raw"][k]["host"]):
                added += 1
        else:
            reordered += 1
    facts["overview"] = "Historical gross sales in pounds before returns. Missing calendar days count as zero. " + facts["overview"]
    facts["forecast"] = "December 9 to December 15, 2011 is a historical projection only. " + facts["forecast"]
    full,audio = run(facts,s.index[-1])
    stats = dict(distinct=len({str(r["facts"]) for r in rows}),changed=mismatched,added=added,reordered=reordered,prompts=len(rows),schema=sum(r["schema"] for r in rows),
                 numeric=sum(bool(r["numeric"]) for r in rows),
                 fallback=sum(bool(r["fallback"]) for r in rows),
                 mean=statistics.mean(r["seconds"] for r in rows),
                 median=statistics.median(r["seconds"] for r in rows),full_seconds=full["seconds"])
    Path("metrics.json").write_text(json.dumps(stats,indent=2))
    Path("full_episode.json").write_text(json.dumps(full,indent=2))
    Path("Retail briefing.wav").write_bytes(audio)
    Path("Retail briefing.txt").write_text("\n\n".join(a+": "+b for a,_,b in full["turns"]), encoding="utf8")
    print(stats)


if __name__=="__main__":
    main()
