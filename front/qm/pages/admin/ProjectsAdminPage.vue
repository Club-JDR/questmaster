<script setup lang="ts">
/**
 * The admins' projects (`/admin/projets/`, admins only): the open ones, those
 * under way first, then by deadline; those whose validation awaits the caller
 * with `état:à-valider`; those on hold with `état:en-attente`; the ended ones
 * with `état:terminés`. Each lives in a
 * post of the projects' forum, its tags (type, status) kept by the bot.
 * `?projet=<id>`, the address the post links to, shows that project first.
 * Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SmartSearch from "@shared/components/SmartSearch.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { quote } from "@shared/search/query";

import {
  ANSWERS,
  type Project,
  projectError,
  projectSearchSchema,
  type ProjectAnswerChoice,
  type ProjectKind,
  type ProjectMilestone,
  type ProjectRequestKind,
  type ProjectValidation,
  REQUEST_KINDS,
} from "../../admin/projects";
import { ADMIN_PAGE_SIZE, type ActionStatus } from "../../admin/lists";
import { compactQuery, useAdminSearch, valueParam } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import ProjectCard from "../../components/admin/ProjectCard.vue";
import ProjectEndDialog from "../../components/admin/ProjectEndDialog.vue";
import ProjectFormDialog from "../../components/admin/ProjectFormDialog.vue";
import ProjectKindsDialog from "../../components/admin/ProjectKindsDialog.vue";
import ProjectMilestoneDialog from "../../components/admin/ProjectMilestoneDialog.vue";
import ProjectProgressDialog, { type ProgressMode } from "../../components/admin/ProjectProgressDialog.vue";
import ProjectValidationDialog, { type ValidationDialogMode } from "../../components/admin/ProjectValidationDialog.vue";
import { PROJECTS_TOUR } from "../../tours";

const route = useRoute();
const { session } = useSession();
const me = computed(() => session.user?.id ?? "");

// ── The lists ──
const counts = useResource(() => apiGet("/projects/counts/"));
const kinds = useResource(() => apiGet("/project-kinds/"));
const admins = useResource(() => apiGet("/projects/admins/"));
const schema = computed(() => projectSearchSchema(kinds.data.value ?? []));
const { search, page, parsed, setSearch } = useAdminSearch(() => schema.value);
const apiQuery = computed(() =>
  compactQuery({
    view: valueParam(parsed.value, "état") as "mine" | "to_answer" | "waiting" | "closed" | undefined,
    kind: Number(valueParam(parsed.value, "type")) || undefined,
    search: parsed.value.text || undefined,
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
  }),
);
const projects = useResource(() => apiGet("/projects/", {}, apiQuery.value), { immediate: false });
// `type:` names the types: known once they are there.
const firstLoad = kinds.load().then(() => {
  watch(() => JSON.stringify(apiQuery.value), () => void projects.load());
  return projects.load();
});
const items = computed<Project[]>(() => projects.data.value?.items ?? []);

const quick = computed(() => {
  const { open = 0, mine = 0, to_answer = 0, waiting = 0, closed = 0 } = counts.data.value ?? {};
  return [
    { label: `Ouverts (${open})`, query: "" },
    { label: `Les miens (${mine})`, query: "état:miens" },
    { label: `À valider (${to_answer})`, query: "état:à-valider" },
    { label: `En attente (${waiting})`, query: "état:en-attente" },
    { label: `Terminés et abandonnés (${closed})`, query: "état:terminés" },
    ...(kinds.data.value ?? []).map((kind) => ({ label: kind.name, query: `type:${quote(kind.name)}`, group: "kinds" })),
  ].map((item) => ({ ...item, replaces: true }));
});
const forumMissing = computed(() => counts.data.value?.forum_set === false);
const kindsMissing = computed(() => kinds.data.value?.length === 0);

// ── The project the post links to ──
const list = ref<HTMLElement | null>(null);
const askedId = computed(() => {
  const id = Number(route.query.projet);
  return Number.isInteger(id) && id > 0 ? id : null;
});
const asked = useResource(() => apiGet("/projects/{projectId}/", { projectId: askedId.value! }), { immediate: false });
watch(
  askedId,
  (id) => {
    if (id) void Promise.all([asked.load(), firstLoad]).then(() => focusProject(id));
  },
  { immediate: true },
);
const apart = computed(
  () => askedId.value !== null && projects.state.value === "ready" && !items.value.some((p) => p.id === askedId.value),
);

/** Move to a project's title; whether it is on the page. */
async function focusProject(id: number): Promise<boolean> {
  await nextTick();
  const title = list.value?.querySelector<HTMLElement>(`[data-project="${id}"] [data-project-title]`);
  title?.focus();
  return Boolean(title);
}

