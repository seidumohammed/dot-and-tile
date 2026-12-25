# Putting the shop online

The website and API run together in one container on Render. The database is on Neon. Both have free plans. Terms change, so look at [Render's free plan](https://render.com/docs/free) and [Neon's pricing](https://neon.com/pricing) before you start.

Never paste a password or connection string into a chat, an issue or a file in this project.

## Steps

1. **GitHub.** Create a repository and push this folder. Wait for the three checks (server, web and image) to pass. The image check builds the container and opens the shop with 512 MB of memory, the same as the free server.
2. **Neon.** Create a project in Frankfurt and a database called `dot_tile`. Copy the **direct** connection string, not the pooled one, because database changes run through it at start-up.
3. **Render.** Choose **New**, then **Blueprint**, and pick the repository. Render reads `render.yaml` and asks for `DATABASE_URL`. Paste the Neon connection string there. If Render asks for a card or shows a price, stop and check that the plan is **Free**.
4. **Wait for the first start.** It creates the tables and fills the shop. Later starts leave the data alone.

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
- Sharing a product link in a message shows its picture.
- `/sitemap.xml` lists addresses that start with the live address.

## What to expect on the free plan

- The app sleeps after 15 minutes without visitors, and the next visit takes about a minute. Open it yourself shortly before showing it to anyone.
- All free apps in one Render account share 750 hours a month. That is enough for one app that never sleeps, so do not use a service that keeps this one awake.

## Settings

| Name | Value | What it does |
|---|---|---|
| `DATABASE_URL` | from Neon | The database |
| `DEMO_MODE` | `true` | Lets an empty shop be filled with made-up products |
| `ALLOW_INDEXING` | `false` | Asks search engines to leave the shop out. The shop is made up, so this is off until you decide otherwise |
| `SITE_URL` | not set | Needed on SnapDeploy, or with your own domain. Render supplies its own address |
