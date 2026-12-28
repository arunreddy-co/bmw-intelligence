# BMW Intelligence

[Open the live dashboard](https://bmw-intelligence-preview.vercel.app) · [Current source](dashboard/) · [Setup and tests](dashboard/README.md)

**Can I ask a question in plain English and still check exactly how the answer was calculated?**

I built BMW Intelligence to explore that question with 10,781 historical UK listings across 24 BMW models. I found that the most useful part of an answer was often the smallest detail in the SQL. Changing `<` to `<=` adds 16 cars to one of the searches below.

![Inventory Explorer showing the UK listings, model-year price chart and fuel mix](docs/explorer.png)

## What works today

- Filter by model, fuel, transmission, model year and maximum price. The totals, charts and model rankings update together.
- Select a metric to see how it varies by model year, or switch to a table for exact figures.
- Ask a question across the full inventory and inspect the executed SQL. Explorer filters stay in Explorer.
- Use the seven guided queries without a Groq key.

## Follow one question

> Top 3 diesel models by average MPG under £20k

The [question parser](dashboard/planner.py) recognises this wording directly. Python builds the query, and SQLite filters individual listings before it calculates each model’s average. The ranking uses unrounded averages. Only the displayed numbers are rounded.

![Ask AI showing the three ranked models, a cached comparison and the executed SQL](docs/question.png)

The **1 Series** averaged **68.69 MPG** across 980 qualifying listings. The **2 Series** averaged **64.09** across 328, and the **4 Series** averaged **61.36** across 307. I checked the sample sizes separately because the chart only shows averages.

The screenshot says **Groq pick**. For this comparison, Python calculated the possible summaries, including the 7.33 MPG gap. Groq selected one by index. The cached response reused that selection.

## Why I moved away from n8n

In the first version, a [Next.js route](app/api/query/route.js) forwarded the question to an [n8n workflow](n8n-workflow.json). I could follow the steps visually. The workflow fetched the schema, asked Groq for SQL, validated the response, sent the query to a database service and called Groq again for the chart.

When I came back to the project, the workflow was still there, but the database service was missing from the checkout. That made a practical problem obvious. To reproduce one answer, I needed several pieces running together.

For a fixed inventory, I wanted to run a question and its reference SQL side by side on my laptop. I moved query construction into Python, bundled a read-only SQLite snapshot and let the browser draw the charts. The trade-off is that I now maintain a parser. It handles supported questions consistently, but unfamiliar wording can still need clarification.

## Architecture

![The browser calls a Python API. Python reads SQLite directly and uses a quota and cache check before optional Groq calls.](docs/architecture.svg)

The [Python API](dashboard/server.py) handles two paths.

- **Explorer and guided queries** use SQL directly. They can run without Groq or Redis.
- **Custom questions** start with the parser. For some unfamiliar wording, Groq can suggest a metric and grouping. Python validates the plan and builds the SQL. A separate model call can help phrase the answer or select a comparison.

The [AI budget and cache](dashboard/budget.py) use Upstash Redis on Vercel and a separate local SQLite file during development. If inference is unavailable, questions the parser understands still return SQL results. A question that needs model interpretation may fail.

## What I learned

**A valid query can answer the wrong question.** An early version of “Under £20k” grouped cars by model and then filtered on average price. That let expensive cars into the results. Moving the filter before grouping fixed the meaning of the query.

**The words on a control matter.** For diesel cars, “under £20,000” returns 3,838 listings. Explorer’s inclusive maximum returns 3,854. All 16 extra cars are priced at exactly £20,000. I kept both behaviours and explained the difference in the interface.

**One question can cost two model calls.** Interpreting a question and summarising its result can each use a request. I count visitor questions separately from provider calls and cache model responses. A repeated question can still run fresh SQL while reusing the AI response.

## How I built and tested it

I built the original Next.js and n8n prototype. I used Codex to help reconstruct the backend from the workflow and [database setup script](setup_db.py), redesign the dashboard, write regression tests and prepare the Vercel deployment.

The tests compare returned rows with independently written SQL. They also cover rejected questions, cache hits and quota limits. A passing comparison verifies that example. It doesn’t measure accuracy on every way someone could phrase the question.

## Run locally

Use Python 3.12. From the repository root, run

```sh
cd dashboard
python server.py
```

Open [localhost:8788](http://127.0.0.1:8788/). In a second terminal inside `dashboard/`, run the offline checks.

```sh
python check.py
python verify.py
python test_limits.py
```

For optional Groq access, Redis tests and hosting, see the [technical guide](dashboard/README.md). The current app lives in `dashboard/`. The root Next.js app and n8n workflow document the earlier version.

## Data and limits

The snapshot covers model years 1996–2020. Prices are historical asking prices in GBP. A model-year chart doesn’t show how prices changed over calendar time. MPG is reported as supplied, including 470.8 for the i3, so take care when comparing different powertrains.

I used the BMW subset of [Aditya’s 100,000 UK Used Car Data set](https://www.kaggle.com/datasets/adityadesai13/used-car-dataset-ford-and-mercedes), released under CC0. This is an independent project with no affiliation to BMW.

Keep personal information out of questions. Some requests are sent to Groq.
