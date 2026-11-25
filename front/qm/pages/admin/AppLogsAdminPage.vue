<script setup lang="ts">
/**
 * The application logs (`/admin/app-logs/`, `app_log.view`), newest first.
 * Read-only; filtered (dates, minimum level, logger, text) and paginated by
 * the API. The filters live in the query string, the dates as typed (Paris
 * time) and sent to the API as instants.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter, type LocationQueryRaw } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useResource } from "@shared/composables/useResource";
import { formatLogTime, fromParisInput } from "@shared/format";

import { ADMIN_PAGE_SIZE, isInUse, useListQuery } from "../../admin/lists";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AutoRefreshSwitch from "../../components/AutoRefreshSwitch.vue";
import StaleToast from "../../components/StaleToast.vue";

type AppLog = Schemas["AppLog"];

const LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] as const;
const LEVEL_BADGES: Record<string, string> = {
  DEBUG: "badge-ghost",
  INFO: "badge-info",
  WARNING: "badge-warning",
  ERROR: "badge-error",
  CRITICAL: "badge-error font-bold",
};
const REFRESH_MS = 15_000;
const LABEL = "label py-1";
const FILTERS = ["start", "end", "level", "logger", "q"] as const;
type Filters = Record<(typeof FILTERS)[number], string>;

const route = useRoute();
const router = useRouter();
const { page } = useListQuery();

const applied = computed<Filters>(() => {
  const read = (key: string) => (typeof route.query[key] === "string" ? (route.query[key] as string) : "");
  return { start: read("start"), end: read("end"), level: read("level"), logger: read("logger"), q: read("q") };
});
const filtered = computed(() => FILTERS.some((key) => applied.value[key]));

// The form's values, back to the URL's on navigation (back button, reset).
const form = ref<Filters>({ ...applied.value });
watch(applied, (values) => (form.value = { ...values }));

function apply(values: Filters): Promise<unknown> {
  const query: LocationQueryRaw = {};
  for (const key of FILTERS) if (values[key].trim()) query[key] = values[key].trim();
  return router.push({ query });
}

const logs = useResource(() => {
  const { start, end, level, logger, q } = applied.value;
  const query: Record<string, string | number> = { page: page.value, per_page: ADMIN_PAGE_SIZE };
  const startAt = start ? fromParisInput(start) : null;
  const endAt = end ? fromParisInput(end) : null;
  if (startAt) query.start = startAt;
  if (endAt) query.end = endAt;
  if ((LEVELS as readonly string[]).includes(level)) query.level = level;
  if (logger) query.logger = logger;
  if (q) query.search = q;
  return apiGet("/app-logs/", {}, query);
});
watch([applied, page], () => void logs.load());

// Background refresh of the first page: further ones would shift under the reader.
const list = ref<HTMLElement | null>(null);
const { enabled, state: refreshState } = useAutoRefresh(logs.refresh, {
  everyMs: REFRESH_MS,
  ready: () => page.value === 1 && logs.state.value === "ready",
  held: () => detailsOpen.value || isInUse(list.value),
});

function firstLine(log: AppLog): string {
  return (log.message ?? "").split("\n", 1)[0] ?? "";
}
function hasDetails(log: AppLog): boolean {
  return (log.message ?? "").includes("\n");
}

const shown = ref<AppLog | null>(null);
const detailsOpen = ref(false);
function showDetails(log: AppLog): void {
  shown.value = log;
  detailsOpen.value = true;
}
</script>

<template>
  <AdminPageHeader title="Journaux applicatifs" icon="ph-terminal-window" />
  <form class="flex items-end gap-3 mb-4 flex-wrap" aria-label="Filtrer les journaux" @submit.prevent="apply(form)">
    <div class="form-control">
      <label :class="LABEL" for="filter-start"><span class="label-text text-xs">Du</span></label>
      <input id="filter-start" v-model="form.start" type="datetime-local" class="input input-bordered input-sm" />
    </div>
    <div class="form-control">
      <label :class="LABEL" for="filter-end"><span class="label-text text-xs">Au</span></label>
      <input id="filter-end" v-model="form.end" type="datetime-local" class="input input-bordered input-sm" />
    </div>
    <div class="form-control">
      <label :class="LABEL" for="filter-level"><span class="label-text text-xs">Niveau minimum</span></label>
      <select id="filter-level" v-model="form.level" class="select select-bordered select-sm">
        <option value="">Tous</option>
        <option v-for="level in LEVELS" :key="level" :value="level">{{ level }}</option>
      </select>
    </div>
    <div class="form-control">
      <label :class="LABEL" for="filter-logger"><span class="label-text text-xs">Logger</span></label>
      <input
        id="filter-logger"
        v-model="form.logger"
        type="text"
        placeholder="ex. core.services"
        class="input input-bordered input-sm font-mono"
      />
    </div>
    <div class="form-control grow max-w-xs">
      <label :class="LABEL" for="filter-q"><span class="label-text text-xs">Recherche</span></label>
      <div class="input input-bordered input-sm flex items-center gap-2">
        <i class="ph ph-magnifying-glass opacity-60" aria-hidden="true"></i>
        <input id="filter-q" v-model="form.q" type="search" placeholder="Message, logger, trace ID…" class="grow" />
      </div>
    </div>
    <button type="submit" class="btn btn-sm btn-primary">Filtrer</button>
    <button v-if="filtered" type="button" class="btn btn-sm btn-ghost" @click="router.push({ query: {} })">
      Réinitialiser
    </button>
  </form>

  <StaleToast :stale="refreshState === 'failing'" />
  <AutoRefreshSwitch v-if="page === 1" class="!mb-1" v-model="enabled" :state="refreshState" :every-ms="REFRESH_MS" />
  <LoadStatus
    :state="logs.state.value"
    :skeleton="logs.data.value ? undefined : 'table'"
    loading="Chargement des journaux…"
    failed="Impossible de charger les journaux."
  />
  <template v-if="logs.data.value">
    <div ref="list" class="card bg-base-100 shadow-md overflow-x-auto">
      <table class="table table-zebra table-sm">
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Niveau</th>
            <th scope="col">Utilisateur</th>
            <th scope="col">Logger</th>
            <th scope="col">Message</th>
            <th scope="col">Trace ID</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="log in logs.data.value.items" :key="log.id">
            <td class="whitespace-nowrap font-mono text-xs">{{ formatLogTime(log.timestamp) }}</td>
            <td>
              <span class="badge badge-sm" :class="LEVEL_BADGES[log.level] ?? 'badge-outline'">{{ log.level }}</span>
            </td>
            <td class="text-xs whitespace-nowrap">
              <template v-if="log.user_id">
                {{ log.username || "?" }} <span class="font-mono text-base-content/70">({{ log.user_id }})</span>
                <span
                  v-if="log.impersonator_id"
                  class="badge badge-warning badge-xs gap-1 flex w-fit mt-1"
                  :title="`Usurpé par ${log.impersonator_username || '?'} (${log.impersonator_id})`"
                >
                  <i class="ph ph-eye" aria-hidden="true"></i> via {{ log.impersonator_username || "?" }}
                </span>
              </template>
              <template v-else>—</template>
            </td>
            <td class="font-mono text-xs">{{ log.logger }}</td>
            <td class="text-sm break-all max-w-xl">
              <div class="flex items-start gap-2">
                <span class="grow" :class="{ 'line-clamp-2': hasDetails(log) }">{{ firstLine(log) }}</span>
                <button
                  v-if="hasDetails(log)"
                  type="button"
                  class="btn btn-ghost btn-xs shrink-0 gap-1"
                  :aria-label="`Voir les détails du journal ${log.id}`"
                  @click="showDetails(log)"
                >
                  <i class="ph ph-arrows-out-simple" aria-hidden="true"></i> Détails
                </button>
              </div>
            </td>
            <td class="font-mono text-xs">{{ log.trace_id || "—" }}</td>
          </tr>
          <tr v-if="!logs.data.value.items.length">
            <td colspan="6" class="text-center text-base-content/70 py-6">Aucun journal.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="logs.data.value.page"
      :pages="logs.data.value.pages"
      :total="logs.data.value.total"
      label="Pages des journaux"
    />
  </template>

  <ModalDialog
    v-model:open="detailsOpen"
    :title="shown ? `Journal #${shown.id}` : 'Journal'"
    icon="ph-terminal-window"
    wide
  >
    <template v-if="shown">
      <p class="mt-2">
        <span class="badge badge-sm" :class="LEVEL_BADGES[shown.level] ?? 'badge-outline'">{{ shown.level }}</span>
      </p>
      <dl class="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-xs mt-3 mb-3">
        <dt class="font-semibold text-base-content/70">Date</dt>
        <dd class="font-mono">{{ formatLogTime(shown.timestamp) }}</dd>
        <dt class="font-semibold text-base-content/70">Logger</dt>
        <dd class="font-mono break-all">{{ shown.logger || "—" }}</dd>
        <dt class="font-semibold text-base-content/70">Source</dt>
        <dd class="font-mono break-all">{{ shown.module || "?" }}.{{ shown.func || "?" }}:{{ shown.line ?? "?" }}</dd>
        <dt class="font-semibold text-base-content/70">Utilisateur</dt>
        <dd class="font-mono break-all">
          {{ shown.user_id ? `${shown.username || "?"} (${shown.user_id})` : "—" }}
        </dd>
        <template v-if="shown.impersonator_id">
          <dt class="font-semibold text-base-content/70">Usurpé par</dt>
          <dd class="font-mono break-all">{{ shown.impersonator_username || "?" }} ({{ shown.impersonator_id }})</dd>
        </template>
        <dt class="font-semibold text-base-content/70">Trace ID</dt>
        <dd class="font-mono break-all">{{ shown.trace_id || "—" }}</dd>
      </dl>
      <pre
        class="bg-base-200 rounded-box p-3 text-xs whitespace-pre-wrap break-all overflow-x-auto max-h-[60vh]"
        >{{ shown.message }}</pre
      >
    </template>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="detailsOpen = false">Fermer</button>
    </div>
  </ModalDialog>
</template>
