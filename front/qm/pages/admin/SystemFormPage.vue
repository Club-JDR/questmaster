<script setup lang="ts">
/**
 * Create or edit a system (`/admin/systems/new`, `/admin/systems/<id>/edit`, `system.manage`).
 * `?tache=<id>`: the admins' task asking for it, whose request fills the form, its pictures offered
 * as the icon; once created, the task is told, and shown.
 */
import { ref } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import MediaPicker from "../../components/admin/MediaPicker.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "font-normal text-xs text-base-content/70";
const todoId = Number(useRoute().query.tache) || null;
const LIST = todoId ? `/admin/todo/?tache=${todoId}` : "/admin/systems/";

/** The pictures of the message; `kept`: those already in the media library. */
const pictures = ref<{ id: number; name: string; preview: string }[]>([]);
const kept = new Map<number, number>();

/** What the task's request tells of the system; nothing when it can't be read. */
async function proposed() {
  if (!todoId) return {};
  const [asked, found] = await Promise.all([
    apiGet("/todos/{todoId}/", { todoId }).then((todo) => todo.asked_system, () => null),
    apiGet("/todos/{todoId}/pictures/", { todoId }).catch(() => []),
  ]);
  pictures.value = found;
  return { name: asked?.name ?? "", referenceUrl: asked?.reference_url ?? "", picture: found[0]?.id ?? null };
}

/** Put the chosen picture in the media library, once even if the system is then refused. */
async function keepPicture(pictureId: number): Promise<number> {
  const known = kept.get(pictureId);
  if (known) return known;
  const { media_id } = await apiSend("post", "/todos/{todoId}/pictures/{pictureId}/media/", { todoId: todoId!, pictureId });
  kept.set(pictureId, media_id);
  return media_id;
}

async function create(body: Schemas["SystemWrite"]): Promise<void> {
  const system = await apiSend("post", "/systems/", {}, body);
  // The system exists: a task finished meanwhile is no reason to fail.
  if (todoId) await apiSend("post", "/todos/{todoId}/system/", { todoId }, { system_id: system.id }).catch(() => undefined);
}

function toForm(system: Schemas["System"] | null) {
  return {
    name: system?.name ?? "",
    icon: system?.icon ?? "",
    iconMediaId: system?.icon_media_id ?? null,
    description: system?.description ?? "",
    referenceUrl: system?.reference_url ?? "",
    picture: null as number | null,
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (systemId) => apiGet("/systems/{id}/", { id: systemId }),
  toForm,
  proposed,
  save: async (systemId, values: ReturnType<typeof toForm>) => {
    const body = {
      name: values.name.trim(),
      icon: values.picture === null ? values.icon.trim() || null : null,
      icon_media_id: values.picture === null ? values.iconMediaId : await keepPicture(values.picture),
      description: values.description.trim() || null,
      reference_url: values.referenceUrl.trim() || null,
    };
    return systemId === null
      ? create(body)
      : apiSend("patch", "/systems/{id}/", { id: systemId }, body);
  },
  list: LIST,
  messages: { created: "Système créé.", updated: "Système mis à jour." },
  errors: {
    name: "Ce nom de système existe déjà.",
    reference_url: "Le lien de référence doit être une URL http(s) absolue.",
    file: "Cette image ne peut pas servir d'icône : choisissez-en une autre, ou aucune.",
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
      <fieldset v-if="pictures.length">
        <legend :class="LABEL">Icône</legend>
        <div class="flex flex-wrap gap-3">
          <label v-for="(picture, index) in pictures" :key="picture.id" class="flex flex-col items-center gap-1 cursor-pointer">
            <img :src="picture.preview" alt="" class="w-24 h-24 object-contain rounded border border-base-300" />
            <span class="flex items-center gap-2 text-sm">
              <input v-model="form.picture" type="radio" name="picture" class="radio radio-sm" :value="picture.id" />
              Image {{ index + 1 }} du message
            </span>
          </label>
        </div>
        <label class="flex items-center gap-2 py-2 text-sm cursor-pointer">
          <input v-model="form.picture" type="radio" name="picture" class="radio radio-sm" :value="null" />
          Une autre image, ou aucune
        </label>
      </fieldset>
      <div v-if="form.picture === null" class="flex flex-col gap-1">
        <label for="icon" :class="LABEL">Icône <span :class="HINT">(chemin ou URL, optionnel)</span></label>
        <input id="icon" v-model="form.icon" type="text" class="input input-bordered w-full" />
      </div>
      <MediaPicker
        v-if="form.picture === null"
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
