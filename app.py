import os
import sys
import shutil
from html import escape
from advice import business_plan, definition, actions, prioritize, advice_for
from narration import dashboard_dialogue, listener_dialogue
from visuals import chart_plan, render
from insights import explain, plan_for, style
from pathlib import Path
import subprocess

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis import clean, anomalies, forecast, evidence
from browser_voice import windows_playback
from podcast import episode, speech, validate

st.set_page_config(page_title="DataCast", layout="wide", initial_sidebar_state="expanded")
st.title("DataCast")
def read_table(upload):
    upload.seek(0)
    if hosted and upload.size > 15 * 1024 * 1024:
        raise ValueError("The public demo accepts files up to 15 MB.")
    if upload.name.lower().endswith(".xlsx"):
        if hosted:
            from zipfile import ZipFile, BadZipFile
            try:
                with ZipFile(upload) as archive:
                    if sum(info.file_size for info in archive.infolist()) > 50000000:
                        raise ValueError("This workbook is too large for the public demo.")
            except BadZipFile as exc:
                raise ValueError("The workbook is unreadable.") from exc
            upload.seek(0)
        frame = pd.read_excel(upload, engine="openpyxl")
    else:
        frame = pd.read_csv(upload)
    frame.columns = [str(c).strip() for c in frame.columns]
    if frame.empty or len(frame.columns) < 2 or frame.columns.str.casefold().duplicated().any():
        raise ValueError("Use distinct headers, at least two columns and one data row.")
    return frame


hosted = os.getenv("DATACAST_HOSTED") == "1" or (sys.platform.startswith("linux") and not shutil.which("ollama"))
with st.sidebar:
    if hosted:
        st.info("Public demo. Use sample or non-confidential data only. This version uses verified scripts and offline speech.")
    files = st.file_uploader("Upload CSV or Excel files", type=["csv", "xlsx"],
                             accept_multiple_files=True, help="Select several files at once. Excel uses the first sheet.")
    retail = not files and st.selectbox("Example", ["UCI Online Retail II", "Synthetic sales"]) == "UCI Online Retail II"
    source = Path(__file__).with_name("retail.csv" if retail else "example.csv")
    if hosted and sum(f.size for f in files)>15*1024*1024:
        st.error("The public demo accepts up to 15 MB combined.")
        st.stop()
    tables = {}
    combined = False
    selected = source.name
    if files:
        for i, upload in enumerate(files, 1):
            try:
                tables[f"{i}. {upload.name}"] = read_table(upload)
            except Exception as exc:
                st.error(f"{upload.name} could not be read. {exc}")
                st.stop()
        first = next(iter(tables.values()))
        if len(tables) > 1:
            headers = dict(zip(first.columns.str.casefold(), first.columns))
            compatible = all(set(t.columns.str.casefold()) == set(headers) for t in tables.values())
            if compatible:
                combined = st.radio("Analysis", ["Individual", "Combine"], horizontal=True) == "Combine"
            else:
                st.info("Headers differ. Choose a file to analyse, or align the headers to combine them.")
        if combined:
            selected = tuple(tables)
            for frame in tables.values():
                frame.columns = [headers[c.casefold()] for c in frame.columns]
            df = pd.concat(tables.values(), ignore_index=True)
            st.write(f"{len(tables)} files · {len(df):,} rows")
            st.write("Combine only matching units. Overlapping dates are summed.")
            repeat = int(df.duplicated().sum())
            if repeat:
                st.warning(f"{repeat:,} repeated rows. Review before removing identical rows.")
        else:
            selected = st.selectbox("Active file", list(tables))
            df = tables[selected]
    else:
        df = pd.read_csv(source)
        if retail:
            st.markdown("[D. Chen, UCI (2012)](https://doi.org/10.24432/C5CG6D) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)")
            st.write("Daily gross sales in GBP. Excludes cancellations, nonpositive lines and the partial final day. No qualifying records count as zero recorded sales.")
        st.download_button("Download example", source.read_bytes(), source.name)
    if df.empty or len(df.columns) < 2:
        st.error("Provide at least two columns and one row.")
        st.stop()
    date = st.selectbox("Date column", df.columns, index=list(df).index("dteday") if "dteday" in df else 0)
    options = [c for c in df if c != date]
    metric = st.selectbox("Value to sum per day", options, index=options.index("cnt") if "cnt" in options else 0)
    dedup = st.checkbox("Remove identical rows", value=not files)
    ai = False if hosted else st.checkbox("Use local Qwen", True)

