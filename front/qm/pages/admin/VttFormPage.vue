<script setup lang="ts">
/** Create or edit a VTT (`/admin/vtts/new`, `/admin/vtts/<id>/edit`, `vtt.manage`). */
import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import MediaPicker from "../../components/admin/MediaPicker.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/vtts/";

function toForm(vtt: Schemas["Vtt"] | null) {
  return { name: vtt?.name ?? "", icon: vtt?.icon ?? "", iconMediaId: vtt?.icon_media_id ?? null };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (vttId) => apiGet("/vtts/{id}/", { id: vttId }),
  toForm,
  save: (vttId, values: ReturnType<typeof toForm>) => {
    const body = { name: values.name.trim(), icon: values.icon.trim() || null, icon_media_id: values.iconMediaId };
    return vttId === null
      ? apiSend("post", "/vtts/", {}, body)
      : apiSend("patch", "/vtts/{id}/", { id: vttId }, body);
  },
  list: LIST,
  messages: { created: "VTT créé.", updated: "VTT mis à jour." },
  errors: {
    name: "Ce nom de VTT existe déjà.",
    icon_media_id: "L'icône doit être une image de la médiathèque.",
  },
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouveau VTT' : 'VTT'" icon="ph-desktop" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="VTT introuvable." failed="Impossible de charger le VTT.">
    <!-- Name, icon, media picker. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'picker']" />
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
      <MediaPicker
        id="icon_media_id"
        v-model="form.iconMediaId"
        label="Icône depuis la médiathèque"
        help="remplace le chemin ci-dessus"
      />
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
