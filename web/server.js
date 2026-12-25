// The website's production server. It exists to set caching, which the standard one does
// not do for pictures.
import { createRequestHandler } from "@react-router/express";
import compression from "compression";
import express from "express";
import * as build from "./build/server/index.js";

const app = express();
app.disable("x-powered-by");
// The host receives https and passes the visit on as http, with a note that says so. The shop
// refuses forms sent from another address, and without the note its own address looks wrong.
app.set("trust proxy", 1);
app.use(compression());

// These names change whenever the contents do, so a browser never needs to ask again.
app.use("/assets", express.static("build/client/assets", { immutable: true, maxAge: "1y" }));
// Picture names stay the same when a picture is redrawn, so ask again after a week.
app.use("/pictures", express.static("build/client/pictures", { maxAge: "7d" }));
app.use(express.static("build/client", { maxAge: "1h" }));

app.all("*", createRequestHandler({ build }));

const port = Number(process.env.PORT ?? 5680);
const server = app.listen(port, process.env.HOST ?? "127.0.0.1", () => {
  console.log(`The shop is open on port ${port}`);
});

// Let pages being sent finish before a new version takes over.
process.on("SIGTERM", () => server.close(() => process.exit(0)));
