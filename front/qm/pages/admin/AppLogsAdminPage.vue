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
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import SmartSearch from "@shared/components/SmartSearch.vue";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useResource } from "@shared/composables/useResource";
import { formatLogTime, fromParisInput } from "@shared/format";
import { clauseOf, formatQuery, type ParsedQuery, type SearchField, type SearchSchema } from "@shared/search/query";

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
const FILTERS = ["start", "end", "level", "logger", "q"] as const;
type Filters = Record<(typeof FILTERS)[number], string>;

const route = useRoute();
const router = useRouter();
const { page } = useListQuery();

const applied = computed<Filters>(() => {
  const read = (key: string) => (typeof route.query[key] === "string" ? (route.query[key] as string) : "");
  return { start: read("start"), end: read("end"), level: read("level"), logger: read("logger"), q: read("q") };
});

// ── Search: free text and `niveau:`, `logger:`, `après:`, `avant:` (the URL's filters) ──
const SEARCH_SCHEMA: SearchSchema = {
  text: "le message, le logger et la trace",
  fields: [
    {
      key: "niveau",
      aliases: ["level"],
      description: "Ce niveau et au-dessus",
      kind: "enum",
      multiple: false,
      negatable: false,
      values: LEVELS.map((level) => ({ value: level, label: level.toLowerCase(), aliases: level === "WARNING" ? ["warn"] : [] })),
    },
    { key: "logger", aliases: ["source"], description: "Nom du logger (contient)", kind: "text" },
    { key: "après", aliases: ["apres", "du", "depuis"], description: "À partir du (heure de Paris)", kind: "date" },
    { key: "avant", aliases: ["au", "jusqua"], description: "Jusqu'au (heure de Paris)", kind: "date" },
  ],
};
const QUICK = [
  { label: "Erreurs", query: "niveau:error" },
  { label: "Avertissements et plus", query: "niveau:warning" },
  { label: "Aujourd'hui", query: "après:aujourdhui" },
  { label: "API", query: "logger:qm.api" },
];
const [LEVEL, LOGGER, AFTER, BEFORE] = SEARCH_SCHEMA.fields as [SearchField, SearchField, SearchField, SearchField];
// A day alone means from its start / until its end.
const DAY_START = "T00:00";
const DAY_END = "T23:59";

const searchQuery = computed(() => {
  const { start, end, level, logger, q } = applied.value;
  const day = (value: string, edge: string) => (value.endsWith(edge) ? value.slice(0, -edge.length) : value);
  return formatQuery(
    [
      [LEVEL, (LEVELS as readonly string[]).includes(level) ? [level] : []],
      [LOGGER, logger ? [logger] : []],
      [AFTER, start ? [day(start, DAY_START)] : []],
      [BEFORE, end ? [day(end, DAY_END)] : []],
    ],
    q,
  );
});

function search(parsed: ParsedQuery): Promise<unknown> {
  const value = (field: SearchField) => clauseOf(parsed, field.key)?.values[0] ?? "";
  const moment = (date: string, edge: string) => (date && !date.includes("T") ? date + edge : date);
  return apply({
    start: moment(value(AFTER), DAY_START),
    end: moment(value(BEFORE), DAY_END),
    level: value(LEVEL),
    logger: value(LOGGER),
    q: parsed.text,
  });
}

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
  <SmartSearch
    input-id="log-search"
    label="Rechercher dans les journaux"
    placeholder="Message, logger, trace… ou niveau:warning après:aujourdhui"
    :schema="SEARCH_SCHEMA"
    :query="searchQuery"
    :quick="QUICK"
    @search="search"
  />

  <StaleToast :stale="refreshState === 'failing'" />
  <AutoRefreshSwitch v-if="page === 1" class="!mb-1" v-model="enabled" :state="refreshState" :every-ms="REFRESH_MS" />
  <LoadStatus :state="logs.state.value" :retry="logs.load" loading="Chargement des journaux…" failed="Impossible de charger les journaux.">
    <!-- Compact rows (table-sm), no buttons. -->
    <template v-if="!logs.data.value" #skeleton>
      <SkeletonTable small :rows="10" :columns="6" :actions="false" />
    </template>
  </LoadStatus>
  <template v-if="logs.data.value">
    <div ref="list" class="card bg-base-100 overflow-x-auto">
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
                  <i class="ph ph-arrows-out-simple" aria-hidden="true"></i> Voir les détails
                </button>
              </div>
            </td>
            <td class="font-mono text-xs">{{ log.trace_id || "—" }}</td>
          </tr>
          <tr v-if="!logs.data.value.items.length">
            <td colspan="6"><EmptyState text="Aucun journal." /></td>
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
