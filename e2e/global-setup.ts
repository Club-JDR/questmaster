/**
 * Seeds the E2E data set in the running back container (`flask e2e-seed`) and
 * keeps its output (fixture names, one refresh token per logged-in test) for
 * the tests: see the `loggedIn` fixture in fixtures.ts.
 */
import { execSync } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";

import { SEED_FILE, SESSIONS, STATE_DIR } from "./fixtures";

const SEED_COMMAND =
  process.env.E2E_SEED_COMMAND ??
  "docker compose -f docker-compose.yml -f docker-compose.e2e.yml exec -T back flask --app qm e2e-seed";
const PREFIX = "E2E_SESSION=";

export default function globalSetup(): void {
  const output = execSync(`${SEED_COMMAND} --sessions ${SESSIONS}`, {
    cwd: `${import.meta.dirname}/..`,
    encoding: "utf-8",
    stdio: ["ignore", "pipe", "pipe"], // the app's logs (stderr) only matter on failure
  });
  const line = output.split(/\r?\n/).find((candidate) => candidate.startsWith(PREFIX));
  if (!line) throw new Error(`e2e-seed printed no session:\n${output}`);

  rmSync(STATE_DIR, { recursive: true, force: true });
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(SEED_FILE, line.slice(PREFIX.length));
}
