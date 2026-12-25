# Dot & Tile

A full online shop for everyday things printed with its own patterns. Shoppers can choose a product first, or choose a pattern and see it on everything.

Shoppers can open real accounts. The shop is not taking orders yet: the products are samples, and checkout will use Paystack's test mode, so no money moves.

**Live shop:** [dot-and-tile.onrender.com](https://dot-and-tile.onrender.com). It sleeps when nobody visits, so the first page can take about a minute.

**Status:** stages 1 to 3 of 8 are built. The checkout and staff area come later. See [PLAN.md](PLAN.md).

## What works now

- A home page that is reprinted in any of eight patterns
- Search that forgives spelling mistakes, and filters that show how many products each choice gives
- Category pages, a page with everything, and product pages with sizes and colours
- A basket that needs no account, and joins the account's basket at sign-in
- Accounts with saved addresses, a wish list, email confirmation, password reset and account deletion
- A privacy page that says what is kept, why and for how long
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
| `server/seed` | The sample catalogue |
| `server/artwork` | The code that draws patterns and products |
| `web/app` | The website |
| `scripts` | The database helper, the container's start script and the shopper walk |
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
| `pytest` | `server` | The API, stock rules, accounts, baskets, and that migrations match the tables |
| `ruff check .` | `server` | Python style, PEP 8 |
| `python -m app.check_stock` | `server` | Every stock count equals the sum of its history |
| `npm run check` | `web` | Types |
| `npm test` | `web` | Prices, choices, filters, stock messages and safe redirects |
| `python scripts/try_shop.py <address> <public address>` | top | A running shop, as a shopper with scripts off |

To try the production version, run `npm run build` and then `npm start` in `web`.

`try_shop.py` needs a production build that was started with the same public address in `SITE_URL`, and an API with `MAIL_TO_LOG=true`. GitHub runs it against the finished container on every push.

After changing what the API returns, run `python -m app.export_schema` in `server` and `npm run types` in `web`. The website then fails its type check wherever it no longer fits.

## How it stays safe

- Passwords are hashed with Argon2id. Ten wrong tries lock an email address out for 15 minutes.
- The browser holds two random keys in cookies that page scripts cannot read. The database holds only their hashes, so a copied database signs nobody in.
- Each address, wish list and basket query names its owner. Tests try to reach another person's things and must fail.
- The server works out every price. A price sent by the browser is ignored.
- Forms sent from other sites are refused, and browsers may run only the shop's own scripts.
- A reset link works once, for an hour, and signs out every other browser. The page never says whether an email has an account.
- Deleting an account deletes everything it owns. A test checks every table.
- The command that loads sample products refuses to touch a live database with customers in it.
- New shoppers confirm their email. The link works only while signed in to the same account, so clicking a link meant for a stranger's account does nothing.

## Measurements

Taken on a development laptop with the production build after the redesign. Each page was measured once, while other work was running.

| Page, on a simulated phone (Lighthouse) | Speed | Accessibility | Main content appears |
|---|---|---|---|
| Home | 93 | 100 | 2.9 s |
| Everything | 92 | 100 | 3.2 s |
| Product | 95 | 100 | 2.6 s |

| Other measurements | Result |
|---|---|
| 400 pages, 20 requests at a time | All answered, about 46 a second |
| 200 sign-ins, 20 at a time | All answered, about 26 a second |
| Peak memory, website and API together | About 275 MB of the free server's 512 MB |
| One search of 46 products | About 10 ms |

Search reads a database view with no index, so it is never out of date. With thousands of products, the words would move to a table with an index, and the filters would move from Python into SQL.
