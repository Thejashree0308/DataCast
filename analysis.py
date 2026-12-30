import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import Ridge


def sample():
    rng = np.random.default_rng(42)
    day = np.arange(180)
    sales = 800 + 2 * day + 120 * np.cos(day * 2 * np.pi / 7) + rng.normal(0, 35, len(day))
    sales[[38, 103, 162]] += [850, -700, 920]
    df = pd.DataFrame(dict(date=pd.date_range("2025-01-01", periods=len(day)), sales=sales.round(2)))
    df = df.reindex(range(182))
    df.loc[180, "sales"] = 30
    df.loc[181] = [pd.Timestamp("2025-02-14"), np.nan]
    return pd.concat([df, df.iloc[:1]], ignore_index=True)


def clean(df, date, metric, deduplicate):
    if date == metric:
        raise ValueError("Select different date and value columns.")
    data = df.drop_duplicates() if deduplicate else df
    dates = pd.to_datetime(data[date].astype(str), format="mixed", errors="coerce", utc=True)
    values = pd.to_numeric(data[metric], errors="coerce")
    valid = dates.notna() & np.isfinite(values) & (values.abs() < 1e18)
    series = values[valid].groupby(dates[valid].dt.tz_localize(None).dt.normalize()).sum().sort_index()
    if series.empty:
        raise ValueError("No usable date and number pairs. Use ISO dates and plain numbers.")
    series.index.name = "date"
    return series.astype(float), len(df)-len(data), int((~valid).sum())


def anomalies(s):
    if len(s) < 14 or s.nunique() < 3:
        return None
    x = s.to_numpy().reshape(-1, 1)
    clf = IsolationForest(random_state=42, n_estimators=100, contamination="auto")
    score = -clf.fit(x).decision_function(x)
    return pd.DataFrame({"Total": s, "Unusualness": score}).loc[score > 0].sort_values("Unusualness", ascending=False)


def forecast(s):
    if len(s) < 42 or (s.index.to_series().diff().dropna() != pd.Timedelta(days=1)).any():
        return None

    def predict(y):
        t = np.arange(len(y)+7)
        x = np.column_stack([t / 7, np.eye(7)[t % 7]])
        return Ridge(alpha=1).fit(x[:-7], y).predict(x[-7:])

    y = s.to_numpy()
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    def smooth(train):
        model = ExponentialSmoothing(train, trend="add", seasonal="add", seasonal_periods=7,
                                     initialization_method="heuristic" if len(train)>=18 else "estimated")
        return model.fit(smoothing_level=.25, smoothing_trend=.02,
                         smoothing_seasonal=.15, optimized=False).forecast(7)

    methods = {"Repeat last week": lambda train: train[-7:], "Ridge": predict, "Holt-Winters": smooth}
    rows = {}
    for stop in range(len(y)-28, len(y), 7):
        train, actual = y[:stop], y[stop:stop+7]
        rows[str(s.index[stop].date())] = {
            key: float(np.mean(np.abs(actual-method(train)))) for key, method in methods.items()}
    scores = pd.DataFrame.from_dict(rows, orient="index")
    winner = scores.mean().idxmin()
    idx = pd.date_range(s.index[-1]+pd.Timedelta(days=1), periods=7)
    return pd.Series(methods[winner](y), index=idx), scores, winner


def evidence(s, flags, outlook):
    facts = {"overview": f"Across {len(s)} recorded days, the total was {s.sum():,.2f}. The daily average was {s.mean():,.2f}.",
             "peak": f"The highest daily total was {s.max():,.2f} on {s.idxmax():%B %d, %Y}."}
    if len(s) >= 14 and (s.index[-1]-s.index[-14]).days == 13:
        a, b = s.iloc[-14:-7].sum(), s.iloc[-7:].sum()
        facts["change"] = f"The latest week totaled {b:,.2f}, compared with {a:,.2f} the week before."
        if a > 0:
            facts["change"] += f" The percentage change was {(b-a)/a:+.2%}."
    if flags is not None:
        facts["review"] = f"Isolation Forest flagged {len(flags)} unusual daily totals. A flag alone does not prove an error."
        if len(flags):
            facts["review"] += f" Start by checking {flags.index[0]:%B %d, %Y}."
    if outlook is not None:
        future, scores, name = outlook
        facts["forecast"] = f"The selected method, {name}, estimates {future.sum():,.2f} in total over the next seven days. Its average daily absolute error across four validation weeks was {scores[name].mean():,.2f}. Future errors may differ."
    return facts


if __name__ == "__main__":
    sample().to_csv("example.csv", index=False)
