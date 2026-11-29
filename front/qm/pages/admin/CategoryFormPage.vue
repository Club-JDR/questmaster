<script setup lang="ts">
/**
 * Create or correct a Discord category (`/admin/channels/new`,
 * `/admin/channels/<id>/edit`, `channel.manage`). Creating makes a real
 * category on Discord, named from its type's template; editing only corrects
 * what QuestMaster tracks (its type, its channel count).
 */
import { useRoute } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { CATEGORY_TYPE_LABELS, CATEGORY_TYPES, type CategoryType } from "../../admin/categories";
import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/channels/";

function toForm(category: Schemas["Category"] | null) {
  return { type: (category?.type ?? "oneshot") as CategoryType, size: category?.size ?? 0 };
}

const creating = !useRoute().params.id;
const { id, row, form, busy, error, submit } = useAdminForm({
  // A Discord id does not fit a Number: kept as the string it is.
  parseId: (raw) => raw,
  load: (categoryId) => apiGet("/discord/categories/{categoryId}/", { categoryId }),
  toForm,
  save: (categoryId, values: ReturnType<typeof toForm>) =>
    categoryId === null
      ? apiSend("post", "/discord/categories/", {}, { type: values.type })
      : apiSend("patch", "/discord/categories/{categoryId}/", { categoryId }, values),
  list: LIST,
  messages: { created: "Catégorie Discord créée.", updated: "Catégorie mise à jour." },
  errors: { size: "La taille doit être un nombre de salons positif ou nul." },
  failed: creating ? "La création de la catégorie Discord a échoué." : undefined,
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouvelle catégorie' : 'Catégorie'" icon="ph-hash" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="Catégorie introuvable." failed="Impossible de charger la catégorie.">
    <!-- Discord id, type, size. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'input']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div v-if="id !== null" class="flex flex-col gap-1">
        <label for="id" :class="LABEL">Discord ID</label>
        <input id="id" type="text" class="input input-bordered w-full font-mono" :value="id" readonly />
      </div>
      <div class="flex flex-col gap-1">
        <label for="type" :class="LABEL">Type</label>
        <select
          id="type"
          v-model="form.type"
          class="select select-bordered w-full"
          required
          :aria-describedby="id === null ? 'type_help' : undefined"
        >
          <option v-for="type in CATEGORY_TYPES" :key="type" :value="type">{{ CATEGORY_TYPE_LABELS[type] }}</option>
        </select>
        <span v-if="id === null" id="type_help" class="text-xs text-base-content/70">
          Une catégorie Discord sera créée automatiquement (ex. <span class="font-mono">🎲 CAMPAGNES 3 📖</span>).
        </span>
      </div>
      <div v-if="id !== null" class="flex flex-col gap-1">
        <label for="size" :class="LABEL">Taille (nombre de salons)</label>
        <input id="size" v-model.number="form.size" type="number" min="0" class="input input-bordered w-full" required />
      </div>
      <AdminFormFooter
        :error="error"
        :busy="busy"
        :cancel="LIST"
        :submit="id === null ? 'Créer la catégorie Discord' : 'Enregistrer'"
      />
    </form>
  </div>
</template>
