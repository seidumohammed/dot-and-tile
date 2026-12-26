# Putting the shop online

The website and API run together in one container on Render. The database is on Neon. Both have free plans. Terms change, so look at [Render's free plan](https://render.com/docs/free) and [Neon's pricing](https://neon.com/pricing) before you start.

Never paste a password or connection string into a chat, an issue or a file in this project.

## Steps

1. **GitHub.** Create a repository and push this folder. Wait for the three checks (server, web and image) to pass. The image check builds the container and opens the shop with 512 MB of memory, the same as the free server.
2. **Neon.** Create a project in Frankfurt and a database called `dot_tile`. Copy the **direct** connection string, not the pooled one, because database changes run through it at start-up.
3. **Render.** Choose **New**, then **Blueprint**, and pick the repository. Render reads `render.yaml` and asks for `DATABASE_URL`. Paste the Neon connection string there. If Render asks for a card or shows a price, stop and check that the plan is **Free**.
4. **Wait for the first start.** It creates the tables and fills the shop. Later starts leave the data alone.

## Email

Render's free plan [blocks the usual email ports](https://render.com/docs/free), so the shop sends through [Brevo's](https://www.brevo.com/pricing/) web address instead. Its free plan allows 300 emails a day.

1. Create a Brevo account.
2. Add a sender under **Senders, domains, IPs** in the settings, and enter the code that Brevo emails to it.
3. Create an API key under **SMTP & API**. Copy it straight away, and never put it in a file in this project or in a message.
4. Send yourself a test. From the `server` folder, run `python -m app.try_email`. It asks for the key without showing or saving it.
5. In Render, open the shop's **Environment** page and add `BREVO_API_KEY`, `MAIL_FROM` (the sender) and `CONTACT_EMAIL`.
6. Once the new version is live, create an account with your own email and use "Forgotten your password?" to check the whole path.

The same settings send the order emails: paid, sent, delivered, cancelled, refunds and returns. Without them the emails wait, and any older than three days are dropped.

**Use your own domain before real customers arrive.** Brevo [replaces a free address](https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders), such as Gmail, with one of its own. That is enough for a test, but shoppers would see an address they do not know. With a domain, [add Brevo's records to it](https://help.brevo.com/hc/en-us/articles/12163873383186-Authenticate-your-domain-with-Brevo-Brevo-code-DKIM-DMARC) and change `MAIL_FROM`.

**If emails stop after some weeks,** Brevo may be blocking Render. It [learns which servers use the key](https://help.brevo.com/hc/en-us/articles/5740111683858-Authorize-and-block-IP-addresses-for-API-and-SMTP-security), and can block new ones after 30 days without a new address. Add the outbound addresses that Render lists for the shop to Brevo's **Authorized IPs**. The shop's log says "An email was not sent" when this happens.

## Test payments

The checkout stays closed until there is a Paystack test key. Orders also need a confirmed email, so set up email first.

1. Create a free Paystack account and leave it in **test mode**. You do not need to verify a business for this.
2. In Paystack's settings, find the API keys and webhooks. Set the test webhook address to `https://dot-and-tile.onrender.com/paystack`.
3. Copy the **test secret key**, which starts with `sk_test_`. In Render, open the shop's **Environment** page and add it as `PAYSTACK_SECRET_KEY`. Never put it in a file or a message.
4. Once the new version is live, buy something with Paystack's [test card](https://paystack.com/docs/v2/gh/payments/channels/cards) 4084 0840 8408 4081, CVV 408 and any future date. The order should say it is paid.
5. In Paystack, look at the webhook's deliveries and check that the shop answered 200.
6. Check refunds. In the staff area, give two part refunds on that order, one after the other. Paystack's dashboard should show exactly two, with the right amounts, and the order page should show both as paid back once Paystack has processed them.
7. Cancel a second test order before packing it, and check that the full amount is refunded once.

The shop was built and tested with a stand-in for Paystack, so steps 4 to 7 are the first test against the real one. Steps 6 and 7 matter most: they rest on what Paystack's documents say, which the stand-in only imitates. The shop refuses live keys on purpose. Real money needs the steps at the end of [PLAN.md](../PLAN.md) first.

If Paystack's messages cannot reach the shop, orders still complete, because the shop also asks Paystack itself.

## The staff area

Set up email first, because the owner's email has to be confirmed.

1. In Render, open the shop's **Environment** page and add `OWNER_EMAIL` with the email you want to use as the owner.
2. Once the new version is live, create an account with that email, or sign in if you have one. Open the link the shop emails you.
3. Your account page now has **Open the staff area**.
4. Add other people under **Team**. They need a confirmed account first. Give each person the smallest role that covers their work.

Use a long password that you use nowhere else, because this account can see every customer's address. `OWNER_EMAIL` does nothing once the shop has an owner, so you can remove it afterwards.

## Before real people sign up

- Add `CONTACT_EMAIL`, so people have someone to write to.
- Read the [privacy page](https://dot-and-tile.onrender.com/privacy) and check that every sentence is true for you.
- Check whether you must register with Ghana's [Data Protection Commission](https://dataprotection.org.gh). This guide is not legal advice.

## Using SnapDeploy instead of Render

Do steps 1 and 2 above, then:

1. In SnapDeploy, create a container from the GitHub repository, on the `main` branch. It finds the `Dockerfile` by itself. Choose the free size.
2. Add `DATABASE_URL`, `DEMO_MODE` and `ALLOW_INDEXING` from the table below. Do not add `PORT`, because SnapDeploy sets it.
3. If it asks for a health check address, use `/healthz`.
4. Deploy, and copy the address it gives you.
5. Add `SITE_URL` with that address, starting with `https://` and with no slash at the end, then deploy again. Shared links and the sitemap need it.

Its free plan allows 100 running hours a month across all containers and 5 deploys in 12 hours, and failed builds count. See [its deployment guide](https://snapdeploy.dev/docs/deployment).

## Check it

- `/healthz` answers `{"status":"ok"}`.
- The home page changes when you pick a pattern.
- Searching for `cushon` shows cushions.
- With a Paystack key, the basket has a **Check out** button.
- Sharing a product link in a message shows its picture.
- `/sitemap.xml` lists addresses that start with the live address.

## What to expect on the free plan

- The app sleeps after 15 minutes without visitors, and the next visit takes about a minute. Open it yourself shortly before showing it to anyone.
- All free apps in one Render account share 750 hours a month. That is enough for one app that never sleeps, so do not use a service that keeps this one awake.

## Settings

| Name | Value | What it does |
|---|---|---|
| `DATABASE_URL` | from Neon | The database |
| `DEMO_MODE` | `true` | Lets an empty shop be filled with sample products |
| `ALLOW_INDEXING` | `false` | Asks search engines to leave the shop out. Leave it off until the shop can take orders |
| `OWNER_EMAIL` | your email | Makes that account the first owner, once its email is confirmed |
| `BREVO_API_KEY` | from Brevo | Sends password reset emails. Without it, the shop says it cannot send email |
| `MAIL_FROM` | your sender address | The address emails come from. Brevo must have verified it |
| `CONTACT_EMAIL` | your public address | Shown on the privacy page for questions and requests |
| `PAYSTACK_SECRET_KEY` | from Paystack, starts with `sk_test_` | Opens the checkout, in test mode only |
| `MAIL_TO_LOG` | not set | Never set this on the live shop. It writes reset links to the log, where anyone who reads them can use them |
| `SITE_URL` | not set | Needed on SnapDeploy, or with your own domain. Render supplies its own address |