const refreshAll = async () =>
  (await Promise.all([projects.refresh(), counts.refresh(), askedId.value ? asked.refresh() : true])).every(Boolean);

// ── Writes ──
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);
const dialogError = ref("");

/**
 * Save a change, then show the lists as they now are.
 *
 * @param write - The request.
 * @param done - What to say once saved.
 * @param inDialog - Whether a refusal shows in the open dialog rather than above the list.
 * @returns Whether it was saved.
 */
async function act(write: () => Promise<unknown>, done: string, inDialog = false): Promise<boolean> {
  outcome.value = null;
  dialogError.value = "";
  return run(
    async () => {
      await write();
      await refreshAll();
      outcome.value = { ok: true, message: done };
    },
    async (error) => {
      if (inDialog) dialogError.value = projectError(error);
      else outcome.value = { ok: false, message: projectError(error) };
      await refreshAll();
    },
  );
}

const params = (project: Project) => ({ projectId: project.id });
const setInterest = (project: Project, interested: boolean) =>
  act(
    () => apiSend("put", "/projects/{projectId}/interest/", params(project), { interested }),
    interested ? `Vous suivez « ${project.title} ».` : `Vous ne suivez plus « ${project.title} ».`,
  );
const reopen = (project: Project) =>
  act(() => apiSend("post", "/projects/{projectId}/reopen/", params(project)), `« ${project.title} » est rouvert, en cours.`);

// The form: a new project, or an open one changed.
const editing = ref<Project | null>(null);
const formOpen = ref(false);
function openForm(project: Project | null): void {
  editing.value = project;
  dialogError.value = "";
  formOpen.value = true;
}
async function create(project: Schemas["ProjectInput"]): Promise<void> {
  const message = project.post ? "Projet créé : le bot met ses étiquettes au post." : "Projet créé : le bot ouvre son post.";
  if (await act(() => apiSend("post", "/projects/", {}, project), message, true)) formOpen.value = false;
}
async function change(changes: Schemas["ProjectUpdate"]): Promise<void> {
  const saved = await act(
    () => apiSend("patch", "/projects/{projectId}/", params(editing.value!), changes),
    "Projet modifié.",
    true,
  );
  if (saved) formOpen.value = false;
}

// Ending: done or abandoned, with its words.
const ending = ref<Project | null>(null);
const dropping = ref(false);
const endOpen = ref(false);
function openEnd(project: Project, drop: boolean): void {
  ending.value = project;
  dropping.value = drop;
  dialogError.value = "";
  endOpen.value = true;
}
async function end(note: string | null): Promise<void> {
  const project = ending.value!;
  const path = dropping.value ? "/projects/{projectId}/drop/" : "/projects/{projectId}/finish/";
  const done = `« ${project.title} » est ${dropping.value ? "abandonné" : "terminé"} : le bot archive son post.`;
  if (await act(() => apiSend("post", path, params(project), { note }), done, true)) endOpen.value = false;
}

// The types.
const kindsOpen = ref(false);
function openKinds(): void {
  dialogError.value = "";
  kindsOpen.value = true;
}
const kindWrite = async (write: () => Promise<unknown>, done: string) => {
  const saved = await act(write, done, true);
  if (saved) await kinds.refresh();
  return saved;
};
async function addKind(name: string, sent: () => void): Promise<void> {
  if (await kindWrite(() => apiSend("post", "/project-kinds/", {}, { name }), `Type « ${name} » ajouté.`)) sent();
}
const renameKind = (kind: ProjectKind, name: string) =>
  kindWrite(() => apiSend("patch", "/project-kinds/{kindId}/", { kindId: kind.id }, { name }), `Type renommé « ${name} ».`);
