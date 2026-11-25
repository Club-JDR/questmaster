<script setup lang="ts">
/**
 * The moderation log (`/admin/infractions/`, `moderation.manage`), newest
 * first, searched, filtered by severity (`?q=`, `?severity=`) and paginated
 * by the API; and a member picker to open someone's history and warn them.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useResource } from "@shared/composables/useResource";

import { SEVERITIES, SEVERITY_LABELS, type Infraction } from "../../admin/infractions";
import { ADMIN_PAGE_SIZE, useDeletion, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import InfractionsTable from "../../components/admin/InfractionsTable.vue";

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

// ── Filters ──
const text = ref(search.value);
const level = ref<number | "">(severity.value ?? "");
watch([search, severity], ([newSearch, newSeverity]) => {
  text.value = newSearch;
  level.value = newSeverity ?? "";
});
function filter(): Promise<unknown> {
  const query: Record<string, string> = {};
  if (text.value.trim()) query.q = text.value.trim();
  if (level.value !== "") query.severity = String(level.value);
  return router.push({ query });
}
const filtered = computed(() => search.value !== "" || severity.value !== null);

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
  <AdminPageHeader title="Modération" icon="ph-warning-octagon" />
  <form class="flex items-start gap-2 mb-4 flex-wrap max-w-md" @submit.prevent="moderate">
    <UserTypeahead
      ref="typeahead"
      input-id="moderate-user"
      label="Modérer un utilisateur (ID, nom, pseudo)"
      placeholder="Modérer un utilisateur (ID, nom, pseudo)…"
    />
    <button type="submit" class="btn btn-primary">Ouvrir</button>
  </form>
  <form role="search" class="flex items-center gap-2 mb-4 flex-wrap" @submit.prevent="filter">
    <label class="input input-bordered input-sm flex items-center gap-2 grow max-w-xs">
      <i class="ph ph-magnifying-glass opacity-60" aria-hidden="true"></i>
      <input
        v-model="text"
        type="search"
        placeholder="Rechercher (règle, raison, utilisateur…)"
        class="grow"
        aria-label="Rechercher (règle, raison, utilisateur…)"
      />
    </label>
    <label for="filter-severity" class="sr-only">Gravité</label>
    <select id="filter-severity" v-model="level" class="select select-bordered select-sm w-auto">
      <option value="">Toutes gravités</option>
      <option v-for="value in SEVERITIES" :key="value" :value="value">{{ SEVERITY_LABELS[value] }}</option>
    </select>
    <button type="submit" class="btn btn-sm btn-primary">Filtrer</button>
    <RouterLink v-if="filtered" to="/admin/infractions/" class="btn btn-sm btn-ghost">Réinitialiser</RouterLink>
  </form>
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="infractions.state.value"
    :skeleton="infractions.data.value ? undefined : 'table'"
    loading="Chargement des infractions…"
    failed="Impossible de charger les infractions."
  />
  <template v-if="infractions.data.value">
    <InfractionsTable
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
