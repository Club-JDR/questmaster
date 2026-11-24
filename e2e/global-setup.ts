/**
 * Seeds the E2E data set in the running back container (`flask e2e-seed`) and
 * keeps its output (fixture names, one refresh token per logged-in test) for
 * the tests: see the `loggedIn` fixture in fixtures.ts.
 */
import { mkdirSync, rmSync, writeFileSync } from "node:fs";

import { flask } from "./flask";
import { SEED_FILE, SESSIONS, STATE_DIR } from "./fixtures";

const PREFIX = "E2E_SESSION=";

export default function globalSetup(): void {
  const output = flask(`e2e-seed --sessions ${SESSIONS}`);
  const line = output.split(/\r?\n/).find((candidate) => candidate.startsWith(PREFIX));
  if (!line) throw new Error(`e2e-seed printed no session:\n${output}`);

  rmSync(STATE_DIR, { recursive: true, force: true });
  mkdirSync(STATE_DIR, { recursive: true });
  writeFileSync(SEED_FILE, line.slice(PREFIX.length));
}
