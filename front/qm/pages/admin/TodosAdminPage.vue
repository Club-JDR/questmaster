<script setup lang="ts">
/**
 * The admins' todo (`/admin/todo/`, admins only): the tasks left, by deadline,
 * those to be taken first; the finished ones (the journal) with `état:faites`.
 * `?tache=<id>`, the address the Discord messages link to, unfolds that task,
 * shown on its own when the list does not hold it. The bot mirrors every
 * change in the admins' channel; what is done there shows here within half a minute.
 * Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SmartSearch from "@shared/components/SmartSearch.vue";
import { useAction } from "@shared/composables/useAction";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { quote } from "@shared/search/query";

import { ADMIN_PAGE_SIZE, isInUse, type ActionStatus } from "../../admin/lists";
import { compactQuery, useAdminSearch, valueParam } from "../../admin/search";
import { replyRefusal, type Todo, todoError, todoSearchSchema } from "../../admin/todos";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import TodoCard from "../../components/admin/TodoCard.vue";
import TodoFinishDialog from "../../components/admin/TodoFinishDialog.vue";
import TodoFormDialog from "../../components/admin/TodoFormDialog.vue";
import TodoReplyDialog from "../../components/admin/TodoReplyDialog.vue";
import AutoRefreshSwitch from "../../components/AutoRefreshSwitch.vue";
import StaleToast from "../../components/StaleToast.vue";
import { TODO_TOUR } from "../../tours";

const REFRESH_MS = 30_000;

const route = useRoute();
const { session } = useSession();
const me = computed(() => session.user?.id ?? "");

// ── The lists ──
const counts = useResource(() => apiGet("/todos/counts/"), { immediate: false });
const schema = computed(() => todoSearchSchema(counts.data.value));
const { search, page, parsed, setSearch } = useAdminSearch(() => schema.value);
const apiQuery = computed(() =>
  compactQuery({
    view: valueParam(parsed.value, "état") as "unassigned" | "mine" | "done" | undefined,
    source: valueParam(parsed.value, "origine") as Todo["source"] | undefined,
    done_by: valueParam(parsed.value, "par"),
    search: parsed.value.text || undefined,
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
  }),
);
const todos = useResource(() => apiGet("/todos/", {}, apiQuery.value), { immediate: false });
// `par:` names who finished tasks: known once the counts are there.
const firstLoad = counts.load().then(() => {
  watch(() => JSON.stringify(apiQuery.value), () => void todos.load());
  return todos.load();
});
const items = computed<Todo[]>(() => todos.data.value?.items ?? []);

const quick = computed(() => {
  const { open = 0, unassigned = 0, mine = 0, reports = 0, done = 0, finishers = [] } = counts.data.value ?? {};
  const people = apiQuery.value.view === "done" ? finishers : [];
  return [
    { label: `À traiter (${open})`, query: "" },
    { label: `À prendre (${unassigned})`, query: "état:à-prendre" },
    { label: `Mes tâches (${mine})`, query: "état:à-moi" },
    { label: `Signalements (${reports})`, query: "origine:signalement" },
    { label: `Journal (${done})`, query: "état:faites" },
    ...people.map(({ user, count }) => ({
      label: `${user.name} (${count})`,
      query: `état:faites par:${quote(user.name)}`,
      group: "people",
    })),
  ].map((item) => ({ ...item, replaces: true }));
});

const GROUPS: { status: Todo["status"]; title: string }[] = [
  { status: "unassigned", title: "À prendre" },
  { status: "taken", title: "En cours" },
  { status: "done", title: "Tâches faites" },
];
const groups = computed(() =>
  GROUPS.map((group) => ({
    ...group,
    items: items.value.filter((todo) => todo.status === group.status),
  })).filter((group) => group.items.length),
);

// ── The task a Discord message links to ──
const list = ref<HTMLElement | null>(null);
/** Move to a task's title; whether it is on the page. */
async function focusTask(id: number): Promise<boolean> {
  await nextTick();
  const title = list.value?.querySelector<HTMLElement>(`[data-todo="${id}"] [data-todo-title]`);
  title?.focus();
  return Boolean(title);
}

