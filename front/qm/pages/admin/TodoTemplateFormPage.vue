<script setup lang="ts">
/** Create or edit a task template (`/admin/todo/modeles/new`, `/admin/todo/modeles/<id>/edit`, admins only). */
import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import { ORIGINS, type TodoTemplate } from "../../admin/todos";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-sm text-base-content/70";
const LIST = "/admin/todo/modeles/";
/** The service's limits (`TODO_TEMPLATE_*` in config/constants.py). */
const NAME_MAX = 80;
const LABEL_MAX = 40;
const URL_MAX = 300;

const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

function toForm(template: TodoTemplate | null) {
  return {
    name: template?.name ?? "",
    origins: template?.origins ?? (["message"] as TodoTemplate["origins"]),
    keywords: template?.keywords.join("\n") ?? "",
    steps: template?.steps.join("\n") ?? "",
    buttonLabel: template?.button_label ?? "",
    buttonUrl: template?.button_url ?? "",
    enabled: template?.enabled ?? true,
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (templateId) => apiGet("/todo-templates/{id}/", { id: templateId }),
  toForm,
  save: (templateId, values: ReturnType<typeof toForm>) => {
    const body = {
      name: values.name.trim(),
      origins: values.origins,
      keywords: lines(values.keywords),
      steps: lines(values.steps),
      button_label: values.buttonLabel.trim() || null,
      button_url: values.buttonUrl.trim() || null,
      enabled: values.enabled,
    };
    return templateId === null
      ? apiSend("post", "/todo-templates/", {}, body)
      : apiSend("patch", "/todo-templates/{id}/", { id: templateId }, body);
  },
  list: LIST,
  messages: { created: "Modèle créé.", updated: "Modèle mis à jour." },
  errors: {
    name: `Ce nom existe déjà, ou dépasse ${NAME_MAX} caractères.`,
    origins: "Choisissez au moins une origine.",
    keywords: "Il faut des mots-clés pour les messages des membres : 30 au maximum, de 60 caractères chacun.",
    button_label: `Donnez un texte au bouton, de ${LABEL_MAX} caractères au maximum.`,
    button_url: "L'adresse du bouton doit commencer par / (une page de QuestMaster) ou https://, sans espace ni autre repère que {tache} et {personne}.",
    steps: "19 sous-tâches au maximum, de 100 caractères chacune.",
  },
});
</script>

<template>
  <AdminPageHeader :title="id === null ? 'Nouveau modèle de tâche' : 'Modèle de tâche'" icon="ph-stack" />
  <LoadStatus :state="row.state.value" :retry="row.load" not-found="Modèle introuvable." failed="Impossible de charger le modèle.">
    <!-- Name, origins, keywords, subtasks, the button's text and address. -->
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'textarea', 'textarea', 'textarea', 'input', 'input']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div class="flex flex-col gap-1">
        <label for="name" :class="LABEL">Nom</label>
        <input id="name" v-model="form.name" type="text" class="input w-full" required :maxlength="NAME_MAX" autocomplete="off" />
      </div>
      <fieldset>
        <legend :class="LABEL">D'où vient la demande</legend>
        <label v-for="(label, origin) in ORIGINS" :key="origin" class="flex items-center gap-2 py-1 cursor-pointer">
          <input v-model="form.origins" type="checkbox" class="checkbox checkbox-sm" :value="origin" /> {{ label }}
        </label>
      </fieldset>
      <div class="flex flex-col gap-1">
        <label for="keywords" :class="LABEL">Mots-clés, un par ligne</label>
        <textarea id="keywords" v-model="form.keywords" rows="4" class="textarea w-full" aria-describedby="keywords-hint"></textarea>
        <p id="keywords-hint" :class="HINT">
          Un seul suffit, sans tenir compte des accents ni des majuscules : « système » reconnaît aussi « Systemes ».
          Avec un +, il faut tous les mots : « ajouter + QM ».
          Obligatoires pour les messages ; sans mot-clé, tous les signalements cochés sont reconnus.
        </p>
      </div>
      <div class="flex flex-col gap-1">
        <label for="steps" :class="LABEL">Sous-tâches, une par ligne</label>
        <textarea id="steps" v-model="form.steps" rows="6" class="textarea w-full" aria-describedby="steps-hint"></textarea>
        <p id="steps-hint" :class="HINT">
          Un signalement commence toujours par « Prévenir la personne que son signalement est pris en compte ».
        </p>
      </div>
      <fieldset class="space-y-3" aria-describedby="button-hint">
        <legend :class="LABEL">Bouton sur la tâche (facultatif)</legend>
        <div class="flex flex-col gap-1">
          <label for="button-label" :class="LABEL">Texte du bouton</label>
          <input id="button-label" v-model="form.buttonLabel" type="text" class="input w-full" :maxlength="LABEL_MAX" :required="Boolean(form.buttonUrl.trim())" autocomplete="off" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="button-url" :class="LABEL">Adresse du bouton</label>
          <input id="button-url" v-model="form.buttonUrl" type="text" class="input w-full" :maxlength="URL_MAX" :required="Boolean(form.buttonLabel.trim())" placeholder="/admin/vtts/new ou https://…" autocomplete="off" />
        </div>
        <div id="button-hint" :class="HINT">
          <p>Une page de QuestMaster (commence par /) ou une adresse https://. Deux repères sont remplacés :</p>
          <ul class="list-disc pl-5">
            <li><code>{tache}</code> : le numéro de la tâche. <code>/admin/systems/new?tache={tache}</code> pré-remplit le nouveau système d'après la demande, puis coche la sous-tâche du même nom que le bouton.</li>
            <li><code>{personne}</code> : la personne signalée, si elle a un compte (sinon, pas de bouton). <code>/admin/infractions/user/{personne}</code> ouvre ses infractions.</li>
          </ul>
        </div>
      </fieldset>
      <label class="flex items-center gap-2 cursor-pointer">
        <input v-model="form.enabled" type="checkbox" class="checkbox checkbox-sm" /> Modèle actif
      </label>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
