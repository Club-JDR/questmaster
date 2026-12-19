import { flushPromises } from "@vue/test-utils";
import { beforeEach, expect, it, vi } from "vitest";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import type { TodoTemplate } from "../../admin/todos";
import { confirmDelete, mountAdmin } from "./testing";
import TodoTemplateFormPage from "./TodoTemplateFormPage.vue";
import TodoTemplatesAdminPage from "./TodoTemplatesAdminPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({
    session: { status: "authenticated", user: { id: "1", is_admin: true, permissions: [] } },
    ready: Promise.resolve(),
  }),
}));

const meta = { admin: { permission: null } };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/todo/modeles/", component: TodoTemplatesAdminPage, meta },
  { path: "/admin/todo/modeles/new", component: TodoTemplateFormPage, meta },
  { path: "/admin/todo/modeles/:id/edit", component: TodoTemplateFormPage, meta },
];
const TEMPLATE: TodoTemplate = {
  id: 4,
  name: "Demande de système",
  origins: ["message"],
  keywords: ["système", "jeu"],
  steps: ["Vérifier", "Créer le système"],
  button_label: "Nouveau système",
  button_url: "/admin/systems/new?tache={tache}",
  enabled: false,
};

beforeEach(() => {
  apiSend.mockReset().mockResolvedValue(undefined);
  apiGet.mockReset().mockImplementation((path: string) => Promise.resolve(path === "/todo-templates/" ? [TEMPLATE] : TEMPLATE));
});

it("lists the templates and deletes one", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/todo/modeles/");
  const row = wrapper.get("tbody tr").text();
  for (const text of ["Désactivé", "Message d'un membre", "système, jeu", "Vérifier", "Nouveau système"]) expect(row).toContain(text);

  await confirmDelete(wrapper, TEMPLATE.name);
  expect(apiSend).toHaveBeenCalledExactlyOnceWith("delete", "/todo-templates/{id}/", { id: 4 });
});

it("creates a template, a keyword and a subtask per line", async () => {
  const { wrapper, router } = await mountAdmin(ROUTES, "/admin/todo/modeles/new");
  await wrapper.get("#name").setValue(" Salon ");
  await wrapper.get('input[value="report_other"]').setValue(true);
  await wrapper.get("#keywords").setValue("salon\n\n archiver ");
  await wrapper.get("#steps").setValue("Voir");
  await wrapper.get("#button-label").setValue("Guide");
  await wrapper.get("#button-url").setValue(" https://exemple.org ");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();

  expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/todo-templates/", {}, {
    name: "Salon",
    origins: ["message", "report_other"],
    keywords: ["salon", "archiver"],
    steps: ["Voir"],
    button_label: "Guide",
    button_url: "https://exemple.org",
    enabled: true,
  });
  expect(router.currentRoute.value.path).toBe("/admin/todo/modeles/");
});

it("fills the form of a template, and words a refusal", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/todo/modeles/4/edit");
  expect(wrapper.get<HTMLTextAreaElement>("#keywords").element.value).toBe("système\njeu");
  expect(wrapper.get<HTMLInputElement>("#button-label").element.value).toBe("Nouveau système");

  apiSend.mockRejectedValue(new ApiError(400, "VALIDATION_ERROR", "no", { field: "keywords" }));
  await wrapper.get("#keywords").setValue("");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(wrapper.get('[aria-live="polite"] .alert').text()).toContain("Il faut des mots-clés");
});
