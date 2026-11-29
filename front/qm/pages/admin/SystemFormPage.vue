<script setup lang="ts">
/** Create or edit a system (`/admin/systems/new`, `/admin/systems/<id>/edit`, `system.manage`). */
import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import MediaPicker from "../../components/admin/MediaPicker.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "font-normal text-xs text-base-content/70";
const LIST = "/admin/systems/";

function toForm(system: Schemas["System"] | null) {
  return {
    name: system?.name ?? "",
    icon: system?.icon ?? "",
    iconMediaId: system?.icon_media_id ?? null,
    description: system?.description ?? "",
    referenceUrl: system?.reference_url ?? "",
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (systemId) => apiGet("/systems/{id}/", { id: systemId }),
  toForm,
  save: (systemId, values: ReturnType<typeof toForm>) => {
    const body = {
      name: values.name.trim(),
      icon: values.icon.trim() || null,
      icon_media_id: values.iconMediaId,
      description: values.description.trim() || null,
      reference_url: values.referenceUrl.trim() || null,
    };
    return systemId === null
      ? apiSend("post", "/systems/", {}, body)
      : apiSend("patch", "/systems/{id}/", { id: systemId }, body);
  },
  list: LIST,
  messages: { created: "Système créé.", updated: "Système mis à jour." },
  errors: {
    name: "Ce nom de système existe déjà.",
    reference_url: "Le lien de référence doit être une URL http(s) absolue.",
    icon_media_id: "L'icône doit être une image de la médiathèque.",
  },
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouveau système' : 'Système'" icon="ph-cube" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="Système introuvable." failed="Impossible de charger le système.">
    <!-- Name, icon, media picker, description, reference link. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'picker', 'textarea', 'input']" />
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
        <label for="icon" :class="LABEL">Icône <span :class="HINT">(chemin ou URL, optionnel)</span></label>
        <input id="icon" v-model="form.icon" type="text" class="input input-bordered w-full" />
      </div>
      <MediaPicker
        id="icon_media_id"
        v-model="form.iconMediaId"
        label="Icône depuis la médiathèque"
        help="remplace le chemin ci-dessus"
      />
      <div class="flex flex-col gap-1">
        <label for="description" :class="LABEL"
          >Description
          <span :class="HINT">(Markdown, optionnel — affichée sur la page publique du système)</span></label
        >
        <textarea
          id="description"
          v-model="form.description"
          rows="4"
          class="textarea textarea-bordered w-full"
        ></textarea>
      </div>
      <div class="flex flex-col gap-1">
        <label for="reference_url" :class="LABEL"
          >Lien de référence <span :class="HINT">(legrog.org, site officiel…, optionnel)</span></label
        >
        <input
          id="reference_url"
          v-model="form.referenceUrl"
          type="url"
          class="input input-bordered w-full"
          placeholder="https://legrog.org/…"
          autocomplete="off"
        />
      </div>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
