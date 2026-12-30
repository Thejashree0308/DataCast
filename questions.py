import re


HELP = "Ask about the selected daily metric: total, average, highest or lowest day, weekly change, anomalies or forecast. Compare totals, means or extremes using two years, months or dates."


def answer(question, s, metric, facts):
    q = question.lower().strip()
    if re.search(r"\b(why|cause|caused|because|reason|correlation|versus|vs|weekends?|mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?|yesterday|today|tomorrow|quarter|country|region|category|weather|before|after|since|between|excluding|except)\b", q) or ("profit" in q and "profit" not in metric.lower()):
        return "I can report the selected daily numbers only. I cannot establish causes or filter other fields. " + HELP
    dates = re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b", q)
    rest = re.sub(r"\b\d{4}(?:-\d{2}){0,2}\b", "", q)
    if len(dates) > 1 or re.search(r"\d|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", rest):
        return "Use one period, for example 2012-09."
    prefix = f"{metric} | {s.index[0]:%Y-%m-%d} to {s.index[-1]:%Y-%m-%d}\n"
    for topic, pattern in [("forecast", r"forecast|predict|next week|projection"),
                           ("review", r"anomal|unusual|outlier|flagged"),
                           ("change", r"weekly change|week.over.week|previous week|latest week|last week|compare.*week")]:
        if re.search(pattern, q):
            if dates:
                return "These insights use the full series. Remove the period to continue."
            return prefix + facts.get(topic, "Insufficient daily observations for this calculation.")
    if re.search(r"\b(last|previous|next|this|recent|monthly|annual|growth|increase|decrease|week|compare)\b", rest):
        return HELP
    if dates:
        fmt = {4:"%Y", 7:"%Y-%m", 10:"%Y-%m-%d"}[len(dates[0])]
        s = s[s.index.strftime(fmt) == dates[0]]
        if s.empty:
            return "No matching dates in this series."
    scope = f"{metric} | {s.index[0]:%Y-%m-%d} to {s.index[-1]:%Y-%m-%d} | {len(s)} days\n"
    for label, pattern, fn in [
            ("Highest", r"highest|maximum|peak|busiest|most|best", "max"),
            ("Lowest", r"lowest|minimum|quietest|fewest|least|worst", "min")]:
        if re.search(r"\b(?:" + pattern + r")\b", q):
            value = getattr(s, fn)()
            days = s.index[s == value]
            return scope + f"{label} daily total: {value:,.2f} on {days[0]:%Y-%m-%d}" + (f" (first of {len(days)} ties)" if len(days)>1 else "")
    if re.search(r"average|mean", q):
        return scope + f"Daily average: {s.mean():,.2f}"
    if "median" in q:
        return scope + f"Daily median: {s.median():,.2f}"
    if re.search(r"total|sum|how many|how much", q) or (dates and len(s)==1):
        return scope + f"Total: {s.sum():,.2f}"
    return HELP


from datetime import date
from podcast import generate, check_schema, object_schema, ValidationError

OPS = ["mean", "sum", "median", "max", "min", "forecast", "change", "review", "brief", "summary", "detail", "unsupported"]
DATE_FIELD = {"type":["string","null"],"pattern":r"^\d{4}-\d{2}-\d{2}$"}
SCHEMA = object_schema({"operation":{"type":"string","enum":OPS},
                        "start_date":DATE_FIELD, "end_date":DATE_FIELD})


def parse(question, metric):
    prompt = ("Classify a question about daily " + metric[:75] + ". Never calculate. "
              "mean=daily average; sum=total; max=highest day; min=lowest; review=anomaly count; "
              "change=latest week versus previous; forecast=next week. No period means both dates null. "
              "Use brief for a quick takeaway, summary for general performance, detail for a deep explanation. "
              "For explicit dates use inclusive ISO bounds. A year spans Jan 1 through Dec 31. "
              "Unsupported comparisons, causes, different metrics, relative dates, other filters: unsupported. "
              "Question: " + question)
    plan = generate(prompt, SCHEMA, 110, 0)
    check_schema(plan, SCHEMA)
    lo, hi = plan["start_date"], plan["end_date"]
    if (lo is None) != (hi is None) or (lo and date.fromisoformat(lo)>date.fromisoformat(hi)):
        raise ValueError("Invalid interval")
    years = set(re.findall(r"\b\d{4}\b",question))
    if years and (not lo or years != {lo[:4], hi[:4]}):
        raise ValueError("Year mismatch")
    if lo and not years:
        raise ValueError("Unrequested period")
    return plan