try:
    if combined:
        summaries = []
        for name, frame in tables.items():
            try:
                daily, discarded, bad = clean(frame, date, metric, dedup)
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
            summaries.append({"File": name, "Rows": len(frame), "Invalid pairs": bad,
                              "First day": daily.index.min().date(), "Last day": daily.index.max().date(),
                              "Total": daily.sum(), "Daily average": daily.mean()})
        with st.expander("Compare files"):
            st.dataframe(pd.DataFrame(summaries), hide_index=True, use_container_width=True)
            if dedup:
                st.write("Individual totals remove repeats within each file. Combined totals also remove repeats across files.")
    s, removed, invalid = clean(df, date, metric, dedup)
    if retail:
        observed = s.loc[:"2011-12-08"]
        s = observed.asfreq("D", fill_value=0)
    flags, outlook = anomalies(s), forecast(s)
except (ValueError, OverflowError) as error:
    st.error(str(error))
    st.stop()

def verified_facts():
    items = evidence(s, flags, outlook)
    if combined:
        items["overview"] = f"This analysis combines {len(tables)} files. " + items["overview"]
    if retail:
        items["overview"] = "This is historical UK online retail data from December 2009 through December 2011. We are discussing recorded gross sales in pounds, before returns. Days without sales records count as zero. " + items["overview"]
    if outlook:
        future = outlook[0]
        items["forecast"] = f"For {future.index[0]:%B %d, %Y} through {future.index[-1]:%B %d, %Y}, this is a projection only. " + items["forecast"]
    return items


facts = verified_facts()
st.text(f"{metric}   /   {s.index[0]:%d %b %Y} to {s.index[-1]:%d %b %Y}")
metrics = [("Total", f"{s.sum():,.2f}"), ("Daily average", f"{s.mean():,.2f}"),
           ("Peak day total", f"{s.max():,.2f}"), ("Days observed", f"{len(s):,}")]
cards = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in metrics)
st.html("""
<style>
.dc-stats {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,215px),1fr));gap:14px;margin:0 0 8px}
.dc-stats div {container-type:inline-size;min-width:0;padding:18px 20px;background:linear-gradient(130deg,#191d20,#121416);border:1px solid #30363a;border-radius:16px}
.dc-stats dt {color:#bec7ce;font:500 14px/1.5 system-ui;margin:0 0 10px;white-space:normal}
.dc-stats dd {color:#f6f8fa;font:600 clamp(18px,10.8cqw,31px)/1.3 system-ui;font-variant-numeric:tabular-nums;letter-spacing:-.035em;margin:0;white-space:normal;overflow-wrap:anywhere}
.dc-stats div:first-child {border-color:#335b56;background:linear-gradient(130deg,#142b28,#121a19)}
.dc-stats div:first-child dd {color:#91dfcf}
</style>
<dl class="dc-stats">""" + cards + "</dl>")

main, patterns, ask, recommendations, detail = st.tabs(["Daily trend", "Patterns", "Ask your data", "Recommendations", "Data review"])
options_for_action = actions(s,metric,flags,retail)

def ordered_actions(rows, index):
    return [rows[index]] + [row for i,row in enumerate(rows) if i!=index]


def describe_question(plan):
    if plan["operation"]=="concept":
        return definition(plan, retail), None
    if plan["operation"]=="advice":
        rows, intro = advice_for(plan,s,metric,flags,retail)
        if not rows:
            return intro, None
        items = ordered_actions(rows,plan.get("priority",0))
        return intro+" "+" ".join(note+" "+step for _,note,step in items[:2]), None
    if plan["operation"]=="visual":
        text, plots = render(plan,s,metric,df,date,dedup,flags,outlook)
        return text, plots or None
    return explain(plan, s, metric, df, date, dedup, flags, outlook)


