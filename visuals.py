"""Translate explicit visual requests to a bounded set of Plotly operations."""
import re
from html import escape

import pandas as pd
import plotly.graph_objects as go

from insights import normalize, name_for, period, style

KINDS = {
    "donut": r"doughnut|donut|ring chart",
    "pie": r"pie",
    "bar": r"bars?|columns? chart",
    "line": r"lines?|time series",
    "area": r"area",
    "scatter": r"scatter(?:\s*plot)?|point plot|dot plot",
    "bubble": r"bubbles?",
    "histogram": r"histograms?|frequency plot",
    "box": r"box(?:\s*plot)?|box and whisker",
    "violin": r"violin",
    "heatmap": r"heat\s*map|correlation matrix",
    "treemap": r"tree\s*map",
    "sunburst": r"sunburst",
    "radar": r"radar|spider|polar",
    "waterfall": r"waterfall",
    "funnel": r"funnel",
    "table": r"table",
    "candlestick": r"candlesticks?|ohlc",
    "map": r"choropleth|geographic map|world map",
}
PALETTE = ["#7BD3C1","#B9A6FF","#F3B375","#79B9EE","#DB8EA5","#9ECD72","#CAB076"]
PARTS = {"pie","donut","treemap","sunburst","radar","funnel"}


def mentioned(q, frame):
    hits = []
    for col in frame:
        word = re.escape(col.lower().replace("_"," "))
        match = re.search(r"\b"+word+r"\b",q.replace("_"," "))
        if match:
            hits.append((match.start(),col))
    return [c for _,c in sorted(hits)]


def chart_plan(question, previous, frame, date, metric):
    q = re.sub(r"(?<=[a-z])-(?=[a-z])"," ",normalize(question))
    kinds = [k for k,pattern in KINDS.items() if re.search(r"\b(?:"+pattern+r")\b",q)]
    if "heatmap" in kinds or "treemap" in kinds:
        kinds = [k for k in kinds if k!="map"]
    if not kinds and not re.search(r"\b(chart|plot|graph|visuali[sz]\w*|diagram)\b", q):
        return None
    if re.search(r"\b(forecast\w*|predict\w*|projection\w*|anomal\w*|unusual|outliers?|flagged|next week)\b",q):
        source="forecast" if re.search("forecast|predict|projection|next week",q) else "review"
    else:
        source=None
    if re.search(r"gantt|sankey|network|chord|parallel coordinates|3d|gauge",q):
        return {"operation":"visual","error":"I cannot draw that chart reliably from this view."}
    dates = re.findall(r"\b\d{4}(?:-\d{2}){0,2}\b",q)
    columns = [c for c in mentioned(q,frame) if c!=date]
    unit = next((k for k in ("weekday","quarter","month","week","year","day")
                 if re.search(r"\b"+k+r"(?:s|ly)?\b",q)),None)
    if "daily" in q:
        unit="day"
    if "annual" in q:
        unit="year"
    agg = next((op for op,pat in [("mean","means?|averages?|avg"),("median","median"),
                ("max","maximum|max"),("min","minimum|min"),("count","number of rows|row count")]
                if re.search(r"\b(?:"+pat+r")\b",q)),None)
    if re.search(r"\b(day of (?:the )?week|weekdays)\b",q):
        unit="weekday"
    if re.search(r"\b(by|per)\s+[a-z]",q) and not unit and not columns and not re.search(r"\b(by|per)\s+(date|time|value|sales|size|period)\b",q):
        return {"operation":"visual","error":"I could not identify that grouping in the available columns."}
    if previous and not source and not dates and not unit and not columns and not agg and not re.search(r"\b(profit|cost|region|country|product|customer|category|temperature|weather|gender|margin|sales|rentals)\b",q) and previous.get("operation")!="missing":
        if previous["operation"]=="visual" and not previous.get("error") and kinds:
            return dict(previous,kinds=kinds,horizontal="horizontal" in q,stacked="stack" in q)
        dates=previous.get("periods",previous.get("dates",[]))
        if not dates and previous.get("start_date"):
            dates=[previous["start_date"],previous["end_date"]]
            q+=" from "
        unit={"monthly":"month","weekdays":"weekday"}.get(previous["operation"])
        if previous.get("field"):
            columns=[previous["field"]]
        agg={"compare_means":"mean","compare_max":"max","compare_min":"min","mean":"mean","median":"median"}.get(previous["operation"])
        if previous.get("mean"):
            agg="mean"
    if "map" in kinds:
        columns += [c for c in frame if c.lower()=="country" and c not in columns]
    for term in re.findall(r"\b(profit|margin|cost|region|country|product|customer|category|gender|temperature|weather)\b",q):
        if not any(term in c.lower() for c in columns+[metric]):
            return {"operation":"visual","error":f"This dataset has no {term} field for the chart."}
    if not source and previous and not dates and not unit and not columns:
        source=previous.get("operation") if previous.get("operation") in ("review","forecast") else None
    if not kinds and source:
        return None
    if not kinds:
        kinds=["bar" if unit or columns or len(dates)==2 else "line"]
    limit=re.search(r"\b(top|bottom)\s+(\d+)",q)
    return dict(operation="visual",kinds=kinds,source=source,dates=dates,columns=columns,unit=unit,agg=agg or "sum",
                horizontal="horizontal" in q,stacked="stack" in q,correlation="correlat" in q,
                limit=min(int(limit[2]),100) if limit else None,low=bool(limit and limit[1]=="bottom"),
                continuous=bool(re.search(r"\b(from|through|to|until)\b",q)))


