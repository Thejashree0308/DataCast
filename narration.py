"""Describe plotted values for listeners who cannot see the screen."""
import re
import pandas as pd


def spoken(key):
    text = str(key)
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?( 00:00:00)?", text):
        try:
            return pd.Timestamp(text).strftime("%B %Y" if len(text)==7 else "%d %B %Y")
        except ValueError:
            pass
    return text[:80]


def describe_plot(fig):
    if not fig.data:
        return ""
    t = fig.data[0]
    kind = t.type
    if kind == "pie":
        name = "donut" if t.hole else "pie"
        total = sum(t.values)
        i = max(range(len(t.values)),key=t.values.__getitem__)
        return (f"Each slice of the {name} chart shows a share of the displayed total. "
                f"The largest slice, {spoken(t.labels[i])}, accounts for about {100*t.values[i]/total:.1f} percent.") if total else ""
    if kind == "bar":
        if fig.layout.barmode == "stack":
            return "Each color in the stacked bar represents a different group. Compare the lengths of matching colors to see how that group changes."
        if len(fig.data)>1:
            return "The bars sit side by side so you can compare the groups in each period. Longer bars mean larger values."
        return "Each bar represents one group. The longer the bar, the larger its value."
    if kind in ("scatter","scattergl"):
        if t.mode == "markers" and kind=="scattergl":
            axes=fig.layout
            x=axes.xaxis.title.text or "the horizontal measure"
            y=axes.yaxis.title.text or "the vertical measure"
            guide=f"Each dot is one record. Moving right means more {x}, and moving up means more {y}."
            if t.marker.size is not None:
                guide+=" Larger bubbles represent larger values of the size measure."
            pairs=pd.DataFrame({"a":t.x,"b":t.y}).dropna()
            if len(pairs)>=3 and pairs.a.nunique()>1 and pairs.b.nunique()>1:
                r=pairs.a.corr(pairs.b)
                guide+=(" Higher values of one tend to go with higher values of the other." if r>.5 else
                        " Higher values of one tend to go with lower values of the other." if r<-.5 else
                        " The dots show no strong straight-line relationship.")
            return guide
        if t.mode == "markers":
            return "Each dot pairs two values. Dots that cluster together show similar observations."
        if any(x.name=="Estimate" for x in fig.data):
            return "The solid line shows recorded values. The dashed line shows what might happen next."
        if any(x.name=="Unusual" for x in fig.data):
            return "The diamonds mark days that stood out from the rest of the history."
        if len(fig.data)>1:
            return "Follow each line separately. Where the lines are farther apart, the gap between their values is larger."
        if t.stackgroup:
            return "Each colored band represents a group. A thicker band means a larger contribution."
        guide = "The line rises when the value goes up and falls when it goes down."
        if len(t.y)>1 and pd.notna(t.y[0]) and pd.notna(t.y[-1]):
            guide+=f" It starts at {t.y[0]:,.2f} for {spoken(t.x[0])} and ends at {t.y[-1]:,.2f} for {spoken(t.x[-1])}."
        return guide
    if kind in ("histogram","box","violin"):
        values=pd.Series(t.x if kind=="histogram" else t.y).dropna()
        guide={"histogram":"Taller bars show where more values fall within the same range.",
               "box":"The box contains the middle half of the values. The line inside marks the middle value.",
               "violin":"Wider sections show where values are more concentrated."}[kind]
        return guide+(f" Across all the observations, the middle value is {values.median():,.2f}." if len(values) else "")
    if kind=="heatmap":
        if t.zmin==-1:
            return "Each square compares two measures. Values near positive one mean they tend to move together. Values near negative one mean they tend to move in opposite directions."
        cells=[(val,i,j) for i,row in enumerate(t.z) for j,val in enumerate(row) if pd.notna(val)]
        if cells:
            val,i,j=max(cells)
            return f"Each square shows where a row and column meet. The highest value of {val:,.2f} occurs at {spoken(t.y[i])} and {spoken(t.x[j])}."
    return {"treemap":"Larger rectangles represent larger shares of the total.",
            "sunburst":"Wider slices represent larger shares of the total.",
            "scatterpolar":"The farther a point reaches from the center, the larger the value.",
            "funnel":"Wider sections show larger amounts. Read the labels to compare groups.",
            "waterfall":"Each step adds to or subtracts from the running total.",
            "choropleth":"Each country is shaded according to its value on the color scale.",
            "table":"Read across each row to match a group with its value.",
            "candlestick":"The body connects the opening and closing prices. The thin lines show the highest and lowest prices."}.get(kind,"")

def dashboard_dialogue(turns, s, monthly, partial, week, flags, metric):
    unit=" pounds" if "gbp" in metric.lower() else ""
    value=lambda n: f"{n:,.2f}{unit}"
    weekday=week["mean"].idxmax()
    day=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][weekday]
    hist=("The distribution chart groups similar daily totals together. Taller bars mean more days in that range. "
          f"The middle value was {value(s.median())}.")
    bars="Each bar in the monthly chart adds up the days in that month."
    if partial.any():
        bars+=" Striped bars cover only part of a month, so comparing them with full months can be misleading."
    full=monthly.loc[~partial,"sum"]
    if len(full)>1:
        bars+=f" Among complete months, {spoken(full.idxmax())} had the highest total at {value(full.max())}."
    days=(f"The weekday chart compares daily averages. {day} had the highest average at {value(week['mean'].max())}."
          if len(week)>1 and week['mean'].nunique()>1 else "")
    topics={topic for _,topic,_ in turns}
    extra={"overview":hist,
           "peak":("On the daily chart, higher points mean larger daily totals. "+bars),
           "change":days,
           "forecast":"The dashed line shows estimates. The solid line shows the history used to make them."}
    if flags is not None and len(flags):
        extra["review"]="The diamonds on the daily chart mark those days for a closer look."
    if "change" not in topics:
        extra["overview"]+=" "+days
    return [(who,topic,(line+" "+extra.get(topic,"")).strip() if who=="Analyst" else line)
            for who,topic,line in turns]


def listener_dialogue(response, charts):
    plots=charts if isinstance(charts,list) else [charts]
    guides=[describe_plot(fig) for fig in plots if fig is not None]
    return " ".join(dict.fromkeys([response]+[g for g in guides if g]))
