<script setup lang="ts">
/**
 * The templates of the public site's news articles (`/admin/site/templates/`, `site.edit`),
 * the monthly news' one marked.
 */
import { computed } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import { useDeletion } from "../../admin/lists";
import { type SitePostTemplate, TEMPLATES_PATH } from "../../admin/postTemplates";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const templates = useResource(() => apiGet("/site/post-templates/"));
const items = computed<SitePostTemplate[]>(() => templates.data.value ?? []);

const deletion = useDeletion(
  (template: SitePostTemplate) => apiSend("delete", "/site/post-templates/{id}/", { id: template.id }),
  templates.refresh,
  { done: "Modèle supprimé. Les actualités déjà créées ne changent pas." },
);
</script>

<template>
  <AdminPageHeader title="Modèles d'actualités" icon="ph-stack">
    <RouterLink to="/admin/site/posts/" class="btn btn-sm gap-1">
      <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux actualités
    </RouterLink>
    <RouterLink :to="`${TEMPLATES_PATH}new`" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau modèle
    </RouterLink>
  </AdminPageHeader>
  <p class="mb-3">
    Une nouvelle actualité peut partir d'un modèle : elle en est une copie, modifier le modèle ensuite ne la change pas.
    Le modèle mensuel donne un brouillon au début de chaque mois, à relire et à publier vous-même.
  </p>
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="templates.state.value"
    :retry="templates.load"
    :skeleton="templates.data.value ? undefined : 'table'"
    loading="Chargement des modèles…"
    failed="Impossible de charger les modèles."
  />
  <div v-if="templates.data.value" class="card bg-base-100 overflow-x-auto">
    <table class="table table-zebra">
      <thead>
        <tr>
          <th scope="col">Nom</th>
          <th scope="col">Titre de l'actualité</th>
          <th scope="col">Annonce Discord</th>
          <th scope="col" class="text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="template in items" :key="template.id">
          <td>
            <RouterLink :to="`${TEMPLATES_PATH}${template.id}/edit`" class="link link-hover font-semibold">{{
              template.name
            }}</RouterLink>
            <span v-if="template.monthly" class="block text-sm text-base-content/70">Brouillon automatique chaque mois</span>
          </td>
          <td>{{ template.title }}</td>
          <td>{{ template.announce ? "Oui" : "Non" }}</td>
          <td class="text-right whitespace-nowrap">
            <RouterLink
              :to="`${TEMPLATES_PATH}${template.id}/edit`"
              class="btn btn-ghost btn-xs"
              :aria-label="`Éditer ${template.name}`"
              :title="`Éditer ${template.name}`"
            >
              <i class="ph ph-pencil-simple" aria-hidden="true"></i>
            </RouterLink>
            <DeleteButton :name="template.name" :busy="deletion.busy.value" @confirm="deletion.run(template)" />
          </td>
        </tr>
        <tr v-if="!items.length">
          <td colspan="4"><EmptyState text="Aucun modèle." /></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
