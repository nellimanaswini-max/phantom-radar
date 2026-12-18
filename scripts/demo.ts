/**
 * One-command offline demo launcher (`cd web && pnpm demo` or `make demo`).
 *
 * Builds the Next.js production app with `NEXT_PUBLIC_DATA_SOURCE=demo`
 * (bundled synthetic snapshot, zero .env required) and serves it locally.
 */
import { spawn, spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const WEB_DIR = path.join(REPO_ROOT, "web");
const NEXT_BIN = path.join(WEB_DIR, "node_modules", "next", "dist", "bin", "next");

const host = process.env.DEMO_HOST || "127.0.0.1";
const port = process.env.DEMO_PORT || "3000";
const demoUrl = `http://${host}:${port}`;

const demoEnv: NodeJS.ProcessEnv = {
  ...process.env,
  NEXT_PUBLIC_DATA_SOURCE: "demo",
};

console.log(
  `[phantom-radar demo] Building production bundle with NEXT_PUBLIC_DATA_SOURCE=demo...`,
);

const buildResult = spawnSync(process.execPath, [NEXT_BIN, "build"], {
  cwd: WEB_DIR,
  env: demoEnv,
  stdio: "inherit",
});

if (buildResult.status !== 0) {
  process.exit(buildResult.status ?? 1);
}

console.log(`[phantom-radar demo] Serving offline demo at ${demoUrl}`);
console.log(`[phantom-radar demo] Guided tour: ${demoUrl}/tour`);

const server = spawn(
  process.execPath,
  [NEXT_BIN, "start", "--hostname", host, "--port", port],
  {
    cwd: WEB_DIR,
    env: demoEnv,
    stdio: "inherit",
  },
);

for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.on(signal, () => {
    server.kill(signal);
  });
}

server.on("exit", (code) => {
  process.exit(code ?? 0);
});
