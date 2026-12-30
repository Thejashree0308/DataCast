import calendar
import re
from html import escape

import pandas as pd
import plotly.graph_objects as go
from questions import COMPARISONS, route


def normalize(q):
    q = q.lower().strip().rstrip("\\")
    for i in range(1, 13):
        q = re.sub(r"\b(?:" + calendar.month_name[i].lower() + "|" +
                   calendar.month_abbr[i].lower() + r")\s+(\d{4})\b",
                   lambda m: f"{m[1]}-{i:02}", q)
    return q


def analytic_plan(question, s, metric, facts, ai, frame, date):
    q = normalize(question)
    dates = re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b", q)
    base = {"operation":"unknown", "dates":dates}
    if re.search(r"\b(why|causes?|caused|reason|because)\b", q):
        return dict(base,operation="why")
    if re.search(r"\b(profit|costs?|margin)\b",q) and not re.search(r"profit|cost|margin",metric.lower()):
        return dict(base,operation="missing")
    if len(dates)>1 and not re.search(r"diff|compar|versus|\bvs\b|change|growth|increase|decrease|from|between",q):
        return base
    if re.search(r"columns|fields|what data is available|missing values|missing data|how many rows", q):
        return dict(base,operation="columns")
    if len(dates)==2 and re.search(r"diff|compar|versus|\bvs\b|change|growth|increase|decrease",q):
        _,plan = route(q,s,metric,facts,False)
        return plan or base
    if len(dates)<=1:
        if re.search(r"\b(which|show|list|name)\b.*\b(days?|dates?)\b.*(anomal|unusual|outlier|flagged)",q):
            return dict(base,operation="review")
        for col in frame:
            if col in (metric,date):
                continue
            word = re.escape(col.lower().replace("_"," "))
            if re.search(r"\b"+word+r"\b",q.replace("_"," ")):
                if re.search(r"\b(by|per|each|which|across|breakdown|group|top)\b",q):
                    return dict(base,operation="group",field=col,low=bool(re.search("lowest|least|smallest",q)),
                                mean=bool(re.search("mean|average|avg",q)))
                return dict(base,operation="missing")
        if re.search(r"\b(region|country|customer|category|product|weather|gender|hourly)\b",q):
            return dict(base,operation="missing")
        if re.search(r"\b(weekday|weekdays|day of the week|day of week|weekend|weekends)\b",q):
            return dict(base,operation="weekdays",low=bool(re.search("lowest|least|quietest",q)))
        if re.search(r"\b(monthly|each month|by month|which month|per month|best month|worst month)\b",q):
            return dict(base,operation="monthly",low=bool(re.search("lowest|least|worst",q)),
                        mean=bool(re.search("mean|average|avg",q)))
        if re.search(r"\b(trends?|overview|summary|summarize|describe|over time|distribution)\b",q):
            return dict(base,operation="distribution" if "distribution" in q else "trend")
        if re.search(r"unusual|anomal|outlier|flagged",q):
            return dict(base,operation="review")
        if not dates and re.search(r"forecast|predict|next week|projection",q):
            return dict(base,operation="forecast")
        if not dates and re.search(r"latest week|last week|previous week|weekly change",q):
            return dict(base,operation="change")
    raw, plan = route(q,s,metric,facts,ai)
    if plan and plan["operation"]!="unsupported":
        if dates and plan["operation"] in ("review","forecast","change"):
            return base
        return plan
    if len(dates)<=1:
        for hint,op in [("Daily average:", "mean"),("Highest daily","max"),("Lowest daily","min"),
                        ("Total:","sum"),("Daily median:","median")]:
            if hint in raw:
                return dict(base,operation=op)
    return base


def name_for(metric):
    return {"gross sales gbp":"Gross sales","cnt":"Rental count"}.get(metric.lower(),metric.replace("_"," ").capitalize())


def bars(labels, values, title):
    fig = go.Figure(go.Bar(x=list(labels),y=list(values),marker_color="#82D1C4",
                           hovertemplate="%{x}<br>%{y:,.2f}<extra></extra>"))
    fig.update_xaxes(type="category")
    fig.update_layout(title=escape(title))
    return fig


def trend(series, title):
    fig = go.Figure(go.Scatter(x=series.index,y=series,mode="lines+markers" if len(series)<35 else "lines",
                              line_color="#82D1C4",name="Recorded",hovertemplate="%{x|%d %b %Y}<br>%{y:,.2f}<extra></extra>"))
    fig.update_layout(title=escape(title))
    return fig


