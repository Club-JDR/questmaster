<script setup lang="ts">
/**
 * The admins' projects' statistics (`/admin/projets/statistiques/`, admins
 * only), for a calendar year (`?annee=`, the current one by default): opened,
 * finished and abandoned projects, the median duration of the finished ones,
 * the projects' dated tasks done by their deadline and the projects finished
 * by theirs, in all and per type. No ranking of the admins.
 */
import { computed, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import { deadlinesMet, medianText, tasksMet } from "../../admin/projects";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const route = useRoute();
const router = useRouter();
const asked = computed(() => {
  const year = Number(route.query.annee);
  return Number.isInteger(year) && year > 0 ? year : undefined;
});
const stats = useResource(() => apiGet("/projects/stats/", {}, asked.value ? { year: asked.value } : {}));
watch(asked, () => void stats.load());

const figures = computed(() => stats.data.value);
const tiles = computed(() => {
  const total = figures.value?.total;
  if (!total) return [];
  return [
    { value: String(total.opened), label: `projets ouverts en ${figures.value!.year}` },
    { value: String(total.finished), label: "terminés" },
    { value: String(total.dropped), label: "abandonnés" },
    { value: medianText(total), label: "durée médiane des projets terminés" },
    { value: tasksMet(total), label: "tâches datées faites à temps" },
    { value: deadlinesMet(total), label: "échéances de projet tenues" },
  ];
});

function pick(event: Event): void {
  const year = (event.target as HTMLSelectElement).value;
  void router.replace({ query: { ...route.query, annee: year } });
}
</script>

<template>
  <AdminPageHeader title="Statistiques des projets" icon="ph-chart-bar">
    <RouterLink to="/admin/projets/" class="btn btn-sm gap-1">
      <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux projets
    </RouterLink>
  </AdminPageHeader>
  <LoadStatus
    :state="stats.state.value"
    :retry="stats.load"
    :skeleton="figures ? undefined : 'lines'"
    loading="Chargement des statistiques…"
    failed="Impossible de charger ces statistiques."
  />
  <div v-if="figures" class="space-y-4">
    <div class="flex items-center gap-2 flex-wrap">
      <label for="project-stats-year" class="font-bold">Année</label>
      <select id="project-stats-year" class="select select-sm w-auto" :value="figures.year" @change="pick">
        <option v-for="year in figures.years" :key="year" :value="year">{{ year }}</option>
      </select>
    </div>
    <ul class="stats stats-vertical sm:stats-horizontal bg-base-100 border border-base-300 w-full">
      <li v-for="tile in tiles" :key="tile.label" class="stat px-4 py-3">
        <p class="stat-value text-2xl text-primary">{{ tile.value }}</p>
        <p class="stat-title text-sm text-base-content/70 whitespace-normal">{{ tile.label }}</p>
      </li>
    </ul>
    <div class="overflow-x-auto rounded-box border border-base-300">
      <table class="table table-zebra">
        <caption class="sr-only">Par type de projet, en {{ figures.year }}</caption>
        <thead>
          <tr>
            <th scope="col">Type</th>
            <th scope="col" class="text-right">Ouverts</th>
            <th scope="col" class="text-right">Terminés</th>
            <th scope="col" class="text-right">Abandonnés</th>
            <th scope="col" class="text-right">Durée médiane</th>
            <th scope="col" class="text-right">Tâches à temps</th>
            <th scope="col" class="text-right">Échéances tenues</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in figures.kinds" :key="row.kind.id">
            <th scope="row">{{ row.kind.name }}</th>
            <td class="text-right">{{ row.opened }}</td>
            <td class="text-right">{{ row.finished }}</td>
            <td class="text-right">{{ row.dropped }}</td>
            <td class="text-right">{{ medianText(row) }}</td>
            <td class="text-right">{{ tasksMet(row) }}</td>
            <td class="text-right">{{ deadlinesMet(row) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="text-sm text-base-content/70">
      Un projet compte l'année où il s'ouvre, et dans les terminés ou abandonnés l'année où il finit. Une tâche
      datée d'un projet compte l'année de sa date limite, une fois celle-ci passée ou la tâche faite ; elle est à temps
      si elle a été faite au plus tard ce jour-là. L'échéance d'un projet compte de même, tenue s'il a été terminé au
      plus tard ce jour-là ; celle d'un projet abandonné ne compte pas. Pas de classement des admins.
    </p>
  </div>
</template>
