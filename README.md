# BMW Intelligence

[Open the live dashboard](https://bmw-intelligence-preview.vercel.app) | [Setup, data and tests](dashboard/README.md)

Explore 10,781 historical UK BMW listings across 24 models. Compare prices and mileage by model year, filter the inventory, or ask a question and inspect the SQL behind the answer.

## Run the current app

Use Python 3.12. From the repository root run `cd dashboard` and then `python server.py`. Open http://127.0.0.1:8788/. Explorer and guided SQL work without credentials.

## How it works

The original prototype used Next.js and n8n. The current version lives in [dashboard](dashboard/) and uses Python, a read-only SQLite snapshot and browser-rendered charts. Groq can interpret questions and help summarize results. The server builds the SQL. Upstash Redis coordinates inference quotas and caches responses.

Try asking "What is the average price of an X5?" or "Top 3 diesel models by average MPG under 20k". Check the executed SQL for unfamiliar wording. Prices are asking prices, not valuations.

For Vercel use `dashboard` as the project root. The root Next.js files and n8n workflow are retained for reference.

Independent project. The dataset comes from [Aditya's UK used car dataset](https://www.kaggle.com/datasets/adityadesai13/used-car-dataset-ford-and-mercedes), listed as CC0.