with ask:
    with st.form("questions"):
        query = st.text_input("Question", placeholder="What would you like to know?", max_chars=1000)
        submitted = st.form_submit_button("Ask")
    scope = (selected, "insights-v3", tuple(getattr(f,"file_id",f.name) for f in files), dedup, metric, date, tuple(s.index), tuple(s.values))
    if st.session_state.get("scope") != scope:
        st.session_state.scope = scope
        st.session_state.answers = []
    if submitted and query.strip():
        question = query.strip()
        with st.spinner("Interpreting the question"):
            previous = st.session_state.answers[0][3] if st.session_state.answers else None
            plan = business_plan(question) or chart_plan(question, previous, df, date, metric) or plan_for(question, s, metric, facts, ai, df, date, previous)
            if plan["operation"]=="advice" and ai:
                rows, _ = advice_for(plan,s,metric,flags,retail)
                if rows:
                    plan["priority"],plan["ranked"]=prioritize(rows,question)
            plan["retail"] = retail
            result, _ = describe_question(plan)
        dialogue = [("Host", "listener", question), ("Analyst", "listener", result)]
        with st.spinner("Voicing your question and answer"):
            try:
                clip = speech(dialogue)
            except (OSError, subprocess.SubprocessError):
                clip = None
        st.session_state.answers = [(question, result, clip, plan)] + st.session_state.answers[:4]
    for i, entry in enumerate(st.session_state.answers):
        question, result = entry[:2]
        with st.container(border=True):
            st.html("<strong>" + escape(question) + "</strong>")
            st.html("<div style='line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere'>" + escape(result) + "</div>")
            _, figure = describe_question(entry[3])
            if figure is not None:
                plots = figure if isinstance(figure,list) else [style(figure)]
                for j, plot in enumerate(plots):
                    st.plotly_chart(plot, use_container_width=True, theme=None, key=f"reply-{i}-{j}")
            if len(entry) >= 3 and entry[2]:
                if hosted:
                    windows_playback([("Host", "listener", question), ("Analyst", "listener", result)])
                st.audio(entry[2], format="audio/wav", autoplay=bool(not hosted and submitted and query.strip() and i == 0))
            else:
                st.warning("Audio unavailable. Submit the question again to retry.")

with main:
    chart = go.Figure()
    chart.add_scatter(x=s.index, y=s, name="Observed", line_color="#79CEC4",
                      mode="lines" if len(s)>1 else "markers")
    if retail:
        gaps = s.index.difference(observed.index)
        chart.add_scatter(x=gaps, y=s.loc[gaps], mode="markers", name="No sales records",
                          marker=dict(symbol="x", size=6, color="#B0B7BC"))
    if flags is not None and len(flags):
        chart.add_scatter(x=flags.index, y=flags.Total, name="Flagged", mode="markers",
                          marker=dict(symbol="diamond", size=10, color="#F0AC70"))
    if outlook:
        future, scores, name = outlook
        chart.add_scatter(x=future.index, y=future, name="Forecast", mode="lines+markers",
                          line=dict(dash="dash", color="#C7B4FF"))
    chart.update_layout(template="plotly_dark", paper_bgcolor="#08090A", plot_bgcolor="#08090A", font_color="#F2F3F4", height=315, margin=dict(t=4,b=4,l=4,r=4), legend_orientation="h", yaxis_title="Daily total")
    st.plotly_chart(chart, use_container_width=True, theme=None)
    if outlook:
        st.write(f"{future.index[0]:%d %b %Y} to {future.index[-1]:%d %b %Y} · {future.sum():,.2f} estimated by {name}")
        with st.expander("Forecast validation"):
            st.write("Daily mean absolute error by validation week. Each model trains only on earlier days. Lowest four-week mean wins.")
            report = scores.copy()
            report.loc["Mean"] = scores.mean()
            st.dataframe(report.round(2), use_container_width=True)
            st.dataframe(future.rename("Estimate"))
    else:
        st.write("Forecast requires 42 or more consecutive daily totals without gaps.")
with patterns:
    def show_pattern(fig, title, ylabel):
        st.markdown(f"**{title}**")
        fig.update_layout(template="plotly_dark", paper_bgcolor="#08090A", plot_bgcolor="#08090A",
                          font_color="#F2F3F4", height=300, margin=dict(l=8,r=12,t=10,b=8),
                          yaxis_title=ylabel, showlegend=False)
        fig.update_yaxes(gridcolor="#262C30", automargin=True, zerolinecolor="#596469")
        fig.update_xaxes(showgrid=False, automargin=True)
        st.plotly_chart(fig, theme=None, use_container_width=True)

    monthly = s.groupby(s.index.to_period("M")).agg(["sum", "size"])
    partial = monthly["size"] < monthly.index.days_in_month
    bars = go.Figure(go.Bar(
        x=monthly.index.to_timestamp(), y=monthly["sum"], customdata=monthly["size"],
        marker=dict(color="#79CEC4", pattern_shape=["/" if v else "" for v in partial]),
        hovertemplate="%{x|%B %Y}<br>Total: %{y:,.2f}<br>Days included: %{customdata}<extra></extra>"))
    bars.update_xaxes(type="date", tickformat="%b %Y", nticks=8)
    show_pattern(bars, "Monthly totals" + (" · Stripes indicate partial months" if partial.any() else ""), "Total")

    left, right = st.columns(2)
    with left:
        week = s.groupby(s.index.dayofweek).agg(["mean", "size"])
        labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        days = go.Figure(go.Bar(
            x=[labels[i] for i in week.index], y=week["mean"], customdata=week["size"],
            marker_color="#C7B4FF", hovertemplate="%{x}<br>Mean: %{y:,.2f}<br>Days: %{customdata}<extra></extra>"))
        show_pattern(days, "Average by weekday", "Daily average")
    with right:
        dist = go.Figure(go.Histogram(x=s, nbinsx=24, marker_color="#F0AC70",
                         hovertemplate="Daily total: %{x}<br>Days: %{y}<extra></extra>"))
        dist.update_layout(bargap=0.06, xaxis_title="Daily total")
        show_pattern(dist, "Distribution of daily totals", "Number of days")

