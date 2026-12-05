// Local Postgres + pgvector over the Postgres wire protocol, backed by PGlite.
// Use this when you cannot install PostgreSQL or Docker:
//   npm install
//   npm start            # listens on 127.0.0.1:5432, data in ./data
//
// Point backend/.env at it:
//   DATABASE_URL=postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/postgres?sslmode=disable
import { PGlite } from "@electric-sql/pglite";
import { vector } from "@electric-sql/pglite-pgvector";
import { PGLiteSocketServer } from "@electric-sql/pglite-socket";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const port = Number(process.env.PGLITE_PORT || 5432);
const host = process.env.PGLITE_HOST || "127.0.0.1";
const dataDir = process.env.PGLITE_DATA || path.join(here, "data");

const db = await PGlite.create({ dataDir, extensions: { vector } });
await db.exec("CREATE EXTENSION IF NOT EXISTS vector;");

const server = new PGLiteSocketServer({ db, port, host, maxConnections: 10 });
await server.start();
console.log(`PGlite (Postgres + pgvector) listening on ${host}:${port} (data: ${dataDir})`);

let stopping = false;
async function shutdown() {
  if (stopping) return;
  stopping = true;
  console.log("stopping PGlite…");
  await server.stop();
  await db.close();
  process.exit(0);
}
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
