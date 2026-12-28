# BMW Intelligence

[Live dashboard](https://bmw-intelligence-preview.vercel.app) | [Project overview](../README.md)

This directory contains the deployed application. Use it as the working directory for the commands below.

## Run locally

Use Python 3.12. From this directory run `python server.py` and open http://127.0.0.1:8788/. The development server binds to loopback. Set GROQ_API_KEY in the server environment for optional inference. Never put credentials in browser code, source files, command arguments or the deployment archive.

Explorer, presets and supported questions run against read-only SQLite. The planner builds SQL from restricted operations. Unknown wording may require a Groq classification. Comparisons use calculated choices and scalar wording must match the reported figure. Check the displayed SQL for interpretation errors. A result with a cache label may reuse an earlier AI step. Do not submit sensitive data.

## Quota and cache

- Every attempted Groq call reserves one slot before network access, including failed requests. Rolling limits are eight calls per 60 seconds and 80 per 86,400 seconds across the app. Other apps sharing the Groq account can still exhaust its limits.
- Five uncached AI questions per IP-derived identifier in a rolling day. Networks sharing an IP share that allowance. Two calls for the same question charge that visitor once. A cache hit does not consume another slot. SQL-only work remains available.
- Local runs use .runtime.sqlite, excluded from the archive and source control. Hosted runs require a single shared Upstash Redis instance. Use a dedicated non-evicting store. Shared state contains timed counters, HMAC-derived visitor IDs, hashed prompt keys and model outputs. AI cache lifetime is 24 hours. In-flight reservations last 15 seconds. A provider 429 pauses new inference for 60 seconds. Missing store credentials or a failed reservation disables outbound inference. Known queries retain SQL results.
- The deployed Vercel firewall applies 60 requests per IP per fixed minute across /api/. Preview and Production share the free Redis database and global Groq counters. Production uses a separate visitor signing secret. A shared guard admits 1,000 hosted AI requests per UTC day, including cache hits. This is an application threshold, not a metered Redis command cap. Each request can use multiple commands. Fresh server instances still need a quota check after exhaustion. A rotated Redis token must also be updated in Production. Do not trust user-provided forwarding headers outside Vercel.

## Local verification

`python check.py`, `python verify.py` and `python test_limits.py` are offline. Install the optional test-only package fakeredis[lua] in a separate test environment and use `python test_limits.py --redis` to exercise the actual Lua script against a simulated Redis server. `python verify.py --live` can consume real Groq quota. It compares results to independent SQL and prints whether AI contributed. Never run test fixtures against a production store.

## Hosting checklist

The Vercel Upstash integration supplies KV_REST_API_URL and KV_REST_API_TOKEN automatically. These replace the two UPSTASH variables listed below when using Marketplace.

Use this standalone directory as the Vercel root with framework Other, static output public and no frontend build command. The two api/*.py WSGI entrypoints use the same application as localhost. Keep bmw.db outside public. Set the following as server-side secrets in the relevant environment only.

- GROQ_API_KEY
- UPSTASH_REDIS_REST_URL (HTTPS Upstash REST endpoint)
- UPSTASH_REDIS_REST_TOKEN (read/write)
- RATE_LIMIT_SECRET (private, high-entropy random value stable across instances)

Preview and Production currently share Redis. Use a separate test store for integration tests that change counters. Confirm /api/stats returns 10781, /api/query can use live and cached inference, and /bmw.db, /.env and /server.py are inaccessible. Check the edge rules, real shared counters and production mobile performance after each deployment. No linked Vercel project or cloud secrets are included.

## Data

Aditya, [100,000 UK Used Car Data set](https://www.kaggle.com/datasets/adityadesai13/used-car-dataset-ford-and-mercedes). Kaggle metadata lists CC0 Public Domain. The source CSV used to build the snapshot was compared byte for byte against bmw.csv from the original Kaggle archive. SHA-256 7efa367e8c108a7da93490c44a35e4010b8db96c22f3bde5b609562638ea2d98. The source CSV is not required at runtime. MPG is shown as recorded, including the i3 value of 470.8. Historical asking prices are not sale prices.
