<script setup lang="ts">
/**
 * The templates of the admins' common tasks (`/admin/todo/modeles/`, admins only): what
 * each recognises, the subtasks and the button it brings.
 */
import { computed } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import { useDeletion } from "../../admin/lists";
import { ORIGINS, type TodoTemplate } from "../../admin/todos";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const templates = useResource(() => apiGet("/todo-templates/"));
const items = computed<TodoTemplate[]>(() => templates.data.value ?? []);

const deletion = useDeletion(
  (template: TodoTemplate) => apiSend("delete", "/todo-templates/{id}/", { id: template.id }),
  templates.refresh,
  { done: "Modèle supprimé. Les tâches déjà créées ne changent pas.", inUse: "" },
);
</script>

<template>
  <AdminPageHeader title="Modèles de tâches" icon="ph-stack">
    <RouterLink to="/admin/todo/" class="btn btn-sm gap-1">
      <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux tâches
    </RouterLink>
    <RouterLink to="/admin/todo/modeles/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau modèle
    </RouterLink>
  </AdminPageHeader>
  <p class="mb-3">
    Un modèle reconnaît une demande courante et prépare ses sous-tâches. Pour le message d'un membre, elles sont
    proposées dans « Ajouter à la todo » ; pour un signalement, elles sont ajoutées tout de suite.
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
          <th scope="col">Reconnaît</th>
          <th scope="col">Sous-tâches</th>
          <th scope="col">Bouton</th>
          <th scope="col" class="text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="template in items" :key="template.id">
          <td>
            <strong>{{ template.name }}</strong>
            <span v-if="!template.enabled" class="block text-sm text-base-content/70">Désactivé</span>
          </td>
          <td>
            {{ template.origins.map((origin) => ORIGINS[origin]).join(", ") }}
            <span v-if="template.keywords.length" class="block text-sm text-base-content/70">{{ template.keywords.join(", ") }}</span>
          </td>
          <td>
            <ul class="text-sm">
              <li v-for="step in template.steps" :key="step">{{ step }}</li>
            </ul>
          </td>
          <td>
            {{ template.button_label ?? "—" }}
            <span v-if="template.button_url" class="block text-sm text-base-content/70 break-all">{{ template.button_url }}</span>
          </td>
          <td class="text-right whitespace-nowrap">
            <RouterLink
              :to="`/admin/todo/modeles/${template.id}/edit`"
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
          <td colspan="5"><EmptyState text="Aucun modèle." /></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