const unfolded = ref(new Set<number>());
const askedId = computed(() => {
  const id = Number(route.query.tache);
  return Number.isInteger(id) && id > 0 ? id : null;
});
const asked = useResource(() => apiGet("/todos/{todoId}/", { todoId: askedId.value! }), { immediate: false });
watch(
  askedId,
  (id) => {
    if (!id) return;
    unfolded.value.add(id);
    void Promise.all([asked.load(), firstLoad]).then(() => focusTask(id));
  },
  { immediate: true },
);
const listed = computed(() => items.value.some((todo) => todo.id === askedId.value));
const apart = computed(() => askedId.value !== null && todos.state.value === "ready" && !listed.value);

function fold(id: number, open: boolean): void {
  if (open) unfolded.value.add(id);
  else unfolded.value.delete(id);
}

const refreshAll = async () =>
  (await Promise.all([todos.refresh(), counts.refresh(), askedId.value ? asked.refresh() : true])).every(Boolean);

// ── Writes ──
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

/** After a write: back to its button, else to the task (it changed group), else to the list. */
async function restoreFocus(id: number, from: Element | null): Promise<void> {
  await nextTick();
  if (document.activeElement !== document.body) return; // the admin went on
  if (from instanceof HTMLElement && from !== document.body && from.isConnected) from.focus();
  else if (!(await focusTask(id))) list.value?.focus({ preventScroll: true });
}

/** Save a change of a task, then show the list as it now is. */
async function act(todo: Todo, write: () => Promise<unknown>, done: string): Promise<boolean> {
  const from = document.activeElement;
  outcome.value = null;
  const saved = await run(
    async () => {
      await write();
      await refreshAll();
      outcome.value = { ok: true, message: done };
    },
    async (error) => {
      outcome.value = { ok: false, message: todoError(error) };
      await refreshAll(); // someone else acted meanwhile: show what they did
    },
  );
  await restoreFocus(todo.id, from);
  return saved;
}

const params = (todo: Todo) => ({ todoId: todo.id });
const take = (todo: Todo) =>
  act(
    todo,
    () => apiSend("post", "/todos/{todoId}/take/", params(todo), { take_over: todo.assignee !== null }),
    `Vous prenez « ${todo.title} ».`,
  );
const release = (todo: Todo) =>
  act(todo, () => apiSend("post", "/todos/{todoId}/release/", params(todo)), `« ${todo.title} » est de nouveau à prendre.`);
const reopen = (todo: Todo) =>
  act(
    todo,
    () => apiSend("post", "/todos/{todoId}/reopen/", params(todo)),
    todo.in_channel ? `« ${todo.title} » est rouverte, de retour dans le salon des admins.` : `« ${todo.title} » est rouverte.`,
  );
const giveGmRole = (todo: Todo) =>
  act(
    todo,
    () => apiSend("post", "/todos/{todoId}/gm-role/", params(todo)),
    `${todo.created_by?.name} reçoit le rôle MJ dans quelques secondes. La tâche est terminée.`,
  );
async function tick(todo: Todo, stepId: number, done: boolean, refused: () => void): Promise<void> {
  const saved = await act(
    todo,
    () => apiSend("patch", "/todos/{todoId}/steps/{stepId}/", { ...params(todo), stepId }, { done }),
    done ? "Sous-tâche cochée." : "Sous-tâche décochée.",
  );
  if (!saved) refused();
}
const removeStep = (todo: Todo, stepId: number) =>
  act(todo, () => apiSend("delete", "/todos/{todoId}/steps/{stepId}/", { ...params(todo), stepId }), "Sous-tâche retirée.");
async function renameStep(todo: Todo, stepId: number, label: string, sent: () => void): Promise<void> {
  const path = "/todos/{todoId}/steps/{stepId}/";
  if (await act(todo, () => apiSend("patch", path, { ...params(todo), stepId }, { label }), "Sous-tâche modifiée.")) sent();
}
async function addStep(todo: Todo, label: string, sent: () => void): Promise<void> {
  if (await act(todo, () => apiSend("post", "/todos/{todoId}/steps/", params(todo), { label }), "Sous-tâche ajoutée.")) sent();
}
async function comment(todo: Todo, message: string, sent: () => void): Promise<void> {
  if (await act(todo, () => apiSend("post", "/todos/{todoId}/comments/", params(todo), { message }), "Commentaire ajouté.")) sent();
}

