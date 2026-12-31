DataCast technical guide
========================

[Benchmark summary](metrics.json) | [Individual predictions](evaluated.jsonl)

Architecture
------------

~~~mermaid
flowchart LR
    A[CSV or XLSX] --> B[Clean and aggregate by date]
    B --> C[KPIs and Isolation Forest]
    B --> D[Four rolling forecast windows]
    C --> E[Evidence by topic]
    D --> E
    E --> F[Local Qwen dialogue]
    F --> G[Validate JSON and ordered numeric tokens]
    E --> G
    G --> H[Offline speech and transcript]
    I[Listener question] --> J[Qwen operation and dates]
    J --> K[Allowlisted Python computation]
    B --> K
    K --> H
~~~

Streamlit Community Cloud
-------------------------

Deploy app.py from main with Python 3.12 and leave Secrets empty. The hosted Linux environment uses eSpeak NG from packages.txt, verified dialogue templates and rule-based analysis when Ollama is absent. It does not connect to the developer's computer. Use public sample data only. Uploaded data is processed on the hosting server. The public demo accepts up to 15 MB combined.

Testing a clean installation
----------------------------

Use a new Python 3.10 to 3.12 virtual environment. On Linux, install the espeak-ng system package before running the audio tests. In the activated environment, run

    python -m pip install --only-binary=:all: -r requirements.txt
    python -m pip check
    python -m unittest discover -v

Use the same interpreter for installation, tests and Streamlit. The Arrow test sends a table of dates and daily values from pandas to PyArrow and back. This catches binary compatibility problems that package metadata checks can miss.

Set DATACAST_HOSTED=1 to exercise the template interface without Ollama on any system. Unset it to restore normal local model detection. The Windows SAPI fallback test runs only on Windows.

Run locally
-----------

Double-click Start.cmd in this folder. Keep the console open while using http://127.0.0.1:8517. If already running, open that address directly. Ctrl+C in the server console stops it. Nothing is publicly deployed.

Choose the historical retail sample, synthetic sales, or a UTF-8 CSV with ISO dates and a numeric additive measure. Select the date and value fields. Review the chart and Data review before choosing Generate podcast. Download WAV audio, plain text or daily totals. Uploaded rows stay on this computer. Avoid summing percentages or balances. Check whether identical transactions really are duplicates before enabling removal.

Data provenance
---------------

Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D
Creative Commons Attribution 4.0 https://creativecommons.org/licenses/by/4.0/

prepare.py reads both sheets of the original UCI workbook online_retail_II.xlsx in this folder. It uses sheet one before 2010-12-01 and sheet two thereafter to avoid overlapping transactions. It excludes missing invoice, date, price or quantity, invoices beginning C and nonpositive price or quantity. Customer IDs are unnecessary. Positive line charges are included. Similar lines are retained because the workbook lacks reliable line IDs. Daily gross sales are quantity times price in GBP before returns, not profit or audited revenue. source.json records processing counts. retail.csv retains the last partial day for inspection. Analysis ends December 8, 2011. Dates without qualifying lines count as zero recorded sales in this example only. Store closures and incomplete reporting cannot be distinguished. Forecasts refer to historical dates after the cutoff and are never reported as observations.

analysis.py separately creates example.csv with NumPy seed 42, trend, weekly fluctuations, three artificial shocks, two invalid pairs and one duplicate. No real customer data is used in that sample.

Methods and limits
------------------

Dates are interpreted in UTC. Nonfinite numbers, magnitudes at or above 10^18 and invalid dates are excluded. Uploaded gaps disable forecasting. Isolation Forest ranks daily totals in isolation with its automatic cutoff. Flags are exploratory and do not model seasonality. Four chronological seven-day validation windows each use an expanding training set ending before the window. At least 42 consecutive days are required. Compare seasonal naive, Ridge with trend and weekday indicators, and additive weekly Holt-Winters with fixed smoothing coefficients 0.25, 0.02 and 0.15. The lowest mean daily absolute error selects the method for a final seven-day projection fitted on all available observations. The results measure model selection performance. There is no independent test window. Negative forecasts are possible.

