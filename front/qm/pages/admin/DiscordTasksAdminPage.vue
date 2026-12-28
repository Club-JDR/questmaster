<script setup lang="ts">
/**
 * The Discord outbox (`/admin/discord/tasks/`, `discord_task.manage`): the
 * tasks newest first, by status (`?status=`), creation day (`?after=`,
 * `?before=`) and attempts (`?attempts=>3`), paginated by the API; retry a
 * task that is not done, give up on a pending or failed one.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import SmartSearch from "@shared/components/SmartSearch.vue";
import { useAction } from "@shared/composables/useAction";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useResource } from "@shared/composables/useResource";
import { formatLogTime } from "@shared/format";
import {
  clauseOf,
  fold,
  formatQuery,
  parseDate,
  parseNumber,
  parseQuery,
  type ParsedQuery,
  type SearchField,
  type SearchSchema,
} from "@shared/search/query";

import { ADMIN_PAGE_SIZE, isInUse, useListQuery, type ActionStatus } from "../../admin/lists";
import { boundsParams, compactQuery, PERIOD_FIELDS, periodParams } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AutoRefreshSwitch from "../../components/AutoRefreshSwitch.vue";
import StaleToast from "../../components/StaleToast.vue";

type Task = Schemas["DiscordTask"];
type Status = Task["status"];

const STATUS_LABELS: Record<Status, string> = {
  pending: "En attente",
  failed: "Échec",
  done: "Terminée",
  cancelled: "Abandonnée",
};
const STATUS_BADGES: Record<Status, string> = {
  pending: "badge-info",
  failed: "badge-error",
  done: "badge-success",
  cancelled: "badge-ghost",
};
const TASK_TYPE_LABELS: Record<string, string> = {
  grant_game_access: "Accès au salon",
  revoke_game_access: "Retrait de l'accès au salon",
  game_embed: "Message",
  sync_game_type: "Changement de type",
  rename_game_resources: "Changement de nom (rôle, salon)",
  delete_game_channel: "Suppression du salon",
  delete_role: "Suppression du rôle",
  delete_message: "Suppression d'un message",
  setup_game_resources: "Publication (rôle, salon, annonce)",
  alert_failed_tasks: "Alerte aux admins (tâches en échec)",
  create_membership_role: "Création du rôle des adhérent·es",
  grant_membership_role: "Rôle d'adhérent·e",
  welcome_member: "Bienvenue à un·e adhérent·e",
  revoke_membership_role: "Retrait du rôle d'adhérent·e",
  sync_member_access: "Accès Discord d'un membre",
  give_gm_role: "Attribution du rôle MJ",
  announce_membership_season: "Annonce de la saison d'adhésion",
  announce_gratitude_delivery: "Annonce des lettres de gratitude",
  sync_todo_message: "Message d'une tâche des admins",
  remind_todo: "Rappel d'une tâche des admins",
  mark_todo_origin: "Marque 👀 sur le message d'un membre",
  reply_todo: "Réponse au membre (tâche terminée)",
  keep_todo_pictures: "Copie des images d'une demande de système",
  open_moderation_post: "Post du forum de modération (tâche des admins)",
  sync_decision_message: "Message d'un vote des admins",
  announce_decision: "Résultat d'un vote des admins",
  announce_post: "Annonce d'une actualité du site",
};
const EMBED_TYPE_LABELS: Record<string, string> = {
  annonce: "mise à jour de l'annonce",
  register: "inscription",
  "add-session": "nouvelle session",
  "edit-session": "session modifiée",
  "del-session": "session supprimée",
  "session-reminder": "rappel de session",
};
const STATUSES = Object.keys(STATUS_LABELS) as Status[];

const REFRESH_MS = 10_000;

const route = useRoute();
const { page } = useListQuery();
const read = (key: string) => (typeof route.query[key] === "string" ? (route.query[key] as string) : "");
/** The URL's filters: `?status=`, `?after=` / `?before=` (Paris days or moments), `?attempts=` (`>3`). */
const applied = computed(() => {
  const wanted = read("status");
  return {
    status: (STATUSES as string[]).includes(wanted) ? (wanted as Status) : "",
    after: parseDate(read("after")) ?? "",
    before: parseDate(read("before")) ?? "",
    attempts: parseNumber(read("attempts")) ?? "",
  };
});
const counts = useResource(() => apiGet("/discord/tasks/counts/"));

