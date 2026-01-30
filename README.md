# ST7071CEM Intelligent Information Retrieval (Django)

Two coursework tasks in one minimal, explainable Django project:

- Task 1: vertical scholar-like search engine for Coventry PurePortal (ICS Research Centre)
  - polite BFS crawler (robots.txt + rate limiting + retries)
  - publication metadata stored in SQLite
  - inverted index stored on disk as JSON (lexicon + postings + doc norms)
  - ranked retrieval via TF-IDF cosine similarity

- Task 2: text mining
  - KMeans clustering (k=3)
  - Multinomial Naive Bayes classification
  - saved artifacts on disk (`joblib`)

## 1) Setup

## Quick Start (Windows)

Open PowerShell in this folder and run:

```powershell
# 1) Create + activate virtual environment
python -m venv .venv
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1

# 2) Install dependencies
pip install -r requirements.txt

# 3) Create DB tables
python manage.py migrate

# 4) (Optional) sanity check
python manage.py check
python manage.py test

# 5) Run server
python manage.py runserver
```

Then open:

- Search: `http://127.0.0.1:8000/`
- Viva checklist: `http://127.0.0.1:8000/demo/`

## Quick Start (macOS/Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Windows PowerShell (similar on macOS/Linux):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
```

Optional env config:

```powershell
copy .env.example .env
```

## 2) Task 1: Crawl + Index

Run the full pipeline:

```powershell
python manage.py crawl_and_index
```

Or step-by-step:

```powershell
python manage.py crawl_pureportal
python manage.py build_index
```

What it writes:

- SQLite: `search_engine_publication`, `search_engine_crawlstate`, `search_engine_indexmeta`
- On-disk index: `data/index/index.json`

### Politeness controls

Set in `.env` (or OS env vars):

- `POLITE_DELAY_SECONDS` (default 1.2)
- `USER_AGENT`
- `CRAWL_MAX_PAGES`, `CRAWL_MAX_DEPTH`

### If you see Cloudflare 403 ("Just a moment...")

Some PurePortal listing pages can be protected by a JS challenge. The crawler has an
optional Playwright fallback for those pages:

```powershell
pip install playwright
python -m playwright install chromium
$env:CRAWLER_USE_PLAYWRIGHT=1
python manage.py crawl_and_index
```

## 3) Task 1 UI

Start server:

```powershell
python manage.py runserver
```

Pages:

- `/` search landing
- `/search/?q=...` ranked results
- `/status/` crawl/index controls + stats

## 4) Weekly Scheduling

### Linux/macOS cron example (weekly Sunday 02:00)

```cron
0 2 * * 0 cd /path/to/Crawler && /path/to/python manage.py crawl_and_index >> crawl.log 2>&1
```

### Windows Task Scheduler

- Action: Start a program
- Program/script: `python`
- Arguments: `manage.py crawl_and_index`
- Start in: project folder

## 5) Task 2: Clustering + Naive Bayes

1) Visit `/text-mining/`
2) Upload a CSV dataset with columns:

```csv
text,label,source_url
"Quarterly revenue grew 12%...",Business,
"The film broke box office...",Entertainment,
"A balanced diet reduces risk...",Health,
```

Notes:

- Use >= 100 documents across the three labels for coursework.
- If scikit-learn is installed (recommended), artifacts save to `data/models/text_mining.joblib`.
- If scikit-learn is unavailable (e.g., newer Python without wheels), the app falls back to a pure-Python implementation and saves `data/models/text_mining.pkl`.
- Test inputs at `/text-mining/test/`.

## 6) Viva Demo Checklist (screen recording)

Suggested flow:

1. `python manage.py crawl_and_index`
2. `python manage.py runserver`
3. Open `/` and search:
   - a surname you see in authors
   - a topic keyword (e.g., "simulation", "optimisation")
4. Show `/status/` stats and explain:
   - BFS frontier + visited set
   - robots.txt check + delay
   - inverted index: lexicon + postings + doc norms
   - TF-IDF cosine scoring
5. Open `/text-mining/`:
   - upload dataset
   - explain TF-IDF vectorizer + KMeans + MultinomialNB
6. Open `/text-mining/test/` and test:
   - Business / Entertainment / Health / mixed paragraph

## Project Layout

- `cu_vertical_search/` Django project settings/urls
- `search_engine/` Task 1 (crawler + index + query)
  - `search_engine/services/crawler.py`
  - `search_engine/services/indexer.py`
  - `search_engine/services/query.py`
- `text_mining/` Task 2 (train + predict)
  - `text_mining/services.py`
- `templates/` base template
- `static/site.css` styling