// What I usually answer a member whose request is done.
const usual = useResource(() => apiGet("/todos/reply/"));
const replyOpen = ref(false);
const replyError = ref("");
async function openReply(): Promise<void> {
  outcome.value = null;
  if (!usual.data.value) await usual.load();
  if (!usual.data.value) {
    outcome.value = { ok: false, message: "Impossible de charger votre réponse. Réessayez." };
    return;
  }
  replyError.value = "";
  replyOpen.value = true;
}
async function saveReply(reply: Schemas["TodoReplySettingInput"]): Promise<void> {
  replyError.value = "";
  await run(
    async () => {
      usual.data.value = await apiSend("put", "/todos/reply/", {}, reply);
      replyOpen.value = false;
      outcome.value = { ok: true, message: "Votre réponse est enregistrée." };
    },
    (error) => {
      replyError.value = replyRefusal(error);
    },
  );
}

// Finishing asks first about the subtasks left, the tasks it still waits on, and the answer to a member's message.
const finishing = ref<Todo | null>(null);
const finishOpen = ref(false);
function finish(todo: Todo): Promise<unknown> | void {
  if (todo.can_reply || todo.blocked || todo.steps.some((step) => !step.done)) {
    finishing.value = todo;
    finishOpen.value = true;
    return;
  }
  return sendFinish(todo, { force: false });
}
function confirmFinish(reply: Schemas["TodoReply"] | null): Promise<unknown> {
  finishOpen.value = false;
  return sendFinish(finishing.value!, reply ? { force: true, reply } : { force: true });
}
const sendFinish = (todo: Todo, body: { force: boolean; reply?: Schemas["TodoReply"] }) =>
  act(
    todo,
    () => apiSend("post", "/todos/{todoId}/finish/", params(todo), body),
    body.reply
      ? `« ${todo.title} » est terminée, le bot répond à ${todo.origin_author}.`
      : `« ${todo.title} » est terminée. Vous la retrouvez dans le journal.`,
  );

// ── The form: a new task, or an open one changed ──
const editing = ref<Todo | null>(null);
const formOpen = ref(false);
const formError = ref("");
// Its project's deadline, when the day written falls after it: the dialog offers to move it.
const formDeadline = ref<string | null>(null);
// A project's task may wait on the other open tasks of its project (« Après… »).
const formChoices = ref<{ id: number; title: string }[] | undefined>(undefined);
function openForm(todo: Todo | null): void {
  editing.value = todo;
  formError.value = "";
  formDeadline.value = null;
  formChoices.value = undefined;
  formOpen.value = true;
  if (todo?.project_id) void loadChoices(todo, todo.project_id);
}
async function loadChoices(todo: Todo, projectId: number): Promise<void> {
  try {
    const project = await apiGet("/projects/{projectId}/", { projectId });
    if (editing.value?.id !== todo.id) return;
    formChoices.value = project.tasks
      .filter((task) => !task.done_at && task.id !== todo.id)
      .map((task) => ({ id: task.id, title: task.title }));
  } catch {
    // Without them, the form leaves what it waits on as it is.
  }
}
async function save(write: () => Promise<unknown>, done: string): Promise<void> {
  formError.value = "";
  formDeadline.value = null;
  outcome.value = null;
  await run(
    async () => {
      await write();
      formOpen.value = false;
      await refreshAll();
      outcome.value = { ok: true, message: done };
    },
    (error) => {
      formError.value = todoError(error);
      const late = error instanceof ApiError && error.code === "TASK_AFTER_DEADLINE";
      formDeadline.value = late ? String(error.details.due_on) : null;
    },
  );
}

const create = (task: Schemas["TodoInput"]) =>
  save(() => apiSend("post", "/todos/", {}, task), "Tâche créée : elle arrive dans le salon des admins.");
const change = (task: Schemas["TodoUpdate"]) =>
  save(
    () => apiSend("patch", "/todos/{todoId}/", params(editing.value!), task),
    task.move_deadline ? "Tâche modifiée, et l'échéance de son projet décalée." : "Tâche modifiée.",
  );

const { enabled, state: refreshState } = useAutoRefresh(refreshAll, {
  everyMs: REFRESH_MS,
  ready: () => !busy.value && todos.state.value === "ready",
  held: () => formOpen.value || finishOpen.value || replyOpen.value || isInUse(list.value),
});

