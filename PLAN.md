# Dot & Tile: full online shop

Status: approved on 24 December 2026, with the name Dot & Tile. Stages 1 to 6 are built. The shop went live on 25 December 2026 with stages 1 and 2.

Dot & Tile is a shop for everyday things printed with its own patterns: cushions, tote bags, mugs, T-shirts, notebooks and posters. Shoppers can choose a product first, or choose a pattern first and see it on everything. Staff run the whole shop from a private area.

It is one shop, not a marketplace. The products are samples and payments are in test mode, so no money moves yet.

## Why this shop

- **Patterns give us our own pictures.** We draw the patterns and products ourselves, so there are no photo licences to worry about and no stock photos.
- **Sizes and colours are real.** A T-shirt in five sizes and three colours has fifteen separate stock counts, which is where shops get difficult.
- **"Shop by pattern" is something to remember.** Most demo shops look like the same template.

## What it must prove

| Claim | Proof |
|---|---|
| Stock is never oversold | A load test where many shoppers compete for the last few items, with the results published |
| Money is always explained | Every order's items, discount, delivery, payment and refunds add up, checked by a command |
| It works for everyone | Full checkout by keyboard, and at phone size |
| It is fast | Page speed measured and published for the home, listing and product pages |
| It is safe | Tests that try to read another person's order, change a price and enter the staff area |

## The hardest problem: stock during payment

Two people want the last mug. Both press "Pay" and both have money. The rules:

1. Items in a basket are **not** held. The page says so when little is left.
2. Starting payment holds the items for 15 minutes. The stock row is locked while the hold is made, so only one of the two gets it.
3. A hold has an end time, and an expired hold stops counting at once. Nothing depends on a clean-up job running on time.
4. A successful payment turns the hold into a sale.
5. If payment arrives after the hold ended, the shop takes the items if they are still there. If not, it refunds the payment automatically and tells the shopper.
6. Every change in stock is a line in a history: received, sold, returned, damaged, corrected. The current count must always equal the sum of the lines.

## What a product is

A product is one item in one pattern, such as "Tee in Harbour Grid". Under it are the versions a shopper can buy. Every version has a size, and T-shirts and tote bags also have a colour. Each version has its own price and stock count. A few items are not made in every pattern, and the shop says so.

## Technology

| Part | Choice | Reason |
|---|---|---|
| API | FastAPI, SQLAlchemy, Alembic, Python | It checks every input and describes itself, so the website's types can be made from it |
| Database | PostgreSQL | Row locks for stock, and built-in search good enough for one shop |
| Website | React, TypeScript, React Router with server rendering | Search engines and slow phones get a complete page |
| Background work | A job table in PostgreSQL | No second service to host, and a job is saved in the same transaction as the order it belongs to |
| Payments | Paystack test mode | It serves Ghana directly. Stripe's own accounts do not appear to be open to Ghanaian businesses |
| Pictures | Our own drawings, prepared as WebP files in several sizes | Small files, no licences |
| Staff picture uploads | Kept in PostgreSQL, in three sizes | Render's free servers lose their files whenever they restart or sleep. The database needs no extra account, and browsers keep each file for a year |
| Hosting | One Docker image on Render, database on Neon | One address keeps sign-in cookies simple |

Prices are in Ghana cedis, stored as whole pesewas, and include tax. Exact versions are chosen when stage 1 starts.

**To test early:** the website and the API share one small free server with 512 MB of memory. Memory use is measured at the end of stage 1. If they do not fit, the website moves to a second free service.

**Free servers sleep** after 15 minutes without visitors and take about a minute to wake. Page speeds are published for a server that is awake, and the case study says so. Background jobs run when the server wakes, so no rule may depend on a job running on time.

Python follows PEP 8, checked automatically from the first commit.

## Stages

Each stage ends with passing tests and a browser check at desktop and phone size.

| Stage | What gets built | Main skill shown |
|---|---|---|
| 1. Browse | Categories, patterns, product pages with sizes and colours, stock history, server-rendered pages, product drawings, automated checks | Data modelling, server rendering, image handling |
| 2. Find and go live | Search that forgives spelling mistakes, filters, sorting, page details for search engines, first live version | PostgreSQL search, web performance, deployment |
| 3. Basket and accounts | Basket without an account, joined to the account at sign-in, addresses, wish list, email confirmation, password reset, account deletion | Sessions, security, joining data safely |
| 4. Checkout | Delivery options, stock holds, Paystack test payment, signed webhooks, orders, load test | Concurrency, payments, load testing |
| 5. Staff area | Products, picture uploads, stock, order packing and delivery, staff roles, activity log | Permissions, admin design, file uploads |
| 6. After the sale | Order emails, tracking, cancellations, returns, full and part refunds | Order states, background jobs, failure handling |
| 7. Selling more | Discount codes, reviews from real buyers only, low-stock alerts, sales reports | Business rules, reporting in SQL |
| 8. Finish | Accessibility check, speed check, security check, staff area on a separate copy with sample data, case study | Running a finished product |

The shop goes live after stage 2, so there is something to show early.

## Rules that hold in every stage

