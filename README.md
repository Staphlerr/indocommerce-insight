# IndoCommerce Insight

An initial Django dashboard skeleton for exploring Indonesian e-commerce sales and shipping data. The current pages show **Demo Data** only. There is no TiDB or Redpanda connection and no data loading pipeline yet.

## Requirements

- Python 3.11 or newer (tested with Python 3.12)
- Node.js and npm (for the Tailwind CSS build)

## Setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm install
Copy-Item .env.example .env
npm run build:css
python manage.py migrate
python manage.py runserver
```

If Python 3.12 is unavailable, use `py -3.11` or another installed Python 3.11+ version. Set a unique `DJANGO_SECRET_KEY` in `.env` before using this outside local development. Open <http://127.0.0.1:8000/>.

Run `npm run watch:css` in a second terminal while editing templates or CSS. Tailwind v4 scans `templates/` and builds `static/css/output.css`; the generated file is ignored by Git. Chart.js is loaded from a versioned CDN link, so charts require internet access in the browser. The Django pages and sample tables still render without that connection.

## Pages

| URL | Purpose |
| --- | --- |
| `/` | Overview KPIs, charts, and recent transactions |
| `/analytics/sales/` | Sales trends, categories, and provinces |
| `/analytics/shipping/` | Shipping costs, methods, discounts, cancellations |
| `/transactions/` | Sample transaction table; search, filter, and pagination placeholders |

Mock figures live in each app's `demo_data.py`, apart from view logic. Every page is marked **Demo Data**. Filters and pagination are intentionally placeholders until real transaction data is available.

## Explore the dataset

Download the monthly Excel files from the dataset project's [RAW_PUBLIC directory](https://github.com/BakiTacos/Indonesia-Ecommerce-Sales-Shipping-Data-2023-2025/tree/main/RAW_PUBLIC). Place the `.xlsx` files directly in `data/raw/`. The project does not download or track the workbooks. `CLEAN` is a separate version and should not be mixed with this input.

```powershell
.\.venv\Scripts\Activate.ps1
python pipeline/explore_dataset.py
Get-Content reports/dataset_profile.md
```

For a different folder or report path:

```powershell
python pipeline/explore_dataset.py --input-dir C:\path\to\RAW_PUBLIC --output reports\dataset_profile.md
```

The profiler reads every worksheet of every `.xlsx` file, reports actual file and record counts, per-sheet columns and dtypes, missing values, exact duplicate rows, repeated order IDs, date ranges, categorical values, and possible numeric formatting issues. Repeated IDs are reported separately because one order can contain multiple item rows. Missing files and unknown schemas produce a readable report without invented statistics. The generated report is ignored by Git.

## Checks

```powershell
python manage.py check
python manage.py test
python pipeline/explore_dataset.py
```

## Project layout

```text
config/                 Django settings and root routing
dashboard/              Overview view and demo data
analytics/              Sales and shipping views, demo data, future query services
transactions/           Transaction view, demo data, future ingestion services
templates/              Shared layout/components and page templates
static/css/input.css    Tailwind source
static/js/dashboard.js  Responsive navigation and Chart.js setup
pipeline/               Excel dataset profiler
data/raw/               Local RAW_PUBLIC Excel files (ignored)
reports/                Generated profiling report (ignored)
```

SQLite is configured only for local Django development. Later milestones can replace the database settings and app service modules with TiDB/TiFlash queries, create a real data mapping and ETL process based on the profile, and add Redpanda transaction streaming. None is required for this milestone.
