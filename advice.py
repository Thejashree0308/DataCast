"""Plain-language sales concepts and evidence-based next steps."""
import re
import pandas as pd
from insights import normalize, period, name_for
from podcast import generate, object_schema

TERMS = {
    "gross sales": "Gross sales are the value of goods or services sold before subtracting returns, allowances and discounts. For example, selling ten items at twenty pounds each gives two hundred pounds in gross sales. A later refund reduces net sales.",
    "net sales": "Net sales are what remains of gross sales after subtracting returns, discounts and allowances. You still need to subtract costs to work out profit.",
    "gross profit": "Gross profit is net sales minus the direct cost of the goods sold. It tells you what remains to cover other expenses.",
    "net profit": "Net profit is what remains after all expenses, including interest and taxes, are deducted from income.",
    "gross margin": "Gross margin is gross profit divided by net sales, expressed as a percentage. It tells you how much of each sales pound remains after direct product costs.",
    "profit margin": "A profit margin expresses profit as a percentage of revenue. For example, a ten percent net margin means ten cents of net profit for every dollar of revenue.",
    "profit": "Profit is the amount left after subtracting costs from income. Higher sales alone do not guarantee higher profit.",
    "sales revenue": "Sales revenue is income earned by selling goods or services. Check whether the report deducts returns and discounts before comparing it with gross sales.",
    "revenue": "Revenue is income earned from business activities before subtracting operating expenses. A business can earn revenue and still make a loss.",
    "average order value": "Average order value is sales divided by the number of distinct orders in the same period. Several rows can belong to one order, so counting rows can mislead.",
    "sales growth": "Sales growth measures how sales changed between comparable periods. Subtract the earlier total from the later one, then divide by the earlier total and multiply by a hundred for a percentage. That percentage is undefined when the earlier total is zero.",
    "conversion rate": "Conversion rate is the percentage of visitors or leads who complete a chosen action, such as a purchase. Sales records alone do not show how many visitors left without buying.",
    "cost of goods sold": "Cost of goods sold is the direct cost of buying or producing the goods actually sold during the period.",
    "discount": "A discount is a reduction in the original selling price. It reduces the amount the customer pays.",
    "returns": "Sales returns are purchases customers give back. Refunds for those purchases reduce net sales.",
    "daily average": "The daily average is the sum of the daily totals divided by the number of days included. It describes the amount per day, not per order.",
    "forecast": "A forecast is an estimate based on past patterns. Actual results can differ, so check how far earlier forecasts missed the recorded values.",
    "anomaly": "An anomaly is a value that stands out from the usual pattern. Check the original records before deciding whether it represents an error or a real event.",
    "kpi": "A key performance indicator is a number used to track progress toward a goal. For instance, daily sales can help a team monitor a sales target.",
    "sales volume": "Sales volume counts the units sold. Selling more units can increase volume even when lower prices reduce revenue.",
    "sales target": "A sales target is the amount a team aims to sell over a specified period. Compare actual sales with the target for the same period.",
    "break even": "Break even is the point where total revenue covers all costs. At that point the business makes neither a profit nor a loss.",
    "sales": "Sales describe what a business sells. Sales value measures money earned from sales, while sales volume counts the units sold.",
}


def business_plan(question):
    q=normalize(question).replace("_"," ").replace("gross profit margin","gross margin")
    q=q.replace("break-even","break even").replace("grosssales","gross sales").replace("net earnings","net profit").replace("gross revenue","gross sales").replace("net revenue","net sales")
    q=re.sub(r"\b(aov|cogs|kpis|anomalies|gross sale|net sale|average daily sales)\b",
             lambda m: {"aov":"average order value","cogs":"cost of goods sold","kpis":"kpi",
                        "anomalies":"anomaly","gross sale":"gross sales","net sale":"net sales",
                        "average daily sales":"daily average"}[m[0]],q)
    q=re.sub(r"\bgross (and|vs\.?|versus) net sales\b",r"gross sales \1 net sales",q)
    dates=re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b",q)
    if re.search(r"\b(recommend\w*|suggest\w*|advice|advise|next steps?|action plan|tips|what actions|what would you do|what (?:should|can|could) (?:we|i) do|how (?:can|do|should) (?:we|i) (?:improve|increase|grow|boost)|how to (?:improve|increase|grow|boost))\b",q):
        return dict(operation="advice",dates=dates,question=q)
    if dates or re.search(r"\b(chart|plot|graph|yesterday|today|last|this month|highest|lowest|weekly|monthly|our|my|dataset|file|in the data|how much|how many|by year)\b",q):
        return None
    found=[]
    remaining=q
    for term in sorted(TERMS,key=len,reverse=True):
        if re.search(r"\b"+term+r"\b",remaining):
            found.append((q.index(term),term))
            remaining=re.sub(r"\b"+term+r"\b"," ",remaining)
    if found and (re.search(r"\b(what is|what exactly is|what are|what does|what do|whats|what's|define|means?|definition|meaning|difference|vs|versus|calculated|formula|how is|how are|how to calculate|how do (?:i|you|we) calculate|explain|understand|tell me about)\b",q)
                  or not remaining.strip(" ?.!" )):
        if re.search(r"\b(total|average|sum|median|maximum|minimum|peak|trend|change|comparison|for|on|in)\b",remaining) and not re.search(r"\b(define|means?|meaning|definition|formula|simple|example|difference)\b",q):
            return None
        return dict(operation="concept",terms=[t for _,t in sorted(found)[:3]])
    return None


