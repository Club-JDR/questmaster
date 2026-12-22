<script setup lang="ts">
/**
 * Create or edit a gratitude campaign (`/admin/gratitude/new`, `<id>/edit`,
 * `gratitude.manage`): its name (the heading its letters are shown under),
 * emoji, colour, introduction, writing period, delivery time, and its rules:
 * moderated or not, anonymous letters or not, how many letters a member may
 * write. A new one may start from a model (Christmas, Valentine's Day).
 */
import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { hexColor, parseHexColor, toParisInput } from "@shared/format";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { INTRO_MAX } from "../../gratitude";
import { GRATITUDE_FORM_TOUR } from "../../tours";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-xs text-base-content/70";
const LIST = "/admin/gratitude/";

type Form = ReturnType<typeof toForm>;

function toForm(campaign: Schemas["GratitudeCampaign"] | null) {
  return {
    name: campaign?.name ?? "",
    emoji: campaign?.emoji ?? "",
    // The colour input always has a value: black when none was chosen.
    color: hexColor(campaign?.color) ?? "#000000",
    intro: campaign?.intro ?? "",
    opens_at: campaign ? toParisInput(campaign.opens_at) : "",
    closes_at: campaign ? toParisInput(campaign.closes_at) : "",
    delivers_at: campaign ? toParisInput(campaign.delivers_at) : "",
    moderated: campaign?.moderated ?? true,
    allow_anonymous: campaign?.allow_anonymous ?? true,
    max_letters: campaign?.max_letters ?? null,
    delivered: campaign?.status === "delivered",
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (campaignId) => apiGet("/gratitude/campaigns/{campaignId}/", { campaignId }),
  toForm,
  save: (campaignId, values: Form) => {
    // Offset-less dates: the API reads them as Europe/Paris wall clock.
    const body = {
      name: values.name.trim(),
      emoji: values.emoji.trim() || null,
      color: parseHexColor(values.color),
      intro: values.intro.trim() || null,
      opens_at: values.opens_at,
      closes_at: values.closes_at,
      delivers_at: values.delivers_at,
      moderated: values.moderated,
      allow_anonymous: values.allow_anonymous,
      max_letters: values.max_letters || null,
    };
    return campaignId === null
      ? apiSend("post", "/gratitude/campaigns/", {}, body)
      : apiSend("patch", "/gratitude/campaigns/{campaignId}/", { campaignId }, body);
  },
  list: LIST,
  messages: { created: "Campagne créée.", updated: "Campagne mise à jour." },
  errors: {
    name: "Ce nom est vide ou déjà pris par une autre campagne.",
    closes_at: "L'écriture doit se terminer après son ouverture.",
    delivers_at: "Les lettres se distribuent une fois l'écriture close.",
    max_letters: "Un membre doit pouvoir écrire au moins une lettre.",
    moderated: "Les lettres sont distribuées : la validation ne peut plus changer.",
    intro: `L'introduction dépasse ${INTRO_MAX} caractères.`,
  },
});

const year = new Date().getFullYear();
/** Starting points for a new campaign; everything stays editable. */
const MODELS = [
  {
    label: "Lettres de gratitude (Noël)",
    values: {
      name: `Lettres de gratitude ${year}`,
      emoji: "🎄",
      color: "#be2f30",
      intro: "Un mot gentil pour les personnes qui ont fait votre année de jeu : une table, une partie, un moment.",
      opens_at: `${year}-12-01T00:00`,
      closes_at: `${year}-12-20T23:59`,
      delivers_at: `${year}-12-24T18:00`,
      allow_anonymous: true,
      max_letters: null,
    },
  },
  {
    label: "Saint-Valentin (une seule lettre)",
    values: {
      name: `Saint-Valentin ${year + 1}`,
      emoji: "💌",
      color: "#e469bb",
      intro: "Une lettre, une seule : pour la personne du club qui compte le plus pour vous.",
      opens_at: `${year + 1}-02-01T00:00`,
      closes_at: `${year + 1}-02-13T23:59`,
      delivers_at: `${year + 1}-02-14T08:00`,
      allow_anonymous: true,
      max_letters: 1,
    },
  },
];

function applyModel(values: Partial<Form>): void {
  form.value = { ...form.value, ...values };
}
</script>

