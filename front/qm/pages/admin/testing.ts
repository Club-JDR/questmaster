/**
 * Vitest helpers for the admin pages: mount a page inside the admin shell, on
 * a router holding only the routes under test. Each test file mocks
 * `@shared/api/client` and `@shared/composables/useSession` itself (`vi.mock`
 * is hoisted per file).
 */

import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { defineComponent, h } from "vue";
import { createMemoryHistory, createRouter, RouterView, type Router, type RouteRecordRaw } from "vue-router";

import AdminShell from "../../components/admin/AdminShell.vue";

/** The app's admin rendering: the page inside the admin shell. */
const Shell = defineComponent({
  render: () => h(AdminShell, null, { default: () => h(RouterView) }),
});

const Blank = defineComponent({ render: () => h("p", "liste") });

/**
 * Mount the admin shell at a URL.
 *
 * @param routes - The routes under test (`/admin/` is added).
 * @param url - Where to start.
 * @returns The mounted shell and its router.
 */
export async function mountAdmin(
  routes: RouteRecordRaw[],
  url: string,
): Promise<{ wrapper: VueWrapper; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/admin/", component: Blank, meta: { admin: "panel" } }, ...routes],
  });
  await router.push(url);
  const wrapper = mount(Shell, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

/**
 * Click a row's delete button, then confirm in its dialog.
 *
 * @param wrapper - The mounted shell.
 * @param name - The button's name after "Supprimer ".
 */
export async function confirmDelete(wrapper: VueWrapper, name: string): Promise<void> {
  await wrapper.get(`button[aria-label="Supprimer ${name}"]`).trigger("click");
  const dialog = wrapper.findAll("dialog").find((each) => each.text().includes(`Supprimer ${name}`))!;
  await dialog
    .findAll("button")
    .find((button) => button.text() === "Supprimer")!
    .trigger("click");
  await flushPromises();
}
