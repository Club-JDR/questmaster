import { createRouter, createWebHistory, type Router } from "vue-router";

import { routes } from "./routes";

/** The app's router (HTML5 history: same URLs as the Jinja pages). */
export function makeRouter(): Router {
  return createRouter({ history: createWebHistory(), routes });
}
