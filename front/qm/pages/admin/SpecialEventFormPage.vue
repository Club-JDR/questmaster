<script setup lang="ts">
/** Create or edit a special event (`/admin/special-events/new`, `<id>/edit`, `special_event.manage`). */
import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { hexColor, parseHexColor } from "@shared/format";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/special-events/";

function toForm(event: Schemas["SpecialEvent"] | null) {
  return {
    name: event?.name ?? "",
    emoji: event?.emoji ?? "",
    // The colour input always has a value: black when none was chosen.
    color: hexColor(event?.color) ?? "#000000",
    active: event?.active ?? false,
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (eventId) => apiGet("/special-events/{id}/", { id: eventId }),
  toForm,
  save: (eventId, values: ReturnType<typeof toForm>) => {
    const body = {
      name: values.name.trim(),
      emoji: values.emoji.trim() || null,
      color: parseHexColor(values.color),
      active: values.active,
    };
    return eventId === null
      ? apiSend("post", "/special-events/", {}, body)
      : apiSend("patch", "/special-events/{id}/", { id: eventId }, body);
  },
  list: LIST,
  messages: { created: "Événement créé.", updated: "Événement mis à jour." },
  errors: {
    name: "Ce nom d'événement existe déjà.",
    emoji: "L'emoji ne doit pas dépasser 32 caractères.",
  },
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouvel événement' : 'Événement'" icon="ph-sparkle" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="Événement introuvable." failed="Impossible de charger l'événement.">
    <!-- Name, emoji, colour, the "active" toggle. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'input', 'toggle']" />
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
        <label for="emoji" :class="LABEL"
          >Emoji <span class="font-normal text-xs text-base-content/70">(optionnel)</span></label
        >
        <input id="emoji" v-model="form.emoji" type="text" class="input input-bordered w-full" maxlength="32" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="color" :class="LABEL">Couleur</label>
        <input
          id="color"
          v-model="form.color"
          type="color"
          class="h-10 w-20 p-0 border-none cursor-pointer bg-transparent"
        />
      </div>
      <label class="flex items-center gap-2 cursor-pointer select-none">
        <input v-model="form.active" type="checkbox" class="toggle toggle-primary toggle-sm" />
        <span class="text-sm text-base-content/70">Actif</span>
      </label>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