COMPARISONS = {
    "compare_means": ("mean", "daily averages", r"\b(averages?|avg|means?)\b"),
    "compare_max": ("max", "highest daily totals", r"\b(maximums?|max|highest|peaks?)\b"),
    "compare_min": ("min", "lowest daily totals", r"\b(minimums?|min|lowest)\b"),
    "compare_totals": ("sum", "totals", r"\b(totals?|sums?)\b")
}


def compare_periods(plan, s, metric):
    periods = plan["periods"]
    agg, label, _ = COMPARISONS[plan["operation"]]
    values, descriptions, ranges = [], [], []

    def difference(first, second):
        delta = second-first
        rate = f" ({delta/first:+.2%})" if first>0 else " (percentage unavailable for a nonpositive baseline)"
        return f"{delta:+,.2f}{rate}"

    for period in periods:
        fmt = {4:"%Y",7:"%Y-%m",10:"%Y-%m-%d"}[len(period)]
        part = s[s.index.strftime(fmt)==period]
        if part.empty:
            return (f"No daily totals for {period}. Available data runs from {s.index[0]:%Y-%m-%d} "
                    f"to {s.index[-1]:%Y-%m-%d}. No difference calculated.")
        first = part.index[0]
        expected = (365 + int(first.is_leap_year) if len(period)==4 else
                    first.days_in_month if len(period)==7 else 1)
        partial = " (partial)" if len(part)<expected else ""
        value = part.agg(agg)
        values.append(value)
        descriptions.append(f"{period}: {value:,.2f} over {len(part)} of {expected} days{partial}.")
        ranges.append(part)
    lines = [metric+" "+label, *descriptions, f"Second minus first: {difference(*values)}."]
    if len(periods[0])<10:
        fmt = "%m-%d" if len(periods[0])==4 else "%d"
        a,b = [x.set_axis(x.index.strftime(fmt)) for x in ranges]
        common = a.index.intersection(b.index)
        if not len(common):
            lines.append("No matching calendar days.")
        elif len(common)<max(len(a),len(b)):
            x,y = a[common].agg(agg),b[common].agg(agg)
            lines.append(f"Using only {len(common)} matching calendar days, the difference is {difference(x,y)}."
                         f" Matched values: {x:,.2f} and {y:,.2f}.")
    return "\n".join(lines)


def execute(plan, s, metric, facts):
    if plan["operation"] in COMPARISONS:
        return compare_periods(plan,s,metric)
    op, lo, hi = plan["operation"], plan["start_date"], plan["end_date"]
    if op == "unsupported":
        return HELP
    if op in ("review","forecast","change"):
        return HELP if lo else facts.get(op, "Insufficient data for this calculation.")
    part = s.loc[lo:hi] if lo else s
    if part.empty:
        return "No matching dates in this series."
    if op in ("brief","summary","detail"):
        return f"{metric} totaled {part.sum():,.2f} across {len(part)} days, averaging {part.mean():,.2f} per day."
    scope = f"{metric} | {part.index[0]:%Y-%m-%d} to {part.index[-1]:%Y-%m-%d} | {len(part)} days\n"
    fn = {"mean":part.mean, "median":part.median, "sum":part.sum, "min":part.min, "max":part.max}[op]
    label = {"mean":"Daily average","median":"Daily median","sum":"Total","max":"Highest","min":"Lowest"}[op]
    value = fn()
    result = scope + f"{label}: {value:,.2f}"
    if op in ("min","max"):
        hits = part.index[part == value]
        result += f" on {hits[0]:%Y-%m-%d}" + (f" (first of {len(hits)} ties)" if len(hits)>1 else "")
    return result


def route(question, s, metric, facts, ai):
    q = question.lower()
    periods = re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b",q)
    if periods and re.search(r"\b(diff|differences?|compare|comparison|vs|versus|compared|change|growth|increase|decrease)\b",q):
        if len(periods)!=2 or len(periods[0])!=len(periods[1]):
            return "Give two years, two months or two dates, such as 2010 versus 2011.", None
        if re.search(r"\b(weekends?|weekdays?|excluding|except|median|hourly|category|country|region|why)\b",q):
            return "Compare the selected metric without extra filters.", None
        matches = [key for key,(_,_,pattern) in COMPARISONS.items() if re.search(pattern,q)]
        if len(matches)>1 and "compare_totals" in matches:
            matches.remove("compare_totals")
        if len(matches)>1:
            return "Choose one statistic per comparison.",None
        plan = {"operation":matches[0] if matches else "compare_totals","periods":periods}
        return execute(plan,s,metric,facts), plan
    if ai:
        try:
            plan = parse(question,metric)
            return execute(plan,s,metric,facts),plan
        except (OSError, ValueError, KeyError, TypeError, ValidationError, OverflowError):
            pass
    return answer(question,s,metric,facts), None