const cardEvents = (todo: Todo) => ({
  "onUpdate:unfolded": (open: boolean) => fold(todo.id, open),
  onTake: () => take(todo),
  onRelease: () => release(todo),
  onFinish: () => finish(todo),
  onReopen: () => reopen(todo),
  onGiveGmRole: () => giveGmRole(todo),
  onEdit: () => openForm(todo),
  onTick: (stepId: number, done: boolean, refused: () => void) => tick(todo, stepId, done, refused),
  onRemoveStep: (stepId: number) => removeStep(todo, stepId),
  onRenameStep: (stepId: number, label: string, sent: () => void) => renameStep(todo, stepId, label, sent),
  onAddStep: (label: string, sent: () => void) => addStep(todo, label, sent),
  onComment: (message: string, sent: () => void) => comment(todo, message, sent),
});
</script>

<template>
  <PageTour :steps="TODO_TOUR" :ready="!!todos.data.value" />
  <AdminPageHeader title="À faire" icon="ph-list-checks">
    <RouterLink to="/admin/todo/modeles/" data-tour="todo-templates" class="btn btn-sm gap-1">
      <i class="ph ph-stack" aria-hidden="true"></i> Modèles
    </RouterLink>
    <button type="button" data-tour="todo-reply" class="btn btn-sm gap-1" aria-haspopup="dialog" @click="openReply">
      <i class="ph ph-gif" aria-hidden="true"></i> Régler ma réponse
    </button>
    <button type="button" data-tour="todo-new" class="btn btn-primary btn-sm gap-1" aria-haspopup="dialog" @click="openForm(null)">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle tâche
    </button>
  </AdminPageHeader>
  <SmartSearch
    data-tour="todo-search"
    input-id="todo-search"
    label="Rechercher une tâche"
    placeholder="Titre, commentaire, personne… ou état:faites"
    :schema="schema"
    :query="search"
    :quick="quick"
    quick-toggles
    @search="(_, query) => setSearch(query)"
  />
  <StaleToast :stale="refreshState === 'failing'" />
  <AutoRefreshSwitch v-model="enabled" data-tour="todo-refresh" class="!mb-1" :state="refreshState" :every-ms="REFRESH_MS" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus
    :state="todos.state.value"
    :retry="todos.load"
    :skeleton="todos.data.value ? undefined : 'lines'"
    loading="Chargement des tâches…"
    failed="Impossible de charger les tâches."
  />

  <div ref="list" tabindex="-1" class="space-y-6 outline-none" role="group" aria-label="Tâches">
    <section v-if="apart" aria-labelledby="todo-asked" class="space-y-3">
      <h2 id="todo-asked" class="text-xl font-bold">Tâche demandée</h2>
      <p v-if="asked.state.value === 'not-found'" class="text-base-content/70">Tâche introuvable.</p>
      <LoadStatus v-else :state="asked.state.value" :retry="asked.load" failed="Impossible de charger cette tâche." />
      <div v-if="asked.data.value" :data-todo="asked.data.value.id">
        <TodoCard
          :todo="asked.data.value"
          :me="me"
          :busy="busy"
          :unfolded="unfolded.has(asked.data.value.id)"
          v-bind="cardEvents(asked.data.value)"
        />
      </div>
    </section>
    <template v-if="todos.data.value">
      <section v-for="group in groups" :key="group.status" :aria-labelledby="`todo-${group.status}`" class="space-y-3">
        <h2 :id="`todo-${group.status}`" class="text-xl font-bold">{{ group.title }}</h2>
        <ul class="space-y-3">
          <li v-for="todo in group.items" :key="todo.id" :data-todo="todo.id">
            <TodoCard :todo="todo" :me="me" :busy="busy" :unfolded="unfolded.has(todo.id)" v-bind="cardEvents(todo)" />
          </li>
        </ul>
      </section>
      <EmptyState v-if="!items.length" :icon="search ? 'ph-magnifying-glass' : 'ph-list-checks'" :text="search ? 'Aucune tâche ne correspond à cette recherche.' : 'Tout est fait.'" />
    </template>
  </div>
  <AdminPager
    v-if="todos.data.value"
    :page="todos.data.value.page"
    :pages="todos.data.value.pages"
    :total="todos.data.value.total"
    label="Pages des tâches"
  />

  <TodoFormDialog
    v-model:open="formOpen"
    :todo="editing"
    :busy="busy"
    :error="formError"
    :deadline="formDeadline"
    :choices="formChoices"
    @create="create"
    @change="change"
  />
  <TodoFinishDialog v-model:open="finishOpen" :todo="finishing" :busy="busy" :usual="usual.data.value" @finish="confirmFinish" />
  <TodoReplyDialog v-model:open="replyOpen" :usual="usual.data.value" :busy="busy" :error="replyError" @save="saveReply" />
</template>