def time_groups(index, unit):
    if unit=="weekday":
        return index.dayofweek
    return index.to_period({"day":"D","week":"W","month":"M","quarter":"Q","year":"Y"}[unit])


def render(plan, s, metric, frame, date, dedup, flags=None, outlook=None):
    if plan.get("error"):
        return plan["error"],[]
    dates=plan["dates"]
    source=plan.get("source")
    selected=s
    if source:
        if plan["columns"] and plan["columns"]!=[metric]:
            return "The forecast and unusual days are available only for the selected measure.",[]
        if source=="forecast":
            if outlook is None:
                return "There is too little consistent history for a reliable forecast.",[]
            selected=outlook[0]
        else:
            if flags is None or flags.empty:
                return "There are no flagged days to display.",[]
            selected=flags.Total.sort_index()
        s=selected
        frame=pd.DataFrame({date:s.index,metric:s.values})
        dedup=False
    compare=len(dates)>1 and not plan["continuous"]
    if dates:
        chunks=[period(s,d) for d in dates]
        if (len(dates)>2 and not compare) or any(x.empty for x in chunks):
            return "The requested dates do not all have records in this dataset.",[]
        selected=pd.concat(chunks) if compare else s.loc[chunks[0].index[0]:chunks[-1].index[-1]]
    if selected.empty or selected.index.has_duplicates:
        return "The requested dates overlap or do not form a valid range.",[]
    raw=frame.drop_duplicates() if dedup else frame
    when=pd.to_datetime(raw[date].astype(str),format="mixed",errors="coerce",utc=True).dt.tz_localize(None).dt.normalize()
    raw=raw.loc[when.isin(selected.index)].copy()
    named=plan["columns"]
    numeric=[c for c in raw if c!=date and pd.api.types.is_numeric_dtype(raw[c])]
    nums=[c for c in named if c in numeric or c==metric]
    groups=[c for c in named if c not in nums]
    value=nums[0] if nums else metric
    agg=plan["agg"]
    label=name_for(value)
    if "gbp" in value.lower():
        label+=" in pounds"
    wording={"mean":"daily average" if not groups else "average","sum":"total","min":"minimum","max":"maximum","median":"median","count":"count"}[agg]
    unit=plan["unit"]
    raw[value]=pd.to_numeric(raw[value],errors="coerce")
    raw=raw.loc[raw[value].abs()<1e18]
    if raw.empty:
        return "There are no usable numbers for that chart in this period.",[]
    daily=selected if value==metric else raw[value].groupby(when.loc[raw.index]).sum()
    figures=[]
    notes=[]
    if source=="forecast":
        notes.append("These are estimates for the next seven days. Actual results may differ.")
    if source=="review":
        notes.append("Only days flagged as unusual are included.")
    if groups and raw[groups[0]].nunique()>200 and not plan["limit"]:
        return "There are over 200 groups. A single chart would hide most labels.",[]
    if dates and (compare or len(dates)==1) and any(len(chunk)<(chunk.index[0].days_in_month if len(token)==7 else 365+int(chunk.index[0].is_leap_year) if len(token)==4 else 1) for token,chunk in zip(dates,chunks)):
        notes.append("Some periods are incomplete. The chart uses only the available days.")
    if compare and not groups and not unit:
        grouped=pd.Series([period(daily,d).agg(agg) for d in dates],index=dates)
        category="period"
    elif groups:
        grouped=raw.groupby(groups[0],observed=True)[value].agg(agg)
        category=groups[0]
    else:
        if not unit:
            unit="month" if len(daily)>31 and any(k in PARTS or k=="bar" for k in plan["kinds"]) else "day"
        grouped=daily.groupby(time_groups(daily.index,unit)).agg(agg)
        if unit=="weekday":
            grouped.index=[["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][i] for i in grouped.index]
        category=unit
    grouped=grouped.dropna()
    if grouped.empty:
        return "No groups contain values for that period.",[]
    if plan["limit"]:
        grouped=grouped.sort_values(ascending=plan["low"]).head(plan["limit"])
    title=f"{label} by {category}"
    if agg!="sum":
        title=f"{wording.capitalize()} of {title}"
    if source:
        title=("Estimated " if source=="forecast" else "Unusual days: ")+title
    labels=grouped.index.astype(str).tolist()
    vals=grouped.tolist()
    for kind in plan["kinds"]:
        heading=title
        fig=go.Figure()
        if kind=="heatmap":
            if plan["correlation"]:
                cols=nums or numeric
                if len(cols)<2:
                    notes.append("A correlation heatmap needs two or more numeric columns.")
                    continue
                matrix=raw[cols].corr()
                heading="How numeric fields move together"
                fig.add_heatmap(z=matrix.values,x=cols,y=cols,zmin=-1,zmax=1,colorscale="RdBu")
            else:
                if len(groups)>=2 and raw[groups[0]].nunique()*raw[groups[1]].nunique()>10000:
                    notes.append("There are too many combinations to display a readable heatmap.")
                    continue
                if len(groups)>=2:
                    matrix=raw.pivot_table(index=groups[0],columns=groups[1],values=value,aggfunc=agg,observed=True)
                    heading=f"{label} by {groups[0]} and {groups[1]}"
                elif groups:
                    by=time_groups(pd.DatetimeIndex(when.loc[raw.index]),unit or "month")
                    matrix=raw.groupby([groups[0],by],observed=True)[value].agg(agg).unstack()
                    matrix.columns=matrix.columns.astype(str)
                    heading=f"{label} by {groups[0]} and {unit or 'month'}"
                else:
                    matrix=daily.groupby([daily.index.strftime("%Y-%m"),daily.index.dayofweek]).agg(agg).unstack()
                    matrix.columns=[["Mon","Tue","Wed","Thu","Fri","Sat","Sun"][i] for i in matrix.columns]
                    heading=f"{label} by month and weekday"
                fig.add_heatmap(z=matrix.values,x=list(matrix.columns),y=list(matrix.index),colorscale="Viridis",hoverongaps=False)
        elif kind in ("box","violin","histogram"):
            dist=raw[value] if groups else daily
            heading=f"Distribution of {label.lower()}"
            if kind=="histogram":
                fig.add_histogram(x=dist,marker_color=PALETTE[0])
                fig.update_yaxes(title="Rows" if groups else "Days")
            else:
                split=raw[groups[0]].astype(str) if groups else time_groups(daily.index,unit).astype(str) if unit and unit!="day" else None
                trace=go.Box if kind=="box" else go.Violin
                fig.add_trace(trace(x=split,y=dist,marker_color=PALETTE[0]))
        elif kind in ("scatter","bubble") and (nums or len(numeric)>1):
            cols=nums or numeric
            if len(cols)<2:
                fig.add_scatter(x=daily.index,y=daily,mode="markers")
                heading=label+" by date"
            else:
                marker=dict(color=PALETTE[0],opacity=.7)
                if kind=="bubble" and len(cols)>2:
                    sizes=raw[cols[2]]
                    if (sizes<0).any() or not sizes.max()>0:
                        notes.append("Bubble sizes need nonnegative values and at least one positive value.")
                        continue
                    marker.update(size=sizes.fillna(0),sizemode="area",sizeref=2*sizes.max()/42**2)
                elif kind=="bubble":
                    notes.append("A size column was missing, so the points have equal sizes.")
                fig.add_scattergl(x=raw[cols[0]],y=raw[cols[1]],mode="markers",marker=marker)
                fig.update_layout(xaxis_title=escape(cols[0]),yaxis_title=escape(cols[1]))
                heading=f"{cols[1]} against {cols[0]}"
        elif kind in PARTS:
            if min(vals)<0 or sum(vals)<=0:
                notes.append(f"A {kind} chart needs nonnegative amounts with a positive total. Here are the values as bars.")
                fig.add_bar(x=labels,y=vals)
            else:
                if len(vals)>12 and kind in ("pie","donut"):
                    best=grouped.nlargest(11)
                    keys=best.index.astype(str).tolist()+["Remaining groups"]
                    amounts=best.tolist()+[grouped.sum()-best.sum()]
                else:
                    keys,amounts=labels,vals
                if kind in ("pie","donut"):
                    fig.add_pie(labels=keys,values=amounts,hole=.54 if kind=="donut" else 0,sort=False,textinfo="label+percent",showlegend=False)
                elif kind in ("treemap","sunburst"):
                    trace=go.Treemap if kind=="treemap" else go.Sunburst
                    fig.add_trace(trace(labels=keys,values=amounts,parents=[""]*len(keys)))
                elif kind=="radar":
                    fig.add_scatterpolar(theta=keys+[keys[0]],r=amounts+[amounts[0]],fill="toself")
                else:
                    fig.add_funnel(y=keys,x=amounts)
        elif kind=="table":
            fig.add_table(header=dict(values=[escape(category),escape(label)],fill_color="#285357"),
                          cells=dict(values=[labels,vals],fill_color="#22272A",format=[None,",.2f"]))
        elif kind=="candlestick":
            lookup={c.lower():c for c in raw}
            if not all(k in lookup for k in ("open","high","low","close")):
                notes.append("Candlesticks need opening, high, low and closing values. These columns are missing.")
                continue
            fig.add_candlestick(x=raw[date],**{k:raw[lookup[k]] for k in ("open","high","low","close")})
            heading="Open, high, low and close"
        elif kind=="map":
            if not groups or groups[0].lower()!="country":
                notes.append("A world map needs a country column.")
                continue
            fig.add_choropleth(locations=labels,locationmode="country names",z=vals,colorscale="Viridis")
        elif kind=="waterfall":
            fig.add_waterfall(x=labels,y=vals)
            heading="Cumulative changes in "+label.lower()
        elif kind in ("bar","line","area"):
            if (plan["stacked"] or unit or len(nums)>1) and (groups or len(nums)>1):
                if groups and raw[groups[0]].nunique()>40:
                    notes.append("Too many series to show together.")
                    continue
                by=time_groups(pd.DatetimeIndex(when.loc[raw.index]),unit or "month")
                matrix=(raw.groupby([by,groups[0]],observed=True)[value].agg(agg).unstack() if groups
                        else raw.groupby(by)[nums].agg(agg))
                for col in matrix:
                    x=matrix.index.astype(str).tolist()
                    if kind=="bar":
                        if plan["horizontal"]:
                            fig.add_bar(y=x,x=matrix[col],orientation="h",name=str(col))
                        else:
                            fig.add_bar(x=x,y=matrix[col],name=str(col))
                    else:
                        fig.add_scatter(x=x,y=matrix[col],name=str(col),mode="lines+markers",
                                        stackgroup="series" if kind=="area" and plan["stacked"] else None,
                                        fill="tozeroy" if kind=="area" and not plan["stacked"] else None)
                fig.update_layout(barmode="stack" if plan["stacked"] else "group")
                heading=f"{wording.capitalize()} by {unit or 'month'} and {groups[0] if groups else 'measure'}"
            elif kind!="bar":
                fig.add_scatter(x=labels,y=vals,mode="lines+markers",fill="tozeroy" if kind=="area" else None)
            elif plan["horizontal"]:
                fig.add_bar(x=vals,y=labels,orientation="h")
                fig.update_yaxes(type="category")
            else:
                fig.add_bar(x=labels,y=vals)
                fig.update_xaxes(type="category")
        else:
            mode="markers" if kind in ("scatter","bubble") or len(labels)==1 else "lines+markers"
            fig.add_scatter(x=labels,y=vals,mode=mode,fill="tozeroy" if kind=="area" else None)
        fig.update_layout(title=escape(heading),colorway=PALETTE)
        style(fig)
        fig.update_layout(height=390)
        figures.append(fig)
    if figures:
        def readable(key):
            if category in ("month","period") and re.fullmatch(r"\d{4}-\d{2}",str(key)):
                return pd.Timestamp(str(key)+"-01").strftime("%B %Y")
            return str(key)
        if compare and category=="period" and all(k in PARTS or k in ("bar","line","area","table") for k in plan["kinds"]):
            for key,amount in grouped.items():
                notes.append(f"{readable(key)} recorded a {wording} of {amount:,.2f}.")
            if len(vals)==2:
                notes.append(f"The difference is {abs(vals[1]-vals[0]):,.2f}.")
        elif plan.get("depth")=="detail":
            notes.append(f"The lowest value was {grouped.min():,.2f} for {grouped.idxmin()}.")
        subject=label.lower()
        if len(nums)>1:
            subject=" and ".join(nums)
        if plan["correlation"]:
            subject="relationships between numeric columns"
        notes.insert(0,f"Showing {subject} from {selected.index.min():%d %b %Y} to {selected.index.max():%d %b %Y}.")
        if all(k in PARTS or k in ("line","bar","area","table") for k in plan["kinds"]) and not plan["stacked"] and not compare and not (groups and unit) and len(nums)<2:
            notes.append(f"The largest value is {grouped.max():,.2f} for {readable(grouped.idxmax())}.")
    return " ".join(notes),figures
