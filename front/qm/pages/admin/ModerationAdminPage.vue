<script setup lang="ts">
/**
 * The moderation log (`/admin/infractions/`, `moderation.manage`), newest
 * first, searched, filtered by severity (`?q=`, `?severity=`) and paginated
 * by the API; and a member picker to open someone's history and warn them.
 * Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import SmartSearch from "@shared/components/SmartSearch.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useResource } from "@shared/composables/useResource";
import { clauseOf, fold, formatQuery, type ParsedQuery, type SearchSchema } from "@shared/search/query";

import { SEVERITIES, SEVERITY_LABELS, type Infraction } from "../../admin/infractions";
import { ADMIN_PAGE_SIZE, useDeletion, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import InfractionsTable from "../../components/admin/InfractionsTable.vue";
import { MODERATION_TOUR } from "../../tours";

const route = useRoute();
const router = useRouter();
const { search, page } = useListQuery();
const severity = computed(() => {
  const value = Number(route.query.severity);
  return route.query.severity !== undefined && SEVERITIES.includes(value) ? value : null;
});

const infractions = useResource(() =>
  apiGet(
    "/infractions/",
    {},
    {
      page: page.value,
      per_page: ADMIN_PAGE_SIZE,
      ...(search.value ? { search: search.value } : {}),
      ...(severity.value !== null ? { severity: severity.value } : {}),
    },
  ),
);
watch([search, page, severity], () => void infractions.load());

// ── Search: free text and `gravité:` (`?q=`, `?severity=`) ──
const SEARCH_SCHEMA: SearchSchema = {
  text: "la règle, la raison et le membre",
  fields: [
    {
      key: "gravité",
      aliases: ["gravite", "niveau"],
      description: "Note, rappel ou avertissement",
      kind: "enum",
      multiple: false,
      negatable: false,
      values: SEVERITIES.map((value) => ({
        value: String(value),
        label: fold(SEVERITY_LABELS[value]!).split(" ")[0]!,
        aliases: [SEVERITY_LABELS[value]!.replaceAll(" ", "-")],
      })),
    },
  ],
};
const searchQuery = computed(() =>
  formatQuery(
    [[SEARCH_SCHEMA.fields[0]!, severity.value !== null ? [String(severity.value)] : []]],
    search.value,
  ),
);
function filter(parsed: ParsedQuery): Promise<unknown> {
  const query: Record<string, string> = {};
  if (parsed.text) query.q = parsed.text;
  const level = clauseOf(parsed, "gravité")?.values[0];
  if (level !== undefined) query.severity = level;
  return router.push({ query });
}

// ── Member picker ──
const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);
function moderate(): void {
  const id = typeahead.value?.resolve();
  if (id) void router.push(`/admin/infractions/user/${id}`);
}

const deletion = useDeletion(
  (infraction: Infraction) => apiSend("delete", "/infractions/{infractionId}/", { infractionId: infraction.id }),
  infractions.refresh,
  { done: "Infraction supprimée." },
);
</script>

<template>
  <PageTour :steps="MODERATION_TOUR" :ready="!!infractions.data.value" />
  <AdminPageHeader title="Modération" icon="ph-warning-octagon" />
  <form data-tour="moderation-member" class="flex items-start gap-2 mb-4 flex-wrap max-w-md" @submit.prevent="moderate">
    <UserTypeahead
      ref="typeahead"
      input-id="moderate-user"
      label="Modérer un utilisateur (ID, nom, pseudo)"
      placeholder="Modérer un utilisateur (ID, nom, pseudo)…"
    />
    <button type="submit" class="btn btn-primary">Ouvrir</button>
  </form>
  <SmartSearch
    data-tour="moderation-search"
    input-id="infraction-search"
    label="Rechercher des infractions"
    placeholder="Règle, raison, membre… ou gravité:avertissement"
    :schema="SEARCH_SCHEMA"
    :query="searchQuery"
    :quick="[
      { label: 'Avertissements', query: 'gravité:avertissement' },
      { label: 'Rappels', query: 'gravité:rappel' },
      { label: 'Notes', query: 'gravité:note' },
    ]"
    @search="filter"
  />
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus :state="infractions.state.value" :retry="infractions.load" loading="Chargement des infractions…" failed="Impossible de charger les infractions.">
    <!-- InfractionsTable: compact rows (table-sm), a column per detail. -->
    <template v-if="!infractions.data.value" #skeleton>
      <SkeletonTable small :rows="10" :columns="7" />
    </template>
  </LoadStatus>
  <template v-if="infractions.data.value">
    <InfractionsTable
      data-tour="moderation-log"
      :infractions="infractions.data.value.items"
      show-user
      :busy="deletion.busy.value"
      @delete="deletion.run"
    />
    <AdminPager
      :page="infractions.data.value.page"
      :pages="infractions.data.value.pages"
      :total="infractions.data.value.total"
      label="Pages des infractions"
    />
  </template>
</template>