Local Qwen proposes host questions and rewrites analyst facts. JSON Schema checks both strings. Per topic, preserve ordered numerical tokens, signs, dates, percentages, common number words and key terms. Use the verified original for rejected lines. This conservative filter can reject valid paraphrases or miss semantic changes. Check the transcript before sharing. Unsupported local generation falls back to templates.

Benchmark
---------

Run python benchmark.py then python report.py in the virtual environment. Single exchanges and full episodes use separate prompts. Results resume from benchmark.jsonl and additional.jsonl. Use a fresh project copy without these logs to rerun from scratch. Ten UCI cutoffs 28 days apart supply five one-topic prompts each. Expanding windows can share a peak. Retain the first exact prompt occurrence and top up to 50 distinct prompts with dated four-week peaks. All initial responses are retained for review. Each request uses schema-constrained decoding without retries, CPU-only local Qwen and offline speech. Timing includes prompt generation, validation and WAV synthesis, excludes input preparation, and can include waiting behind other local work. The final five-topic episode is timed separately. Timing varies by machine. Each new benchmark reuses cached exchanges unless the original logs are moved. It regenerates the full example episode.

Read metrics.json as counts out of 50. schema counts first-pass adherence. fallback includes every exchange with a replaced line. numeric counts ordered token mismatches and digits in host lines. reordered counts order-only mismatches. changed includes omissions or changed tokens. added tracks unmatched tokens including date words and extra occurrences. These are mechanical guardrail triggers, not human labels for factual accuracy. No model weights were trained during this benchmark.

Setup on another Windows machine
--------------------------------

Use Python 3.10, Windows PowerShell with System.Speech and English desktop voices. Install Ollama and start it for local generation. In this folder run the following commands if rebuilding.

    py -3.10 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    ollama pull qwen2.5:3b-instruct
    .venv\Scripts\python.exe analysis.py
    .venv\Scripts\python.exe prepare.py
    .venv\Scripts\python.exe -m unittest -v
    .\Start.cmd

Only preparation needs the original workbook. Place online_retail_II.xlsx beside prepare.py. The script never downloads or edits it. Use bundled CSV files and source.json to skip regeneration. Initial setup may require internet. Run tests from this directory. app.py is the Streamlit entry point, analysis.py handles calculations, podcast.py handles local generation and validation, voice.ps1 renders speech.

Ask your data
-------------

Ask about daily totals, mean, median, extremes, flagged days, weekly change or forecasts. Use one ISO period such as 2012-09. Qwen returns an operation and inclusive ISO dates under a strict schema. Python dispatches only supported operations. Schema failures and outages use immediate keyword rules without a second model call. Review intent and scope, since a valid plan may misinterpret the question. Check the metric and range printed with each answer. It cannot explain causes, filter categories or interpret arbitrary wording. The last five answers stay in the active session. For UCI Bike Sharing, extract day.csv and select dteday and cnt.

Compare totals, averages, daily maximums or minimums using two ISO years, months or dates. Explicit comparisons bypass Qwen. The second value minus the first uses available days. Unequal periods also show matching calendar days when available.

Answers include a chart for supported questions. Try monthly sales, busiest weekday, average in January 2010 or compare 2010 and 2011 totals. Uploaded tables also support grouping by a named column such as sales by region. The selected measure is summed daily. The app cannot establish causes or query arbitrary joins.

Ask creates an offline two-voice clip for each question and answer. If autoplay is blocked, press Play. Generate podcast includes the latest question by default when available. Uncheck the option to omit it.

Multi-file uploads
------------------

Select multiple CSV or XLSX files at once. Only the first worksheet is used. Individual lets you switch sources. Combine stacks files with matching headers, ignoring order, case and surrounding spaces. Use the same units. Compare files shows source totals. Identical rows are retained by default. Questions, charts, audio and forecasts use the selected analysis.

Patterns shows monthly totals, weekday averages and a daily total histogram for the active series. Striped bars indicate incomplete calendar months. Hover for details.

Linux and macOS
---------------

