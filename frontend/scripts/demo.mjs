// Browser tests for the demo build. A script, because Windows and Linux set variables differently.
import { spawnSync } from "node:child_process";

const { status } = spawnSync("npx playwright test", { shell: true, stdio: "inherit", env: { ...process.env, E2E_DEMO: "1" } });
process.exit(status ?? 1);