def style(fig):
    fig.update_layout(template="plotly_dark",paper_bgcolor="#101315",plot_bgcolor="#101315",
                      font_color="#F2F3F4",height=300,margin=dict(l=12,r=16,t=54,b=10),
                      title_font_size=15,legend_orientation="h",title_x=.02)
    fig.update_yaxes(automargin=True,tickformat=",.2f",gridcolor="#293336")
    fig.update_xaxes(automargin=True)
    return fig


def period(series, token):
    fmt = {4:"%Y",7:"%Y-%m",10:"%Y-%m-%d"}[len(token)]
    return series[series.index.strftime(fmt)==token]


def movement(x,y,fmt):
    if abs(y-x)<1e-9:
        return "the same"
    pct = f" ({abs(y-x)/x:.2%})" if x>0 else ""
    return fmt(abs(y-x))+(" higher" if y>x else " lower")+pct


def analytic_answer(plan, s, metric, frame, date, dedup, flags, outlook):
    op = plan["operation"]
    label = name_for(metric)
    def money(v):
        return ("\u00a3" if "gbp" in metric.lower() else "") + f"{v:,.2f}"
    def missing(token):
        return (f"I have no records for {token}. The available dates run from {s.index[0]:%d %B %Y} to {s.index[-1]:%d %B %Y}. No difference calculated.",None)

    if op in COMPARISONS:
        agg,kind,_ = COMPARISONS[op]
        chunks,values,names,notes = [],[],[],[]
        for token in plan["periods"]:
            part = period(s, token)
            if part.empty:
                return missing(token)
            first = part.index[0]
            name = first.strftime({4:"%Y",7:"%B %Y",10:"%d %B %Y"}[len(token)])
            expected = {4:365+int(first.is_leap_year),7:first.days_in_month,10:1}[len(token)]
            if len(part)<expected:
                notes.append(f"{name} covers only {len(part)} of {expected} days (partial).")
            names.append(name)
            values.append(part.agg(agg))
            chunks.append(part)
        a,b = values
        subject = {"sum":"total","mean":"daily average","max":"highest daily value","min":"lowest daily value"}[agg]
        text = (f"The {subject} for {label.lower()} was {money(a)} in {names[0]} and {money(b)} in {names[1]}. "
                f"That makes {names[1]} {movement(a,b,money)}.")
        fig = bars(names,values,label+" | "+kind)
        if notes:
            text = " ".join(notes) + " " + text
            key = "%m-%d" if len(plan["periods"][0])==4 else "%d"
            left,right = [x.set_axis(x.index.strftime(key)) for x in chunks]
            shared = left.index.intersection(right.index)
            if len(shared) and (len(shared)!=len(left) or len(shared)!=len(right)):
                matched = [x[shared].agg(agg) for x in (left,right)]
                text = (f"On the {len(shared)} matching days, the {subject} for {label.lower()} was "
                        f"{movement(*matched,money)} in {names[1]} than in {names[0]}. "
                        f"That is {money(matched[1])} compared with {money(matched[0])}.\n\n"+text)
                fig.data[0].name = "All available days"
                fig.add_bar(x=names,y=matched,name="Matching days",marker_color="#C7B4FF")
                fig.update_layout(barmode="group")
        return text,fig

    dates = plan.get("dates",[])
    part = period(s,dates[0]) if len(dates)==1 else s
    if plan.get("start_date"):
        part = s.loc[plan["start_date"]:plan["end_date"]]
    if part.empty:
        return missing(", ".join(dates) or "those dates")
    span = f"{part.index[0]:%d %b %Y} to {part.index[-1]:%d %b %Y}"
    if op=="missing":
        return f"Your current selection shows {label.lower()} by day. The information needed to calculate that answer is missing from this view.",None
    if op in ("brief","summary","detail","kpi"):
        return summarize(plan,part,label,money,flags)
    if op=="columns":
        counts = frame.isna().sum()
        return (f"The source has {len(frame):,} rows and {len(frame.columns)} columns. "
                f"There are {counts.sum():,} empty cells. The chart shows how many entries each field has.",
                bars(frame.columns[:15],frame.count().iloc[:15],"Filled entries by field"))
    if op=="group":
        col = plan["field"]
        df = frame.drop_duplicates() if dedup else frame.copy()
        days = pd.to_datetime(df[date].astype(str),format="mixed",errors="coerce",utc=True).dt.tz_localize(None).dt.normalize()
        nums = pd.to_numeric(df[metric],errors="coerce")
        valid = days.isin(part.index) & (nums.abs()<1e18) & df[col].notna()
        if not valid.any():
            return f"There are no usable values for {col} in this period.",None
        by = nums[valid].groupby(df.loc[valid,col].astype(str))
        values = by.mean() if plan["mean"] else by.sum()
        title = ("Average per row" if plan["mean"] else "Total")+" by "+col
    elif op=="weekdays":
        values = part.groupby(part.index.dayofweek).mean()
        values.index = [calendar.day_name[i] for i in values.index]
        title = "Daily average by weekday"
    elif op=="monthly":
        by = part.groupby(part.index.to_period("M"))
        values = by.mean() if plan["mean"] else by.sum()
        values.index = values.index.strftime("%b %Y")
        title = "Daily average by month" if plan["mean"] else "Monthly totals"
    else:
        values = None
    if values is not None:
        low = plan["low"]
        best = values.idxmin() if low else values.idxmax()
        shown = values.sort_values(ascending=low).head(10) if op=="group" else values
        direction = "lowest" if low else "highest"
        note = " Only the first ten groups are shown." if len(shown)<len(values) else ""
        if op=="monthly":
            note += " Months with only a few recorded days can look smaller."
        return f"{best} had the {direction} value for {label.lower()} at {money(values[best])}. {title}, {span}.{note}", bars(shown.index,shown,title)
    fig = trend(part,label+" by day")
    if op in ("max","min"):
        peak = part.max() if op=="max" else part.min()
        hits = part[part==peak]
        fig.add_scatter(x=hits.index,y=hits,mode="markers",marker=dict(color="#F4B47B",size=10),name="Highlighted")
        tied = f" {len(hits)} days shared this value." if len(hits)>1 else ""
        return f"The {'highest' if op=='max' else 'lowest'} daily figure for {label.lower()} was {money(peak)} on {hits.index[0]:%d %B %Y}.{tied}",fig
    if op in ("mean","median","sum","trend","why","distribution"):
        text = f"From {span}, {label.lower()} totaled {money(part.sum())} across {len(part)} days."
        if op in ("trend","mean","why"):
            text = f"The daily average for {label.lower()} was {money(part.mean())}. " + text
            fig.add_hline(y=part.mean(),line_dash="dash",line_color="#C7B4FF",annotation_text="Average")
        if op in ("median","distribution"):
            text = f"The middle daily value was {money(part.median())} when the days were sorted from lowest to highest. "+text
            fig = go.Figure(go.Histogram(x=part,marker_color="#82D1C4"))
            fig.update_layout(title="How often daily values occurred",yaxis_title="Days",xaxis_title=escape(label))
        if op=="why":
            text = "These figures show what happened. They cannot establish the cause. "+text
        return text,fig
    if op=="forecast":
        if outlook is None:
            return "I need at least 42 consecutive days to estimate the following week. The chart shows the available history.",fig
        future,scores,winner = outlook
        fig = trend(s.tail(28),"Recent days and next seven days")
        fig.add_scatter(x=future.index,y=future,name="Estimate",line=dict(color="#C7B4FF",dash="dash"),mode="lines+markers")
        return (f"Estimated {label.lower()} for {future.index[0]:%d %b %Y} to {future.index[-1]:%d %b %Y} total {money(future.sum())}. "
                f"Across four earlier weeks, daily estimates were off by {money(scores[winner].mean())} on average. Actual results can differ."),fig
    if op=="review":
        if flags is None:
            return "There are too few different daily values to check for unusual days. Here is the recorded trend.",fig
        marks = flags[flags.index.isin(part.index)]
        fig.add_scatter(x=marks.index,y=marks.Total,mode="markers",name="Unusual",marker=dict(color="#F0AC70",symbol="diamond"))
        note = f" Start with {marks.index[0]:%d %B %Y}, when the value was {money(marks.Total.iloc[0])}." if len(marks) else ""
        return f"{len(marks)} of {len(part)} days stood out compared with the full history.{note} Unusual values can be genuine.",fig
    if op=="change" and len(s)>=14 and (s.index[-1]-s.index[-14]).days==13:
        a,b=s.iloc[-14:-7].sum(),s.iloc[-7:].sum()
        return f"{label} for the seven days ending {s.index[-1]:%d %B %Y} totaled {money(b)}, {movement(a,b,money)} than the previous week ({money(a)}).",bars(["Previous week","Latest week"],[a,b],label)
    if op=="change":
        return "There are not two complete consecutive weeks to compare. Here are the available daily values.",fig
    return f"The available records do not give me a reliable answer to that question. They cover {label.lower()} from {span}.",None