Use Python 3.10 to 3.12. Create a virtual environment and install requirements.txt. Start Ollama locally and pull qwen2.5:3b-instruct. Linux requires eSpeak NG and its shared library. macOS uses installed system voices via pyttsx3. The portable backend has a 90-second process timeout. Voices depend on the operating system. Run python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8517. Windows uses System.Speech with direct SAPI via pywin32 if PowerShell fails. Only the Windows workflow was exercised on the development laptop.

Demo reproduction
-----------------

Start the app locally on Windows with Microsoft Edge installed. Install demo-requirements.txt and run python demo.py. It captures only the example application in a separate headless browser and adds original Windows speech narration. Waiting time is edited out. No private uploads are needed.

Recommendations and sales questions
-----------------------------------

The Recommendations tab shows the evidence and a proposed next step for the selected daily measure. Checks cover calendar gaps, two consecutive weeks, unusually high or low days and weekday averages with at least four observations for every weekday. Short series get a baseline instead. These are checks to investigate, not causal conclusions.

With local Qwen enabled, choose Prioritize with local AI to rank a first action. Asking for advice in Ask your data also uses local Qwen when several checks apply. The model selects an index from the available recommendations. Python supplies the numbers and approved wording. If the model is unavailable the original order remains. The podcast includes the top action or the latest requested advice.

Ask your data also explains common terms such as gross sales, net sales, average order value, gross margin and conversion rate. Definitions use a built-in glossary and do not require Ollama. Illustrative examples are separate from measured results. Keep the latest question enabled to hear the answer in the episode.

Chart explanations in the podcast
---------------------------------

Generate a podcast to hear the analyst explain the daily trend and the patterns in the dashboard. The analyst describes partial months, typical daily values, weekday averages and any forecast when available. Chart explanations come from the plotted data and the same daily totals used by the dashboard.

To hear a requested chart explained, keep "Include latest question and answer in the podcast" checked and generate a new episode. The latest answer can include multiple charts. For example, a donut chart explanation gives the largest slice as a share of the displayed total. The transcript and audio use the same dialogue.

Requested charts
----------------

Ask your data can display multiple charts together. For example, "Show monthly sales in 2010 as a donut and a bar chart" followed by "Make that a line chart" keeps the same dates and grouping. The answer can be played aloud.

Available displays include line, area, vertical and horizontal bars, stacked bars, pie, donut, scatter, bubble, histogram, box, violin, heatmap, treemap, sunburst, radar, waterfall, funnel, table, candlestick and country maps. Maps require country names and Plotly map assets. Candlesticks need open, high, low and close fields. The bundled retail sample is a daily aggregate. Additional breakdowns require those columns in the upload.

Chart requests use a limited vocabulary and column names. Check the displayed measure, dates and grouping. A pie with many groups combines smaller slices. When negative amounts prevent a meaningful pie, the app explains and displays bars. Forecast charts show estimates only.

Briefings use the current daily measure. A brief gives the total and daily average. Summaries highlight the peak and recent weekly change when possible. Detailed explanations also cover lows, weekday patterns and unusual days when available. Follow-ups can retain the preceding period. The app reports unavailable information directly.

Measured results
----------------

CPU-only Qwen 2.5 3B Instruct. Each distinct prompt produces one host question and one analyst reply.

| Check | Count | Rate |
|---|---:|---:|
| First-pass schema adherence | 50/50 | 100% |
| Ordered numeric check triggered | 4/50 | 8% |
| Order only | 1/50 | 2% |
| Token change or omission | 3/50 | 6% |
| Extra or substituted token | 3/50 | 6% |
| Unmatched digit-based figures | 2/50 | 4% |
| Any fallback under final rules | 18/50 | 36% |

Mean 8.15 s and median 6.44 s per voice exchange. One five-topic generation took 34.95 s including WAV creation.

The final checks replay the original first responses, including a stricter check against analyst questions. Latencies reflect original live runs. See [raw runs](benchmark.jsonl), [extra inputs](additional.jsonl) and [replayed results](evaluated.jsonl).

[Rolling backtest](backtest.csv) on UCI gross sales through December 8, 2011. Mean daily MAE in GBP.

- Repeat last week 11,119.16
- Ridge 20,689.37
- Holt-Winters 13,033.82
