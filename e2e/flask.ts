/** Runs the app's `flask` commands in the back container. */
import { execSync } from "node:child_process";

const FLASK =
  process.env.E2E_FLASK_COMMAND ??
  "docker compose -f docker-compose.yml -f docker-compose.e2e.yml exec -T back flask --app qm";

/** Run `flask <command>`; its output. The app's logs (stderr) only matter on failure. */
export function flask(command: string): string {
  return execSync(`${FLASK} ${command}`, {
    cwd: `${import.meta.dirname}/..`,
    encoding: "utf-8",
    stdio: ["ignore", "pipe", "pipe"],
  });
}
