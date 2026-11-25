import { afterEach } from "vitest";

import { clearCache } from "@shared/resourceCache";

// Module state: without this, a test would start with the previous one's answers.
afterEach(clearCache);
