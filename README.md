# Dot & Tile

A full online shop for everyday things printed with its own patterns. Shoppers can choose a product first, or choose a pattern and see it on everything.

It is a portfolio project. The shop, its products and its stock are made up, and no real money moves.

**Live shop:** [dot-and-tile.onrender.com](https://dot-and-tile.onrender.com). It sleeps when nobody visits, so the first page can take about a minute.

**Status:** stages 1 and 2 of 8 are built. The basket, checkout and staff area come later. See [PLAN.md](PLAN.md).

## What works now

- A home page that is reprinted in any of eight patterns
- Search that forgives spelling mistakes, and filters that show how many products each choice gives
- Category pages, a page with everything, and product pages with sizes and colours
- 46 products in 199 versions, each with its own price and stock count
- A stock history that the database itself protects
- Pages that are complete before any script loads, and that work with scripts turned off
- All pictures drawn by code, in three sizes

## How it fits together

```
Browser  ->  Website (React Router, port 5680)  ->  API (FastAPI, port 8050)  ->  PostgreSQL
```

| Folder | What is in it |
|---|---|
| `server/app` | The API, database tables and stock check |
| `server/migrations` | Database changes, including the stock rules |
| `server/seed` | The made-up catalogue |
| `server/artwork` | The code that draws patterns and products |
| `web/app` | The website |
| `docs` | The [go-live guide](docs/go-live.md) |

## Run it

You need Python 3.12, Node 22.12 or later, and PostgreSQL 15 or later.

1. Create the databases. Set `ADMIN_DATABASE_URL` first if your PostgreSQL is not the development server on port 5441.

   ```
   cd server
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-dev.txt
   python ../scripts/dev_db.py
   ```

2. Fill the shop. Copy `.env.example` to `.env` first, because loading empties every table and refuses to run without `DEMO_MODE=true`.

   ```
   alembic upgrade head
   python -m seed.load
   python -m artwork.build
   ```

3. Start the API.

   ```
   uvicorn app.main:app --port 8050
   ```

4. Start the website in a second terminal, then open http://localhost:5680.

   ```
   cd web
   npm install
   npm run dev
   ```

## Check it

| Command | Folder | What it checks |
|---|---|---|
| `pytest` | `server` | The API, stock rules, and that migrations match the tables |
| `ruff check .` | `server` | Python style, PEP 8 |
| `python -m app.check_stock` | `server` | Every stock count equals the sum of its history |
| `npm run check` | `web` | Types |
| `npm test` | `web` | Prices, choices, filters and stock messages |

To try the production version, run `npm run build` and then `npm start` in `web`.

After changing what the API returns, run `python -m app.export_schema` in `server` and `npm run types` in `web`. The website then fails its type check wherever it no longer fits.

## Measurements

Taken on a development laptop with the production build, before the first live version.

| Page, on a simulated phone (Lighthouse) | Speed | Accessibility | Main content appears |
|---|---|---|---|
| Home | 93 | 100 | 3.0 s |
| Everything | 95 | 100 | 2.4 s |
| Product | 97 | 100 | 2.4 s |

| Other measurements | Result |
|---|---|
| 400 pages, 20 requests at a time | All answered, about 57 a second |
| Peak memory, website and API together | About 200 MB |
| One search of 46 products | About 10 ms |

Search reads a database view with no index, so it is never out of date. With thousands of products, the words would move to a table with an index, and the filters would move from Python into SQL.
