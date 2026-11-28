/**
 * Runtime values of the deployment, served by the front container as
 * `/config.json` (docker/front/default.conf.template). No user data.
 */

import { reactive, readonly } from "vue";

export interface FrontConfig {
  version: string;
  siteUrl: string;
  /** Google API key of the PageSpeed audits (a browser key, restricted to QuestMaster); empty: Google's keyless quota. */
  pagespeedKey: string;
}

const config = reactive<FrontConfig>({ version: "", siteUrl: "https://club-jdr.fr", pagespeedKey: "" });

/** The runtime config: the defaults until `loadConfig()` answers, then the deployment's. */
export function frontConfig(): Readonly<FrontConfig> {
  return readonly(config);
}

/** Load the deployment's config; the defaults stay when there is none (`vite`, offline). */
export async function loadConfig(): Promise<void> {
  try {
    const response = await fetch("/config.json", { credentials: "omit" });
    if (!response.ok) return;
    const loaded = (await response.json()) as Partial<FrontConfig>;
    if (loaded.version) config.version = loaded.version;
    if (loaded.siteUrl) config.siteUrl = loaded.siteUrl;
    if (loaded.pagespeedKey) config.pagespeedKey = loaded.pagespeedKey;
  } catch {
    // Not JSON (the dev server's fallback page) or no network.
  }
}