- The server works out every price. A price sent by the browser is ignored.
- An order copies the product name, pattern, size, price and address. Later changes to a product never change an old order.
- Discounts are split across the items in whole pesewas, so a part refund is always exact.
- Paystack is asked directly before an order is marked as paid. A returning browser proves nothing.
- Every payment and refund has its own fixed reference, so trying again cannot charge or refund twice.
- Orders are never deleted. They move through fixed states: awaiting payment, paid, packed, sent, delivered. Cancelled and expired are the two other endings.
- Returns and refunds are records of their own, linked to the order's items. An order can have one item returned and the rest kept.
- An order needs an account with a confirmed email, so the shop can always reach the person who paid. The first plan had guest orders with a private link; that can be added later.
- Delivery costs GH₵ 20 in Greater Accra, or GH₵ 45 for the next working day, and GH₵ 35 elsewhere. These are sample prices.
- When an account is deleted, its orders stay without the name, phone number or address. Unpaid ones are cancelled.
- Staff see only what their role needs. Every staff change is logged.

## After the sale

Decided while building stage 6.

- A shopper can cancel until the order is packed. After that only the owner can, and gives a reason.
- A return can be asked for within 14 days of delivery, one open request per order. These are sample terms.
- The refund for a return is the price of the items that arrived. The delivery fee is not given back.
- Items that arrive damaged are recorded in the stock history and not sold again.
- Only the owner gives part refunds or cancels a packed order. Packers answer returns and receive them.
- News that a parcel was sent or delivered waits five minutes, so a wrong click can be undone before anyone is told.

## Real accounts, test payments

Decided on 25 December 2026. The shop is no longer a demo with made-up shoppers.

- **Accounts are real.** People use their own email and address. That brings duties: a privacy page, password reset, and account deletion.
- **Payments stay in Paystack's test mode.** No money moves. Until that changes, the shop says plainly that it does not take real orders, so nobody waits for a parcel.
- **Emails are real**, starting with email confirmation and password reset. Checkout asks for a confirmed email. Order emails come in stage 6.
- **Customer data is never rebuilt or wiped.** The command that loads sample products refuses a live database with customers in it.
- **The staff area is private.** It holds real names and addresses, so there is no open one-click view. Visitors can be shown it with sample data on a separate copy.

Before real money: real products, someone to print and deliver them, a verified Paystack business, refund terms, and advice on Ghana's data protection and tax rules. The rule for deleted accounts with orders also needs checking, because sales records must be kept for some time.

## Design

**Idea:** the shop is quiet and the patterns are loud. Pages are white with dark ink text. Strong colour comes from the products and from tiles of pattern.

**Dots and tiles:** the name sets the shapes. Pictures and patterns are square tiles. Things to press, such as buttons, sizes and the search box, are round.

**The memorable part:** the front page is a wall of tiles that shows everything made in one pattern, with prices. Choosing another pattern reprints the whole wall. The choice is part of the page address, so it can be shared, and it works without animation for people who turn motion off.

| Use | Colour | Contrast |
|---|---|---|
| Text | Ink `#1B1F3B` on white | 16.1 to 1 |
| Quiet text | Slate `#5A5F7D` on white | 6.2 to 1 |
| Buttons and links | Cobalt `#2340D9` on white | 7.5 to 1 |
| Highlight, such as "Only 3 left" | Ink on yellow `#FFC53D` | 10.2 to 1 |
| Errors | Red `#B3261E` on white | 6.5 to 1 |
| Success | Green `#1C7A4B` on white | 5.3 to 1 |
| Soft background | Mist `#F2F3F9` | |

All text colours pass the 4.5 to 1 accessibility minimum. Meaning is never shown by colour alone.

**Type:** Familjen Grotesk for headings and Figtree for everything else, served from our own site.

**Home page**

```
+----------------------------------------------------------+
| Dot & Tile  Cushions Bags Mugs Tees Paper  Search  Basket |
+----------------------------------------------------------+
|  Pick a pattern.          +-----------------+--------+   |
|  Put it on something.     |                 |  tote  |   |
|                           |     cushion     +--------+   |
|  Pattern: Harbour Grid    |                 |  mug   |   |
|  [][][][][][][][]         +--------+--------+--------+   |
|  ( Shop Harbour Grid )    |  tee   |notebook| poster |   |
|                           +--------+--------+--------+   |
+----------------------------------------------------------+
|  Shop by type:   five tiles                              |
|  All patterns:   eight tiles, each with its story        |
+----------------------------------------------------------+
```

**Product page**

```
+-----------------------------+----------------------------+
|                             |  Shop / Tees               |
|                             |  Tee in Harbour Grid       |
|      large picture          |  GH₵ 140                   |
|                             |  Pattern  [][][][][][][][] |
|                             |  Colour   ( ) ( ) ( )      |
|                             |  Size     (S)(M)(L)(XL)    |
|  [ ] [ ] small pictures     |  ( Add to basket )         |
+-----------------------------+----------------------------+
|  Also in Harbour Grid:  mug   cushion   notebook         |
+----------------------------------------------------------+
```

On phones, "Add to basket" stays within reach at the bottom.

**Staff area:** same colours and type, no patterns, compact tables. The first screen lists what needs doing: orders to pack, returns to decide, stock running low.

## Name

**Dot & Tile** is the suggested name. It is short, easy to spell and describes patterns.

This is not a trademark check. Do one before using the name for a real business.

## Not planned

Many sellers, real payments for now, several currencies, tax by country, live courier prices, gift cards, a mobile app and saved cards.

## Sample data

About 8 patterns, 6 kinds of product and 40 to 50 products, with invented shoppers and orders for local work and tests. None of it is loaded into the live shop, apart from the products.