const removeKind = (kind: ProjectKind) =>
  kindWrite(() => apiSend("delete", "/project-kinds/{kindId}/", { kindId: kind.id }), `Type « ${kind.name} » supprimé.`);

// Where a project stands, told in its post: a piece of news, on hold, resumed.
const progressOf = ref<{ project: Project; mode: ProgressMode } | null>(null);
const progressOpen = ref(false);
function openProgress(project: Project, mode: ProgressMode): void {
  progressOf.value = { project, mode };
  dialogError.value = "";
  progressOpen.value = true;
}
const PROGRESS_PATHS = {
  inform: "/projects/{projectId}/inform/",
  hold: "/projects/{projectId}/hold/",
  resume: "/projects/{projectId}/resume/",
} as const;
async function saveProgress(note: string | null): Promise<void> {
  const { project, mode } = progressOf.value!;
  const write = () => apiSend("post", PROGRESS_PATHS[mode], params(project), { note });
  const done = {
    inform: "Info partagée : le bot la poste dans le post, le journal la garde.",
    hold: `« ${project.title} » est en attente : le bot l'écrit dans le post.`,
    resume: `« ${project.title} » reprend, en cours : le bot l'écrit dans le post.`,
  }[mode];
  if (await act(write, done, true)) progressOpen.value = false;
}

// The milestones: added or changed in a dialog, checked and removed in place.
const milestoneOf = ref<{ project: Project; milestone: ProjectMilestone | null } | null>(null);
const milestoneOpen = ref(false);
function openMilestone(project: Project, milestone: ProjectMilestone | null): void {
  milestoneOf.value = { project, milestone };
  dialogError.value = "";
  milestoneOpen.value = true;
}
async function saveMilestone(body: Schemas["ProjectMilestoneInput"]): Promise<void> {
  const { project, milestone } = milestoneOf.value!;
  const write = milestone
    ? () =>
        apiSend(
          "patch",
          "/projects/{projectId}/milestones/{milestoneId}/",
          { projectId: project.id, milestoneId: milestone.id },
          body,
        )
    : () => apiSend("post", "/projects/{projectId}/milestones/", params(project), body);
  const done = milestone ? "Jalon modifié." : `Jalon « ${body.title} » ajouté.`;
  if (await act(write, done, true)) milestoneOpen.value = false;
}
const milestoneParams = (project: Project, milestone: ProjectMilestone) => ({
  projectId: project.id,
  milestoneId: milestone.id,
});
const checkMilestone = (project: Project, milestone: ProjectMilestone, done: boolean) =>
  act(
    () => apiSend("patch", "/projects/{projectId}/milestones/{milestoneId}/", milestoneParams(project, milestone), { done }),
    done ? `Jalon « ${milestone.title} » coché.` : `Jalon « ${milestone.title} » décoché.`,
  );
const removeMilestone = (project: Project, milestone: ProjectMilestone) =>
  act(
    () => apiSend("delete", "/projects/{projectId}/milestones/{milestoneId}/", milestoneParams(project, milestone)),
    `Jalon « ${milestone.title} » retiré.`,
  );