with detail:
    st.write(f"{len(df):,} rows · {removed:,} duplicates removed · {invalid:,} invalid pairs excluded")
    if retail:
        import json
        st.write("Source processing")
        st.json(json.loads(source.with_name("source.json").read_text()))
        st.write(f"{len(s) - len(observed)} calendar days without qualifying sales lines. Missing records may reflect coverage gaps.")
    st.dataframe(s.describe().rename("Daily totals"), use_container_width=True)
    st.dataframe(s.rename("Daily total"), use_container_width=True)
    if flags is not None:
        st.write(f"Isolation Forest flagged {len(flags)} days for review.")
        st.dataframe(flags, use_container_width=True)
    else:
        st.write("Anomaly detection needs 14 days and three distinct totals.")
    st.download_button("Download daily totals", s.rename("total").to_csv(), "daily.csv")

with recommendations:
    rank_key=(scope,ai)
    if st.session_state.get("rank_key")!=rank_key:
        st.session_state.rank_key=rank_key
        st.session_state.priority=(0,False)
    if ai and len(options_for_action)>1:
        if st.button("Prioritize with local AI"):
            with st.spinner("Reviewing the evidence"):
                st.session_state.priority=prioritize(options_for_action,"Which action should we take first?")
            if not st.session_state.priority[1]:
                st.info("AI prioritization was unavailable. Showing the data checks in their original order.")
    priority,ranked=st.session_state.priority
    if ranked:
        st.write("Local Qwen selected the first priority.")
    priorities=ordered_actions(options_for_action,priority)
    for title,note,action in priorities:
        with st.container(border=True):
            st.markdown("**"+title+"**")
            st.html("<p>"+escape(note)+"</p>")
            st.write(action)

listener = None
latest = st.session_state.answers[0][3] if st.session_state.answers else None
if latest and (latest["operation"] in ("concept","advice") or describe_question(latest)[1] is not None) and st.checkbox("Include latest question and answer in the podcast", value=True):
    listener = st.session_state.answers[0][:2]
key = ("recommendations", priority, scope, tuple(facts.items()), ai, listener)
if st.button("Generate podcast", type="primary"):
    with st.spinner("Preparing dialogue and audio"):
        turns, status = episode(facts, ai)
        validate(turns, verified_facts())
        turns = dashboard_dialogue(turns, s, monthly, partial, week, flags, metric)
        if not listener or latest["operation"]!="advice":
            who,topic,line=turns[-1]
            title,reason,action=priorities[0]
            turns[-1]=(who,topic,line+" My recommendation is to "+title.lower()+". "+reason+" "+action)
        if listener:
            requested, response = listener
            entry = st.session_state.answers[0]
            plan = entry[3] if len(entry)>3 else None
            verified, charts = describe_question(plan)
            if response == verified:
                response = listener_dialogue(response, charts)
                turns.extend([("Host", "listener", requested), ("Analyst", "listener", response)])
        try:
            wav = speech(turns)
        except (OSError, subprocess.SubprocessError):
            wav = None
        st.session_state.result = key, turns, status, wav

if "result" in st.session_state and st.session_state.result[0] == key:
    _, turns, status, wav = st.session_state.result
    transcript = "Daily totals: " + metric + "\n\n" + "\n\n".join(f"{who}: {line}" for who, _, line in turns)
    st.write(status)
    if wav:
        if hosted:
            windows_playback(turns)
        st.audio(wav, format="audio/wav")
        st.download_button("Download audio", wav, "episode.wav", "audio/wav")
    else:
        st.error("Audio generation failed. The transcript is still available.")
    st.download_button("Download transcript", transcript, "episode.txt", "text/plain")
    with st.expander("Transcript"):
        st.text_area("Episode text", transcript, height=320, disabled=True, label_visibility="collapsed")
