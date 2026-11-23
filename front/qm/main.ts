// Phosphor icon fonts.
import "@phosphor-icons/web/regular";
import "@phosphor-icons/web/bold";
import "@phosphor-icons/web/fill";
import "./main.css";

import { createApp } from "vue";

import { installRouteA11y } from "@shared/a11y";
import { loadConfig } from "@shared/config";
import { installEasterEgg } from "@shared/easterEgg";

import App from "./App.vue";
import { installErrorHandler } from "./errorHandler";
import { makeRouter } from "./router";
import { installSessionEnd } from "./sessionEnd";

void loadConfig();

const router = makeRouter();
const app = createApp(App).use(router);
installErrorHandler(app, router);
installSessionEnd(router);
const shell = app.mount("#app") as unknown as { announce: (message: string) => void };
installRouteA11y(router, (message) => shell.announce(message));
installEasterEgg();