// The requests for the admins' opinion: asked, closed and concluded in a dialog, answered in place.
const validationOf = ref<{
  project: Project;
  validation: ProjectValidation | null;
  mode: ValidationDialogMode;
} | null>(null);
const validationOpen = ref(false);
function openValidation(project: Project, validation: ProjectValidation | null, mode: ValidationDialogMode): void {
  validationOf.value = { project, validation, mode };
  dialogError.value = "";
  validationOpen.value = true;
}
async function askValidation(kind: ProjectRequestKind, recap: string, dueOn: string | null): Promise<void> {
  const { project } = validationOf.value!;
  const body = { kind, recap, due_on: dueOn };
  const write = () => apiSend("post", "/projects/{projectId}/validations/", params(project), body);
  const done = `${REQUEST_KINDS[kind].label} demandée : le bot la poste avec ses boutons.`;
  if (await act(write, done, true)) validationOpen.value = false;
}
const validationParams = (project: Project, validation: ProjectValidation) => ({
  projectId: project.id,
  validationId: validation.id,
});
async function closeValidation(conclusion: string | null): Promise<void> {
  const { project, validation, mode } = validationOf.value!;
  const where = validationParams(project, validation!);
  const write =
    mode === "conclude"
      ? () => apiSend("put", "/projects/{projectId}/validations/{validationId}/conclusion/", where, { conclusion: conclusion ?? "" })
      : () => apiSend("post", "/projects/{projectId}/validations/{validationId}/close/", where, { conclusion });
  const done =
    mode === "conclude"
      ? "Conclusion enregistrée : le bot l'écrit dans le post."
      : validation!.kind === "validation"
        ? "Validation close et comptée : le bot écrit le résultat dans le post."
        : "Demande close : le bot écrit la conclusion dans le post.";
  if (await act(write, done, true)) validationOpen.value = false;
}
const answerValidation = (
  project: Project,
  validation: ProjectValidation,
  answer: { choice: ProjectAnswerChoice; comment: string | null },
) =>
  act(
    () =>
      apiSend("put", "/projects/{projectId}/validations/{validationId}/answer/", validationParams(project, validation), answer),
    `Réponse enregistrée : ${ANSWERS[answer.choice]}.`,
  );

// A task of the todo made for the project, posted in #admin-todo.
async function addTask(project: Project, title: string, sent: () => void): Promise<void> {
  const write = () => apiSend("post", "/todos/", {}, { title, take: false, project_id: project.id });
  if (await act(write, `Tâche « ${title} » créée dans la todo, avec un lien vers ce projet.`)) sent();
}

const cardEvents = (project: Project) => ({
  onEdit: () => openForm(project),
  onInterest: (interested: boolean) => setInterest(project, interested),
  onFinish: () => openEnd(project, false),
  onDrop: () => openEnd(project, true),
  onReopen: () => reopen(project),
  onInform: () => openProgress(project, "inform"),
  onHold: () => openProgress(project, "hold"),
  onResume: () => openProgress(project, "resume"),
  onAddMilestone: () => openMilestone(project, null),
  onEditMilestone: (milestone: ProjectMilestone) => openMilestone(project, milestone),
  onCheckMilestone: (milestone: ProjectMilestone, done: boolean) => checkMilestone(project, milestone, done),
  onRemoveMilestone: (milestone: ProjectMilestone) => removeMilestone(project, milestone),
  onAskValidation: () => openValidation(project, null, "ask"),
  onAnswerValidation: (validation: ProjectValidation, choice: ProjectAnswerChoice, comment: string | null) =>
    answerValidation(project, validation, { choice, comment }),
  onCloseValidation: (validation: ProjectValidation) => openValidation(project, validation, "close"),
  onConcludeValidation: (validation: ProjectValidation) => openValidation(project, validation, "conclude"),
  onAddTask: (title: string, sent: () => void) => addTask(project, title, sent),
});
</script>

