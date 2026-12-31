DataCast | Data Analyst Podcast Generator
=========================================

DataCast turns a spreadsheet into an interactive dashboard and a two-voice podcast. A host asks questions about the data, and an analyst explains what changed, how to read the charts and what to investigate next.

The project helps sales managers, business owners and operations teams review performance without writing queries or interpreting every chart themselves. They can listen to a briefing before a meeting, then open the dashboard to check a figure or ask a follow-up question.

[Open the live DataCast demo](https://datacast-thejashree.streamlit.app/) | [Watch the 60-second demo](demo.mp4)

The free Streamlit demo uses verified dialogue templates and [Piper](voices/NOTICE.md) for offline speech. Windows uses Microsoft David as host and Microsoft Zira as analyst. On the web, choose **Play with David and Zira** when your browser offers both local voices. The hosted audio player and WAV download use Piper. Try the included retail sample or use non-confidential files only. The hosted app processes uploads on Streamlit's servers. The [local version](TECHNICAL.md) also supports Qwen through Ollama for question interpretation, dialogue writing and recommendation ranking.

![DataCast dashboard showing 738 days of gross sales, flagged days and a seven-day forecast](screenshots/dashboard.png)

A weekly sales review
---------------------

Imagine a retail manager preparing for a weekly meeting. Sales are up, and the team wants to know whether it needs more staff. Here is how a briefing could sound using the [sample retail data](retail.csv).

> **Host** — How did sales change this week?
>
> **Analyst** — For the week ending 8 December 2011, gross sales reached £385,674.83. The previous week brought in £313,519.14. That's an increase of 23.01%.
>
> **Host** — Does that mean we handled more orders?
>
> **Analyst** — We can't tell from daily sales totals alone. A few larger purchases could also explain the increase. Before changing staffing, compare the number of orders and the average amount spent per order across both weeks.

The manager can see the increase on the chart and leave the meeting with a specific question to check against the order records.

<details>
<summary>See the recommendations for this sales review</summary>

![Qwen prioritizes checking order counts and average order value to investigate the weekly sales increase](screenshots/recommendations.png)

</details>

How DataCast works
------------------

1. **Prepare the data.** Upload one or more CSV or Excel files, select a date column and choose a measure such as sales or rentals. DataCast checks the records, offers duplicate removal and calculates daily totals.
2. **Explore performance.** The dashboard shows the total, daily average, highest daily total and number of days observed. Monthly and weekday charts help users spot recurring patterns.
3. **Ask a question.** Users can compare periods, request charts or ask what a business term means. For example, “Show monthly sales in 2010 as a donut chart” shows that November accounted for 14.9% of the year’s gross sales.

   ![Ask your data displays a monthly sales donut chart, a written answer and a spoken response](screenshots/question.png)

4. **Review recommendations.** Each suggestion connects an observation to a practical check. For example, a day with no sales records may warrant checking the source file before treating it as a day with no demand.
5. **Listen or share.** Generate a podcast with the latest question and answer, then download the audio and transcript. The analyst describes the charts so listeners can follow the findings without seeing the screen.

   ![Generated podcast with audio controls, download options and a transcript of the host and analyst](screenshots/podcast.png)

How the analyst checks the numbers
----------------------------------

Python calculates the figures behind the charts and spoken answers. The local Qwen language model helps interpret questions, write dialogue and prioritize recommendations. DataCast checks the generated dialogue against the calculated figures and uses the original wording when a numerical check fails.

Isolation Forest flags unusual days for review. When enough consecutive days are available, DataCast compares three forecasting methods across four past weeks. It uses the method with the lowest average error to estimate the next seven days and shows how far its earlier estimates missed the actual values.

The retail example uses daily gross sales derived from D. Chen's [Online Retail II](https://doi.org/10.24432/C5CG6D) dataset, published by UCI under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It excludes cancellations and nonpositive sales lines. Days without qualifying records count as zero recorded sales.

The original DataCast code is available under the [MIT License](LICENSE).

[Technical guide](TECHNICAL.md)