SHORT = r"\b(brief\w*|short|quick\w*|gist|tldr|tl;dr|nutshell|one sentence|few words|concise|shorter)\b"
LONG = r"\b(detail\w*|elaborate|thorough\w*|in depth|comprehensive|dive deeper|walk me through|break it down|explain more|tell me more|full report|expand)\b"
SUMMARY = r"\b(summar\w*|sum up|recap|overview|highlights?|takeaways?|insights?|main points?|bottom line|big picture|key findings|how (did|are|is|was|were)|what stands out|what happened|tell me about|explain|describe|analyse|analyze|analysis|report|anything|what does .* show)\b"


def plan_for(question,s,metric,facts,ai,frame,date,previous=None):
    q = normalize(question).replace("in-depth","in depth")
    dates = re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b",q)
    depth = "detail" if re.search(LONG,q) else "brief" if re.search(SHORT,q) else "summary"
    is_summary = bool(re.search(SUMMARY,q) or re.search(LONG,q) or re.search(SHORT,q))
    focus = re.search(r"\b(why|causes?|reasons?|profit|costs?|margins?|forecast\w*|predict\w*|anomal\w*|unusual|outliers?|missing|columns|fields|rows|distribution|weekday\w*|monthly|hourly|region|country|gender|category|product|customers?|highest|lowest|minimum|maximum|median|mean|average|total|growth|last week|previous week|compare|difference|vs|versus)\b",q)
    named = any(re.search(r"\b"+re.escape(c.lower().replace("_"," "))+r"\b",q)
                for c in frame if c not in (metric,date) and len(c)>1)
    if re.search(r"\b(kpis?|key performance indicators?|kpi cards?)\b",q):
        return {"operation":"kpi","dates":dates,"depth":depth} if len(dates)<2 else {"operation":"unknown"}
    if previous and not dates and not focus and not named and is_summary and re.search(
            r"\b(it|that|this answer|that result|more|expand|elaborate|shorter|simpler|break it down|in detail|detail explanation)\b",q) and not re.search(r"dataset|data set|whole|overall|all data",q):
        if previous["operation"] not in ("unknown","missing","why"):
            follow = dict(previous,depth=depth)
            if previous["operation"] in ("brief","summary","detail"):
                follow["operation"]=depth
            return follow
    if re.search(r"\b(profit|costs?|margin|customers?|product|region|country|category)\b",q) and not any(
            re.search(r"\b"+re.escape(str(c).lower())+r"\b",q) for c in frame if c not in (date,metric)):
        if not re.search(r"\b(profit|costs?|margin|customers?|product|region|country|category)\b",metric.lower()):
            return dict(operation="missing")
    if re.search(r"\b(last|past|latest|recent|previous)\s+(?:\d+\s+)?(days?|weeks?|months?|years?)\b",q) and is_summary and not dates and not re.search(r"profit|region|category|forecast|compare|why|customer",q):
        span=re.search(r"\b(last|past|latest|recent|previous)\s+(?:(\d+)\s+)?(days?|weeks?|months?|years?)\b",q)
        number=int(span[2] or 1)
        unit=span[3].rstrip("s")+"s"
        if not 1<=number<=100:
            return dict(operation="unknown")
        stop=s.index[-1]
        start=stop+pd.Timedelta(days=1)-pd.DateOffset(**{unit:number})
        return dict(operation=depth,start_date=str(start.date()),end_date=str(stop.date()),dates=[str(start.date()),str(stop.date())])
    if is_summary and not focus and not named and not re.search(r"\b(last|previous|recent|past|today|yesterday|next|quarter|weekend\w*|except|excluding|before|after|since|top|bottom|by)\b",q):
        if len(dates)==2 and re.search(r"\b(from|between|through|to)\b",q):
            try:
                bounds = [pd.Period(d,freq={4:"Y",7:"M",10:"D"}[len(d)]) for d in dates]
                start,end = bounds[0].start_time,bounds[1].end_time
                if end>=start:
                    return dict(operation=depth,start_date=str(start.date()),end_date=str(end.date()),dates=dates)
            except (ValueError,OverflowError):
                pass
            return {"operation":"unknown"}
        if len(dates)<=1 and not re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b",q):
            return {"operation":depth,"dates":dates}
    plan = analytic_plan(q,s,metric,facts,ai,frame,date)
    if plan.get("operation") in ("summary","brief","detail"):
        plan["dates"]=dates
    if depth!="summary":
        plan["depth"]=depth
    return plan