<template>
  <PageTour :steps="PROJECTS_TOUR" :ready="!!projects.data.value" />
  <AdminPageHeader title="Projets" icon="ph-kanban">
    <RouterLink to="/admin/projets/statistiques/" data-tour="projects-stats" class="btn btn-sm gap-1">
      <i class="ph ph-chart-bar" aria-hidden="true"></i> Statistiques
    </RouterLink>
    <button type="button" data-tour="projects-kinds" class="btn btn-sm gap-1" aria-haspopup="dialog" @click="openKinds">
      <i class="ph ph-tag" aria-hidden="true"></i> Types
    </button>
    <button
      type="button"
      data-tour="projects-new"
      class="btn btn-primary btn-sm gap-1"
      aria-haspopup="dialog"
      :disabled="forumMissing || kindsMissing"
      :aria-describedby="forumMissing || kindsMissing ? 'project-cannot-start' : undefined"
      @click="openForm(null)"
    >
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau projet
    </button>
  </AdminPageHeader>
  <p v-if="forumMissing" id="project-cannot-start" role="status" class="alert alert-warning mb-4">
    Le forum des projets n'est pas réglé : renseignez « ID du forum des projets » dans les paramètres pour créer des projets.
  </p>
  <p v-else-if="kindsMissing" id="project-cannot-start" role="status" class="alert alert-warning mb-4">
    Aucun type de projet : ajoutez-en un avec le bouton « Types » pour créer des projets.
  </p>
  <p class="mb-3">
    Chaque projet a son post dans le forum des projets, ses étiquettes (type et statut) tenues à jour par le bot. Sur
    Discord, <code>/projet</code> en crée un, ou fait suivre le post où on le lance.
  </p>
  <SmartSearch
    data-tour="projects-search"
    input-id="project-search"
    label="Rechercher un projet"
    placeholder="Titre, personne… ou état:terminés"
    :schema="schema"
    :query="search"
    :quick="quick"
    quick-toggles
    @search="(_, query) => setSearch(query)"
  />
  <AdminActionStatus :status="outcome" />
  <LoadStatus
    :state="projects.state.value"
    :retry="projects.load"
    :skeleton="projects.data.value ? undefined : 'lines'"
    loading="Chargement des projets…"
    failed="Impossible de charger les projets."
  />

  <div ref="list" tabindex="-1" class="space-y-6 outline-none" role="group" aria-label="Projets">
    <section v-if="apart" aria-labelledby="project-asked" class="space-y-3">
      <h2 id="project-asked" class="text-xl font-bold">Projet demandé</h2>
      <p v-if="asked.state.value === 'not-found'" class="text-base-content/70">Projet introuvable.</p>
      <LoadStatus v-else :state="asked.state.value" :retry="asked.load" failed="Impossible de charger ce projet." />
      <div v-if="asked.data.value" :data-project="asked.data.value.id">
        <ProjectCard :project="asked.data.value" :me="me" :busy="busy" v-bind="cardEvents(asked.data.value)" />
      </div>
    </section>
    <ul v-if="projects.data.value" class="space-y-3">
      <li v-for="project in items" :key="project.id" :data-project="project.id">
        <ProjectCard :project="project" :me="me" :busy="busy" v-bind="cardEvents(project)" />
      </li>
    </ul>
    <p v-if="projects.data.value && !items.length" class="text-center text-base-content/70 py-6">
      {{ search ? "Aucun projet ne correspond à cette recherche." : "Aucun projet ici." }}
    </p>
  </div>
  <AdminPager
    v-if="projects.data.value"
    :page="projects.data.value.page"
    :pages="projects.data.value.pages"
    :total="projects.data.value.total"
    label="Pages des projets"
  />

  <ProjectFormDialog
    v-model:open="formOpen"
    :project="editing"
    :kinds="kinds.data.value ?? []"
    :admins="admins.data.value ?? []"
    :me="me"
    :busy="busy"
    :error="dialogError"
    @create="create"
    @change="change"
  />
  <ProjectProgressDialog
    v-model:open="progressOpen"
    :project="progressOf?.project ?? null"
    :mode="progressOf?.mode ?? 'inform'"
    :busy="busy"
    :error="dialogError"
    @save="saveProgress"
  />
  <ProjectMilestoneDialog
    v-model:open="milestoneOpen"
    :milestone="milestoneOf?.milestone ?? null"
    :admins="admins.data.value ?? []"
    :busy="busy"
    :error="dialogError"
    @save="saveMilestone"
  />
  <ProjectValidationDialog
    v-model:open="validationOpen"
    :mode="validationOf?.mode ?? 'ask'"
    :closing-kind="validationOf?.validation?.kind ?? 'consultation'"
    :busy="busy"
    :error="dialogError"
    @ask="askValidation"
    @close="closeValidation"
  />
  <ProjectEndDialog v-model:open="endOpen" :project="ending" :drop="dropping" :busy="busy" :error="dialogError" @end="end" />
  <ProjectKindsDialog
    v-model:open="kindsOpen"
    :kinds="kinds.data.value ?? []"
    :busy="busy"
    :error="dialogError"
    @add="addKind"
    @rename="renameKind"
    @remove="removeKind"
  />
</template>
