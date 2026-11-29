<script setup lang="ts">
/** Create or edit a badge definition (`/admin/trophies/new`, `/admin/trophies/<id>/edit`, `trophy.manage`). */
import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/trophies/";

function toForm(trophy: Schemas["Trophy"] | null) {
  return { name: trophy?.name ?? "", icon: trophy?.icon ?? "", unique: trophy?.unique ?? false };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (trophyId) => apiGet("/trophies/{trophyId}/", { trophyId }),
  toForm,
  save: (trophyId, values: ReturnType<typeof toForm>) => {
    const body = { name: values.name.trim(), icon: values.icon.trim() || null, unique: values.unique };
    return trophyId === null
      ? apiSend("post", "/trophies/", {}, body)
      : apiSend("patch", "/trophies/{trophyId}/", { trophyId }, body);
  },
  list: LIST,
  messages: { created: "Badge créé.", updated: "Badge mis à jour." },
  errors: { name: "Ce nom de badge existe déjà." },
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouveau badge' : 'Badge'" icon="ph-trophy" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="Badge introuvable." failed="Impossible de charger le badge.">
    <!-- Name, icon, the "unique" toggle. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'toggle']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div class="flex flex-col gap-1">
        <label for="name" :class="LABEL">Nom</label>
        <input
          id="name"
          v-model="form.name"
          type="text"
          class="input input-bordered w-full"
          maxlength="64"
          required
          autocomplete="off"
        />
      </div>
      <div class="flex flex-col gap-1">
        <label for="icon" :class="LABEL"
          >Icône <span class="font-normal text-xs text-base-content/70">(chemin ou URL, optionnel)</span></label
        >
        <input id="icon" v-model="form.icon" type="text" class="input input-bordered w-full" />
      </div>
      <label class="flex items-center gap-2 cursor-pointer select-none">
        <input id="unique" v-model="form.unique" type="checkbox" class="toggle toggle-primary toggle-sm" />
        <span class="text-sm text-base-content/70">Badge unique (une seule fois par utilisateur)</span>
      </label>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
