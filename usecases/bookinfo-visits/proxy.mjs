import { randomUUID } from "node:crypto";
import { createServer, request } from "node:http";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const hopByHop = [
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "te", "trailer", "transfer-encoding", "upgrade",
];

function forwardHeaders(source) {
  const headers = { ...source.headers };
  const connectionFields = (headers.connection || "").toLowerCase().split(",").map((field) => field.trim());
  for (const field of [...hopByHop, ...connectionFields, "x-bookinfo-visit-id"]) {
    delete headers[field];
  }
  return headers;
}

export function createVisitProxy(origin, recordVisit, log = console) {
  let pendingWrites = 0;
  return createServer({ requestTimeout: 30_000, headersTimeout: 10_000 }, (incoming, outgoing) => {
    const upstream = request({
      hostname: origin.hostname,
      port: origin.port,
      method: incoming.method,
      path: incoming.url,
      headers: forwardHeaders(incoming),
      timeout: 15_000,
    }, (response) => {
      const headers = forwardHeaders(response);
      if (incoming.method === "GET" && incoming.url.split("?")[0] === "/productpage"
          && response.statusCode >= 200 && response.statusCode < 300) {
        const id = randomUUID();
        headers["x-bookinfo-visit-id"] = id;
        outgoing.once("finish", () => {
          if (pendingWrites >= 64) {
            log.warn("A Bookinfo visit was skipped because the write queue is full");
            return;
          }
          pendingWrites++;
          Promise.resolve().then(() => recordVisit(id, new Date()))
            .catch((error) => log.error("Could not save a Bookinfo visit", error.code ?? error.name))
            .finally(() => pendingWrites--);
        });
      }
      outgoing.writeHead(response.statusCode, headers);
      response.on("error", () => outgoing.destroy());
      response.pipe(outgoing);
    });

    upstream.on("timeout", () => upstream.destroy(new Error("Bookinfo upstream timed out")));
    upstream.on("error", () => {
      if (outgoing.headersSent) {
        outgoing.destroy();
      } else {
        outgoing.writeHead(502, { "content-type": "text/plain" }).end("Bookinfo is unavailable\n");
      }
    });
    outgoing.on("close", () => {
      if (!outgoing.writableFinished) upstream.destroy();
    });
    incoming.pipe(upstream);
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const { default: pg } = await import("pg");
  const pool = new pg.Pool({
    max: 4,
    connectionTimeoutMillis: 1_000,
    statement_timeout: 1_500,
    query_timeout: 2_000,
  });
  pool.on("error", (error) => console.error("PostgreSQL connection error", error.code ?? error.name));
  const server = createVisitProxy(new URL("http://productpage-origin:9080"), (id, visitedAt) =>
    pool.query("INSERT INTO public.bookinfo_page_views (id, visited_at) VALUES ($1, $2)", [id, visitedAt]));
  server.listen(9080, "0.0.0.0");
  process.once("SIGTERM", () => server.close(() => void pool.end()));
}
