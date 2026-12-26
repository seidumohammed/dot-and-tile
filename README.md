# Dot & Tile

A full online shop for everyday things printed with its own patterns. Shoppers can choose a product first, or choose a pattern and see it on everything.

Shoppers can open real accounts and go through a full checkout. The products are samples and payments use Paystack's test mode, so no money moves and nothing is sent.

**Live shop:** [dot-and-tile.onrender.com](https://dot-and-tile.onrender.com). It sleeps when nobody visits, so the first page can take about a minute.

**Status:** stages 1 to 6 of 8 are built. Discount codes, reviews and sales reports come next. The checkout opens once a Paystack test key is set, as the [go-live guide](docs/go-live.md) explains. See [PLAN.md](PLAN.md).

## What works now

- A home page that is reprinted in any of eight patterns
- Search that forgives spelling mistakes, and filters that show how many products each choice gives
- Category pages, a page with everything, and product pages with sizes and colours
- A basket that needs no account, and joins the account's basket at sign-in
- Accounts with saved addresses, a wish list, email confirmation, password reset and account deletion
- A checkout with delivery choices, a 15-minute hold on the items, and payment through Paystack
- Order pages that follow the parcel, with emails as the order moves
- Cancelling before packing, returns within 14 days, and full or part refunds
- Automatic refunds when a late payment cannot be used, and a check that all money adds up
- A staff area for packing orders, counting stock, editing products and uploading pictures, with three roles and a log of every change
- A privacy page that says what is kept, why and for how long
- 46 products in 199 versions, each with its own price and stock count
- A stock history that the database itself protects
- Pages that are complete before any script loads, and that work with scripts turned off
- All pictures drawn by code, in three sizes

## How it fits together

```
Browser  ->  Website (React Router, port 5680)  ->  API (FastAPI, port 8050)  ->  PostgreSQL
                                                                |
                                                            Paystack
```

Paystack's messages reach the website first, which passes them on unchanged. The API has no public address.

| Folder | What is in it |
|---|---|
| `server/app` | The API, database tables and stock check |
| `server/migrations` | Database changes, including the stock rules |
| `server/seed` | The sample catalogue |
| `server/artwork` | The code that draws patterns and products |
| `web/app` | The website |
| `scripts` | The database helper, the container's start script, a stand-in for Paystack, the shopper walk and the load test |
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

4. Start the stand-in for Paystack in a second terminal. It has a page with a Pay button and sends signed messages, so you need no Paystack account.

   ```
   python scripts/fake_paystack.py
   ```

5. Start the website in a third terminal, then open http://localhost:5680. The link that confirms your email appears in the API's log. To open the staff area, sign up as `owner@example.com`, the address in `.env`, and confirm it.

   ```
   cd web
   npm install
   npm run dev
   ```

## Check it

| Command | Folder | What it checks |
|---|---|---|
| `pytest` | `server` | The API, stock rules, accounts, baskets, orders, payments, the staff area, and that migrations match the tables |
| `ruff check .` | `server` | Python style, PEP 8 |
| `python -m app.check_stock` | `server` | Every stock count equals the sum of its history |
| `python -m app.check_money` | `server` | Every order's items, delivery, payment, refunds and returned stock add up |
| `python ../scripts/rush.py` | `server` | 200 shoppers want 10 mugs at the same moment. It wipes the `_test` database it uses |
| `npm run check` | `web` | Types |
| `npm test` | `web` | Prices, choices, filters, stock messages, order words and safe redirects |
| `python scripts/try_shop.py <address> <public address> <log command> <owner email>` | top | A running shop, as a shopper with scripts off. With a command that prints the shop's log, it also buys something. With the email in `OWNER_EMAIL`, it packs that order in the staff area. That part needs a new, empty shop |

To try the production version, run `npm run build` and then `npm start` in `web`.

`try_shop.py` needs a production build that was started with the same public address in `SITE_URL`, and an API with `MAIL_TO_LOG=true`. GitHub runs it against the finished container on every push.

After changing what the API returns, run `python -m app.export_schema` in `server` and `npm run types` in `web`. The website then fails its type check wherever it no longer fits.

## How it stays safe

- Passwords are hashed with Argon2id. Ten wrong tries lock an email address out for 15 minutes.
- The browser holds two random keys in cookies that page scripts cannot read. The database holds only their hashes, so a copied database signs nobody in.
- Each address, wish list and basket query names its owner. Tests try to reach another person's things and must fail.
- The server works out every price. The browser's total is only compared with it, so nobody pays a price they did not see.
- Forms sent from other sites are refused, and browsers may run only the shop's own scripts.
- A reset link works once, for an hour, and signs out every other browser. The page never says whether an email has an account.
- Two people cannot buy the same last item. The stock row is locked while an order is made.
- An order counts as paid only after Paystack itself says so, with the right amount. Messages without a valid signature are refused.
- Refunds are written down with the decision and sent afterwards, each with its own reference. Refunds on one order can never add up to more than was paid.
- An email is saved with the change it reports, so a crash cannot lose it, and nobody is told of a change that did not happen.
- The shop accepts only test keys from Paystack. A live key leaves the checkout closed.
- Deleting an account deletes everything it owns. Its orders stay for the accounts, without the name, phone number or address. A test checks every table.
- The command that loads sample products refuses to touch a live database with customers in it.
- Each staff page asks the database for the person's role on every visit, so someone who leaves the team is out at the next click. A test tries every staff address with every role, and fails if a new address has no rule.
- The staff area asks for the password again after 12 hours, although a shopper stays signed in for 30 days.
- The first owner is named in the server's settings and must confirm that email. After that only an owner can add people, and the last owner cannot be removed.
- The database refuses to change or delete a line of the activity log.
- An uploaded picture is opened, cropped and saved again as a new file. Anything hidden in the original, such as where a phone took the photo, is gone.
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
| 200 shoppers buying 10 mugs at the same moment | 10 sold, 190 told it is gone, nothing refunded. Finished in 14 to 19 seconds |
| 400 pages, 20 requests at a time | All answered, about 46 a second |
| 200 sign-ins, 20 at a time | All answered, about 26 a second |
| Peak memory, website and API together | About 275 MB of the free server's 512 MB |
| Memory to prepare an ordinary 12 megapixel photo | About 57 MB, one picture at a time |
| One search of 46 products | About 10 ms |

The rush ran on the same laptop, with the shoppers, the shop, the database and the stand-in for Paystack all sharing it. Its first run froze the shop: requests that held a database connection waited for a thread, while the threads waited for a connection. The fix and the reason are in `server/app/db.py`.

Uploaded pictures are kept in PostgreSQL, because the free server loses its files whenever it restarts. That needs no other account and keeps pictures in the same backup as the products. Browsers keep each file for a year, so the database is rarely asked. A shop with thousands of photos would move them to file storage, and only `server/app/pictures.py` would change.

Search reads a database view with no index, so it is never out of date. With thousands of products, the words would move to a table with an index, and the filters would move from Python into SQL.