<template>
  <PageTour :steps="GRATITUDE_FORM_TOUR" :ready="row.state.value === 'ready'" />
  <AdminPageHeader :title="id === null ? 'Nouvelle campagne de lettres' : 'Campagne de lettres'" icon="ph-envelope-simple" />
  <LoadStatus
    :state="row.state.value"
    :retry="row.load"
    not-found="Campagne introuvable."
    failed="Impossible de charger la campagne."
  >
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'input', 'textarea', 'input', 'input', 'input', 'toggle', 'toggle', 'input']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-2xl">
    <form class="card-body space-y-4" @submit.prevent="submit">
      <div data-tour="gratitude-models" v-if="id === null" class="flex flex-wrap items-center gap-2">
        <span class="text-sm text-base-content/70">Partir d'un modèle :</span>
        <button
          v-for="model in MODELS"
          :key="model.label"
          type="button"
          class="btn btn-sm btn-outline"
          @click="applyModel(model.values)"
        >
          {{ model.label }}
        </button>
      </div>

      <div data-tour="gratitude-name" class="flex flex-col gap-1">
        <label for="name" :class="LABEL">Nom</label>
        <input id="name" v-model="form.name" type="text" class="input input-bordered w-full" required autocomplete="off" aria-describedby="name-help" />
        <span id="name-help" :class="HINT">Le titre du groupe où les lettres apparaissent sur les profils.</span>
      </div>
      <div class="grid sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <label for="emoji" :class="LABEL">Emoji <span class="font-normal text-xs text-base-content/70">(optionnel)</span></label>
          <input id="emoji" v-model="form.emoji" type="text" class="input input-bordered w-full" maxlength="32" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="color" :class="LABEL">Couleur du bandeau</label>
          <input id="color" v-model="form.color" type="color" class="h-10 w-20 p-0 border-none cursor-pointer bg-transparent" />
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="intro" :class="LABEL">Introduction <span class="font-normal text-xs text-base-content/70">(optionnel)</span></label>
        <textarea id="intro" v-model="form.intro" class="textarea textarea-bordered w-full" rows="3" :maxlength="INTRO_MAX"></textarea>
      </div>

      <fieldset data-tour="gratitude-calendar" class="grid sm:grid-cols-3 gap-4">
        <legend :class="LABEL" class="mb-2">Calendrier (heure de Paris)</legend>
        <div class="flex flex-col gap-1">
          <label for="opens_at" :class="LABEL">Ouverture de l'écriture</label>
          <input id="opens_at" v-model="form.opens_at" type="datetime-local" class="input input-bordered w-full" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="closes_at" :class="LABEL">Fin de l'écriture</label>
          <input id="closes_at" v-model="form.closes_at" type="datetime-local" class="input input-bordered w-full" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="delivers_at" :class="LABEL">Distribution</label>
          <input id="delivers_at" v-model="form.delivers_at" type="datetime-local" class="input input-bordered w-full" required aria-describedby="delivery-help" />
        </div>
        <p id="delivery-help" :class="HINT" class="sm:col-span-3">
          Les lettres sont distribuées automatiquement à cette heure, et annoncées dans le salon des membres. Entre la
          fin de l'écriture et la distribution, les admins valident les lettres.
        </p>
      </fieldset>

      <fieldset data-tour="gratitude-rules" class="space-y-3">
        <legend :class="LABEL" class="mb-2">Règles</legend>
        <label class="flex items-start gap-3 cursor-pointer select-none">
          <input v-model="form.moderated" type="checkbox" class="toggle toggle-primary toggle-sm mt-0.5" :disabled="form.delivered" />
          <span>
            Validation par les admins
            <span class="block" :class="HINT">Seules les lettres validées sont distribuées.</span>
          </span>
        </label>
        <label class="flex items-start gap-3 cursor-pointer select-none">
          <input v-model="form.allow_anonymous" type="checkbox" class="toggle toggle-primary toggle-sm mt-0.5" />
          <span>
            Lettres anonymes possibles
            <span class="block" :class="HINT">Le nom est caché au destinataire, jamais aux admins.</span>
          </span>
        </label>
        <div class="flex flex-col gap-1 max-w-xs">
          <label for="max_letters" :class="LABEL">Lettres par membre</label>
          <input
            id="max_letters"
            v-model.number="form.max_letters"
            type="number"
            min="1"
            class="input input-bordered w-full"
            placeholder="Sans limite"
            aria-describedby="max-help"
          />
          <span id="max-help" :class="HINT">Vide : sans limite (une par destinataire). 1 pour une Saint-Valentin.</span>
        </div>
      </fieldset>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