// ── Search: `statut:` (each status with its count), `tentatives:`, `après:`, `avant:` ──
const slug = (status: Status) => fold(STATUS_LABELS[status]).replaceAll(" ", "-");
const ATTEMPTS: SearchField = {
  key: "tentatives",
  aliases: ["essais", "attempts", "retry"],
  description: "Le nombre de tentatives (>3 : plus de 3)",
  kind: "number",
};
const searchSchema = computed<SearchSchema>(() => ({
  text: null,
  fields: [
    {
      key: "statut",
      aliases: ["etat", "status"],
      description: "Où en est la tâche",
      kind: "enum",
      multiple: false,
      negatable: false,
      values: STATUSES.map((key) => ({
        value: key,
        label: slug(key),
        aliases: [key],
        hint: String(counts.data.value?.[key] ?? ""),
      })),
    },
    ATTEMPTS,
    ...PERIOD_FIELDS.map((field) => ({ ...field, description: `${field.description.split(" (")[0]} (création, heure de Paris)` })),
  ],
}));
const searchQuery = computed(() => {
  const { status, after, before, attempts } = applied.value;
  const [statusField, attemptsField, afterField, beforeField] = searchSchema.value.fields as [
    SearchField,
    SearchField,
    SearchField,
    SearchField,
  ];
  return formatQuery([
    [statusField, status ? [status] : []],
    [attemptsField, attempts ? [attempts] : []],
    [afterField, after ? [after] : []],
    [beforeField, before ? [before] : []],
  ]);
});
const quick = computed(() => [
  ...STATUSES.map((key) => ({
    label: `${STATUS_LABELS[key]} (${counts.data.value?.[key] ?? 0})`,
    query: `statut:${slug(key)}`,
  })),
  { label: "Plus de 3 tentatives", query: "tentatives:>3" },
  { label: "Aujourd'hui", query: "après:aujourdhui" },
]);
const router = useRouter();
function filter(parsed: ParsedQuery): Promise<unknown> {
  const query: Record<string, string> = {};
  const value = (key: string) => clauseOf(parsed, key)?.values[0];
  const entries: [string, string | undefined][] = [
    ["status", value("statut")],
    ["attempts", value("tentatives")],
    ["after", value("après")],
    ["before", value("avant")],
  ];
  for (const [name, wanted] of entries) if (wanted) query[name] = wanted;
  return router.push({ query });
}

// The URL's filters read back as a query: the same bounds as the search field's.
const apiQuery = computed(() => {
  const asked = parseQuery(searchQuery.value, searchSchema.value);
  return {
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
    status: applied.value.status || undefined,
    ...periodParams(asked),
    ...boundsParams(asked, "tentatives", ["min_attempts", "max_attempts"]),
  };
});
const tasks = useResource(() => apiGet("/discord/tasks/", {}, compactQuery(apiQuery.value)));
watch(() => JSON.stringify(apiQuery.value), () => void tasks.load());

function payloadText(task: Task, key: string): string | null {
  const value = task.payload[key];
  return typeof value === "string" && value ? value : null;
}

function actionLabel(task: Task): string {
  const label = TASK_TYPE_LABELS[task.task_type] ?? task.task_type;
  if (task.task_type !== "game_embed") return label;
  const embed = payloadText(task, "embed_type");
  return embed ? `${label} (${EMBED_TYPE_LABELS[embed] ?? embed})` : label;
}

const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

async function act(write: () => Promise<unknown>, done: string, refused: string): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      await write();
      outcome.value = { ok: true, message: done };
    },
    (error) => {
      const code = error instanceof ApiError ? error.code : "";
      const messages: Record<string, string> = { NOT_FOUND: "Tâche introuvable.", VALIDATION_ERROR: refused };
      const message = messages[code] ?? "L'action a échoué.";
      outcome.value = { ok: false, message };
    },
  );
  await Promise.all([tasks.refresh(), counts.refresh()]);
}

function retry(task: Task): Promise<void> {
  return act(
    () => apiSend("post", "/discord/tasks/{taskId}/retry/", { taskId: task.id }),
    "Tâche remise en file : elle sera exécutée dans quelques secondes.",
    "Cette tâche est déjà terminée.",
  );
}

const cancelling = ref<Task | null>(null);
const confirmOpen = ref(false);
function askCancel(task: Task): void {
  cancelling.value = task;
  confirmOpen.value = true;
}
function cancel(): Promise<void> {
  confirmOpen.value = false;
  const task = cancelling.value;
  if (!task) return Promise.resolve();
  return act(
    () => apiSend("post", "/discord/tasks/{taskId}/cancel/", { taskId: task.id }),
    "Tâche abandonnée.",
    "Seule une tâche en attente ou en échec peut être abandonnée.",
  );
}

// Background refresh of the first page: further ones would shift under the reader.
const list = ref<HTMLElement | null>(null);
const { enabled, state: refreshState } = useAutoRefresh(
  async () => (await Promise.all([tasks.refresh(), counts.refresh()])).every(Boolean),
  {
    everyMs: REFRESH_MS,
    ready: () => page.value === 1 && !busy.value && tasks.state.value === "ready",
    held: () => confirmOpen.value || isInUse(list.value),
  },
);

// The one change worth interrupting for.
const newFailures = ref("");
watch(
  () => counts.data.value?.failed,
  (failed, before) => {
    if (failed === undefined || before === undefined || failed === before) return;
    newFailures.value = failed > before ? `${failed} tâche(s) en échec.` : "";
  },
);
</script>