def definition(plan, retail):
    lines=[TERMS[t] for t in plan["terms"]]
    if retail and "gross sales" in plan["terms"]:
        lines.append("In this retail example, we multiply positive quantities by the recorded unit prices and exclude cancellations. The records do not show separate discounts, so we cannot reconstruct the original list prices.")
    return " ".join(lines)


def actions(s,metric,flags,retail):
    rows=[]
    label=name_for(metric).lower()
    sales=bool(re.search(r"sales?|revenue",label))
    def fmt(x):
        return f"{x:,.2f}"+(" pounds" if "gbp" in metric.lower() else "")
    if len(s)>=14 and (s.index[-1]-s.index[-14]).days==13:
        before,after=s.iloc[-14:-7].sum(),s.iloc[-7:].sum()
        if before!=after:
            direction="rose" if after>before else "fell"
            evidence=f"In the week ending {s.index[-1]:%d %B %Y}, {label} {direction} from {fmt(before)} the previous week to {fmt(after)}."
            action=("Compare order counts and average order values for both weeks using order records. This will help identify whether order volume or spending per order changed." if sales else
                    "Compare matching weekdays across those weeks. Check whether one day accounts for most of the change before adjusting plans.")
            rows.append(("Investigate the weekly change",evidence,action))
    if flags is not None and not flags.empty:
        marks=flags.loc[flags.index.isin(s.index)]
        if not marks.empty:
            d=marks.index[0]
            rows.append(("Check an unusual day",f"On {d:%d %B %Y}, {label} reached {fmt(s.loc[d])}. The model flagged that day as unusual against the full history.",
                         "Check the source records for missing or repeated entries. If the value is genuine, compare it with the event calendar before using it as a typical day."))
    groups=s.groupby(s.index.dayofweek).agg(["mean","size"])
    if len(groups)==7 and groups["size"].min()>=4 and groups["mean"].nunique()>1:
        d=groups["mean"].idxmax()
        day=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][d]
        rows.append(("Plan around recurring peaks",f"{day} had the highest average for {label} at {fmt(groups.loc[d,'mean'])}, compared with {fmt(s.mean())} across all days.",
                     ("Check order volumes on those days before changing staffing. A few high-value purchases could raise sales without increasing workload." if sales else
                      "Check whether the pattern repeats in recent weeks before shifting resources to that day.")))
    missing=(s.index[-1]-s.index[0]).days+1-len(s)
    if missing or (retail and (s==0).any()):
        note=(f"{missing} calendar days between the first and last records have no daily value." if missing else
              f"{int((s==0).sum())} days have no qualifying sales records and count as zero in this example.")
        rows.insert(0,("Verify data coverage",note,"Check the reporting calendar and source files before interpreting gaps as quiet days. Missing records can distort daily averages."))
    if not rows:
        rows.append(("Establish a baseline",f"The daily average for {label} was {fmt(s.mean())} across {len(s)} recorded days.",
                     "Track the same measure over another complete period. Compare equal numbers of weekdays before making changes."))
    return rows


def prioritize(rows,question):
    if len(rows)<=1:
        return 0,False
    schema=object_schema({"priority":{"type":"integer","enum":list(range(len(rows)))}})
    prompt="Choose the most relevant supported business action. Respond only with its index. Request: "+question[:280]+"\n"
    prompt+="\n".join(f"{i}. {title}. {note} {step}" for i,(title,note,step) in enumerate(rows))
    try:
        result=generate(prompt,schema,32,0)
        index=result["priority"]
        if type(index) is int and 0<=index<len(rows):
            return index,True
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return 0,False


def advice_for(plan,s,metric,flags,retail):
    dates=plan["dates"]
    if len(dates)>1:
        return [],"I cannot reliably combine those periods into a single recommendation."
    part=period(s,dates[0]) if dates else s
    span=re.search(r"\b(last|past|latest|recent|previous)\s+(?:(\d+)\s+)?(week|month|year|day)s?\b",plan["question"])
    if span and not dates:
        n=min(1000,int(span[2] or 1))
        end=s.index[-1]
        if span[3] in ("month","year"):
            groups=s.index.to_period("M" if span[3]=="month" else "Y")
            part=s[groups>groups[-1]-n]
        else:
            part=s[s.index>end-pd.Timedelta(days=n*(7 if span[3]=="week" else 1))]
    if part.empty:
        return [],"There are no records for the requested period."
    intro=f"Based on {name_for(metric).lower()} from {part.index[0]:%d %b %Y} to {part.index[-1]:%d %b %Y}."
    if re.search(r"\b(sales|profit|revenue)\b",plan["question"]) and not re.search("sales?|profit|revenue",metric.lower()):
        intro+=" This measure cannot establish sales or profit. These actions address the available data."
    elif "profit" in plan["question"] and "profit" not in metric.lower():
        intro+=" To assess profit, first match sales to costs for the same period."
    return actions(part,metric,flags,retail),intro