def summarize(plan,part,label,fmt,flags):
    op=plan["operation"]
    start,end=part.index[0],part.index[-1]
    n=len(part)
    total,avg=fmt(part.sum()),fmt(part.mean())
    peak=part.idxmax()
    period_text=f"{start:%d %B %Y} to {end:%d %B %Y}"
    fig=trend(part,label+" by day")
    fig.add_hline(y=part.mean(),line_dash="dash",line_color="#C7B4FF",annotation_text="Daily average")
    fig.add_scatter(x=[peak],y=[part.max()],mode="markers",marker=dict(size=11,color="#F0AC70"),name="Highest day")
    if n==1:
        return f"{label} came to {total} on {start:%d %B %Y}. Only one day is available, so there is no trend to compare.",fig
    intro=f"From {period_text}, {label.lower()} totaled {total}, averaging {avg} a day."
    notes=[]
    if plan.get("retail"):
        notes.append("These are sales before returns. Days without recorded sales count as zero.")
    requested = plan.get("dates",[])
    if len(requested)==1 and not plan.get("start_date"):
        expected = {4:365+int(start.is_leap_year),7:start.days_in_month,10:1}[len(requested[0])]
        if n<expected:
            notes.insert(0,f"Only {n} of {expected} days are covered.")
    elif n<(end-start).days+1:
        notes.insert(0,f"The average uses only the {n} days with data.")
    if len(requested)==2 and plan.get("start_date"):
        if str(start.date())!=plan["start_date"] or str(end.date())!=plan["end_date"]:
            notes.insert(0,"The available records cover only part of the requested dates.")
    if op=="brief":
        return " ".join([intro]+notes),fig
    peak_text=f"The highest daily total was {fmt(part.max())} on {peak:%d %B %Y}."
    if op=="kpi":
        intro=(f"Total adds up {label.lower()} across the period, giving {total}. "
               f"Days observed counts the {n} days included from {period_text}. "
               f"Daily average divides that total by {n}, giving {avg}. Peak day total is the largest daily amount.")
    lines=[intro,peak_text]
    if op=="detail":
        lines.append(f"The lowest daily total was {fmt(part.min())} on {part.idxmin():%d %B %Y}.")
    if op!="kpi" and n>=14 and (end-part.index[-14]).days==13:
        a,b=part.iloc[-14:-7].sum(),part.iloc[-7:].sum()
        lines.append(f"The last seven days in this period totaled {fmt(b)}, {movement(a,b,fmt)} than the previous seven days ({fmt(a)})." if a!=b else f"The last two weeks each totaled {fmt(b)}.")
    if op=="detail":
        if n>=28:
            averages=part.groupby(part.index.dayofweek).mean()
            if averages.nunique()>1:
                lines.append(f"{calendar.day_name[averages.idxmax()]} had the highest daily average at {fmt(averages.max())}.")
        if flags is not None:
            count=len(flags.index.intersection(part.index))
            if count:
                lines.append(f"{count} days stood out compared with the full history. This alone does not mean the records are wrong.")
        lines.append(f"The average is based on {n} days.")
    return " ".join(lines[:2])+"\n\n"+" ".join(lines[2:]+notes),fig


def explain(plan,s,metric,frame,date,dedup,flags,outlook):
    text,fig=analytic_answer(plan,s,metric,frame,date,dedup,flags,outlook)
    op=plan["operation"]
    if fig is not None and op not in ("brief","summary","detail","kpi"):
        if plan.get("depth")=="brief" and op.startswith("compare_"):
            text=text.split("\n\n")[0]
        if plan.get("depth")=="detail":
            if op.startswith("compare_"):
                text+=" The percentage uses the first period as the starting point. Matching days compare the same calendar dates."
            elif op=="forecast" and outlook is not None:
                text+=" We checked three methods against four earlier weeks and used the one with the smallest average error."
            elif op=="review":
                text+=" The check looks for daily totals that are far from the usual range. It cannot determine what caused them."
            elif op in ("sum","mean","min","max","median","trend"):
                extra,_=analytic_answer(dict(plan,operation="detail"),s,metric,frame,date,dedup,flags,outlook)
                if extra not in text:
                    text+="\n\n"+extra
    return text.strip(),fig