<template>
  <AdminPageHeader title="File d'envoi Discord" icon="ph-queue" />
  <p class="text-sm text-base-content/70 mb-4 max-w-3xl">
    Les actions Discord déclenchées par QuestMaster (accès aux salons, messages, nettoyage à l'archivage) sont exécutées
    en arrière-plan, dans l'ordre, et réessayées en cas d'erreur. Une tâche en <strong>échec</strong> a épuisé ses
    tentatives ou a été refusée par Discord : corrigez la cause puis réessayez-la, ou abandonnez-la.
  </p>

  <SmartSearch
    input-id="task-search"
    label="Filtrer les tâches"
    placeholder="Des filtres : statut:échec tentatives:>3 après:-7j…"
    :schema="searchSchema"
    :query="searchQuery"
    :quick="quick"
    @search="filter"
  />

  <StaleToast :stale="refreshState === 'failing'" />
  <AutoRefreshSwitch v-if="page === 1" class="!mb-1" v-model="enabled" :state="refreshState" :every-ms="REFRESH_MS" />
  <p role="status" class="sr-only">{{ newFailures }}</p>
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="tasks.state.value" :retry="tasks.load" loading="Chargement des tâches…" failed="Impossible de charger les tâches.">
    <!-- Compact rows (table-sm), an action and its target on two lines. -->
    <template v-if="!tasks.data.value" #skeleton>
      <SkeletonTable small two-line :rows="10" :columns="9" />
    </template>
  </LoadStatus>
  <template v-if="tasks.data.value">
    <div ref="list" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra table-sm">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Action</th>
            <th scope="col">Annonce</th>
            <th scope="col">Statut</th>
            <th scope="col">Tentatives</th>
            <th scope="col">Créée</th>
            <th scope="col">Prochain essai / fin</th>
            <th scope="col">Dernière erreur</th>
            <th scope="col"><span class="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="task in tasks.data.value.items" :key="task.id">
            <td class="font-mono text-xs">{{ task.id }}</td>
            <td class="text-sm">
              {{ actionLabel(task) }}
              <span v-if="payloadText(task, 'user_id')" class="block font-mono text-xs text-base-content/70">{{
                payloadText(task, "user_id")
              }}</span>
            </td>
            <td class="text-sm">
              <RouterLink v-if="task.game" class="link" :to="`/annonces/${task.game.slug}/`">{{
                task.game.name
              }}</RouterLink>
              <template v-else-if="task.game_id">#{{ task.game_id }}</template>
              <span v-else class="text-base-content/70">—</span>
            </td>
            <td>
              <span class="badge badge-sm" :class="STATUS_BADGES[task.status] ?? 'badge-outline'">{{
                STATUS_LABELS[task.status] ?? task.status
              }}</span>
            </td>
            <td class="text-sm">{{ task.attempts }}</td>
            <td class="whitespace-nowrap text-xs">{{ formatLogTime(task.created_at) }}</td>
            <td class="whitespace-nowrap text-xs">
              <template v-if="task.status === 'pending'">{{ formatLogTime(task.next_attempt_at) }}</template>
              <template v-else-if="task.completed_at">{{ formatLogTime(task.completed_at) }}</template>
            </td>
            <td class="text-xs break-all max-w-sm">
              <span v-if="task.last_error" class="line-clamp-2" :title="task.last_error">{{ task.last_error }}</span>
              <span v-else class="text-base-content/70">—</span>
            </td>
            <td class="whitespace-nowrap">
              <button
                v-if="task.status !== 'done'"
                type="button"
                class="btn btn-ghost btn-xs"
                :aria-label="`Réessayer la tâche ${task.id}`"
                title="Réessayer"
                :disabled="busy"
                @click="retry(task)"
              >
                <i class="ph ph-arrow-clockwise" aria-hidden="true"></i>
              </button>
              <button
                v-if="task.status === 'pending' || task.status === 'failed'"
                type="button"
                class="btn btn-ghost btn-xs text-error-accent"
                :aria-label="`Abandonner la tâche ${task.id}`"
                title="Abandonner"
                :disabled="busy"
                @click="askCancel(task)"
              >
                <i class="ph ph-x-circle" aria-hidden="true"></i>
              </button>
            </td>
          </tr>
          <tr v-if="!tasks.data.value.items.length">
            <td colspan="9"><EmptyState text="Aucune tâche." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="tasks.data.value.page"
      :pages="tasks.data.value.pages"
      :total="tasks.data.value.total"
      label="Pages des tâches"
    />
  </template>

  <ModalDialog
    v-model:open="confirmOpen"
    :title="cancelling ? `Abandonner la tâche ${cancelling.id}` : 'Abandonner la tâche'"
    icon="ph-x-circle"
    icon-class="text-error"
  >
    <p class="py-4">Abandonner cette tâche ? Discord ne sera pas mis à jour.</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="confirmOpen = false">Annuler</button>
      <button type="button" class="btn btn-error" @click="cancel">Abandonner</button>
    </div>
  </ModalDialog>
</template>
