<script setup lang="ts">
/**
 * A GM's preferences (`/preferences/`): the values a new game form starts
 * with. They never touch existing games, nor an edit or a clone. A field left
 * empty sets no preference (the API clears it).
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import AmbienceToggles from "../components/forms/AmbienceToggles.vue";
import MarkdownEditor from "../components/forms/MarkdownEditor.vue";
import { actionError } from "../gameDetails";
import { CHARACTER_OPTIONS, XP_OPTIONS } from "../gameForm";
import { useUnsavedGuard } from "../unsaved";

type GameDefaults = Schemas["Preferences"]["game_defaults"];

/** What the form edits: "" = no preference. */
interface PreferenceValues {
  type: string;
  system: string;
  vtt: string;
  sessionLength: number | "";
  partySize: number | "";
  partySelection: boolean;
  xp: string;
  characters: string;
  ambience: string[];
  description: string;
  complement: string;
}

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const NONE = "(Aucune préférence)";
const SAVED = "Préférences mises à jour.";
const SAVE_FAILED = "Une erreur est survenue pendant l'enregistrement des préférences.";

const { session, ready } = useSession();

function toValues(saved: GameDefaults): PreferenceValues {
  return {
    type: saved.type ?? "",
    system: saved.system_id == null ? "" : String(saved.system_id),
    vtt: saved.vtt_id == null ? "" : String(saved.vtt_id),
    sessionLength: saved.session_length ?? "",
    partySize: saved.party_size ?? "",
    partySelection: saved.party_selection ?? false,
    xp: saved.xp ?? "",
    characters: saved.characters ?? "",
    ambience: [...(saved.ambience ?? [])],
    description: saved.description ?? "",
    complement: saved.complement ?? "",
  };
}

/** The `PUT` body: a field left empty is left out (no preference). */
function toBody(values: PreferenceValues): Schemas["Preferences"] {
  const defaults: Record<string, unknown> = {
    type: values.type,
    system_id: values.system ? Number(values.system) : "",
    vtt_id: values.vtt ? Number(values.vtt) : "",
    session_length: values.sessionLength,
    party_size: values.partySize,
    party_selection: values.partySelection || "",
    xp: values.xp,
    characters: values.characters,
    ambience: values.ambience.length ? [...values.ambience] : "",
    description: values.description.trim() ? values.description : "",
    complement: values.complement.trim() ? values.complement : "",
  };
  return {
    game_defaults: Object.fromEntries(
      Object.entries(defaults).filter(([, value]) => value !== ""),
    ) as GameDefaults,
  };
}

const page = useResource(async () => {
  await ready;
  if (!session.user?.is_gm) return null;
  const [preferences, systems, vtts] = await Promise.all([
    apiGet("/users/me/preferences/"),
    apiGet("/systems/"),
    apiGet("/vtts/"),
  ]);
  return { values: toValues(preferences.game_defaults), systems, vtts };
});
const loaded = computed(() => page.data.value);
const notGm = computed(() => page.state.value === "ready" && !page.data.value);

const values = ref<PreferenceValues | null>(null);
const { saved: markSaved } = useUnsavedGuard(() => values.value);
watch(loaded, (data) => {
  values.value = data ? structuredClone(data.values) : null;
  markSaved();
});

const { busy, run } = useAction();
const status = ref<{ ok: boolean; message: string } | null>(null);
const description = ref<InstanceType<typeof MarkdownEditor> | null>(null);
const complement = ref<InstanceType<typeof MarkdownEditor> | null>(null);

async function save(): Promise<void> {
  const data = values.value;
  if (!data) return;
  await run(
    async () => {
      status.value = null;
      const saved = await apiSend("put", "/users/me/preferences/", {}, toBody(data));
      values.value = toValues(saved.game_defaults);
      markSaved();
      status.value = { ok: true, message: SAVED };
    },
    (failure) => {
      status.value = { ok: false, message: actionError(failure, SAVE_FAILED) };
    },
  );
}
</script>

<template>
  <div>
    <h1 class="text-center font-black text-2xl my-4">
      <i class="ph ph-sliders-horizontal" aria-hidden="true"></i> Mes préférences
    </h1>

    <p class="text-center text-sm text-base-content/70 max-w-2xl mx-auto mb-4">
      Ces valeurs pré-remplissent le formulaire de création d'une nouvelle annonce. Elles n'ont aucun effet
      sur les annonces existantes, y compris lorsque vous en éditez ou clonez une. Laissez un champ vide pour
      ne définir aucune préférence.
    </p>

    <LoadStatus
      :state="page.state.value"
      :skeleton="page.data.value ? undefined : 'form'"
      loading="Chargement des préférences…"
      failed="Impossible de charger vos préférences."
    />
    <div v-if="notGm" role="alert" class="alert alert-warning max-w-2xl mx-auto">
      <i class="ph ph-warning text-lg" aria-hidden="true"></i>
      <span>Les préférences pré-remplissent le formulaire d'annonce : elles sont réservées aux MJ.</span>
    </div>

    <form v-if="loaded && values" class="max-w-3xl mx-auto space-y-4" @submit.prevent="save">
      <div class="card bg-base-100 shadow-md">
        <div class="card-body p-4 space-y-3">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="flex flex-col gap-1">
              <label for="pref_type" :class="LABEL">Type de session</label>
              <select id="pref_type" v-model="values.type" class="select select-bordered w-full">
                <option value="">{{ NONE }}</option>
                <option value="oneshot">One Shot</option>
                <option value="campaign">Campagne</option>
              </select>
            </div>
            <div class="flex flex-col gap-1">
              <label for="pref_system" :class="LABEL">Système</label>
              <select id="pref_system" v-model="values.system" class="select select-bordered w-full">
                <option value="">{{ NONE }}</option>
                <option v-for="system in loaded.systems" :key="system.id" :value="String(system.id)">
                  {{ system.name }}
                </option>
              </select>
            </div>
            <div class="flex flex-col gap-1">
              <label for="pref_vtt" :class="LABEL">VTT</label>
              <select id="pref_vtt" v-model="values.vtt" class="select select-bordered w-full">
                <option value="">{{ NONE }}</option>
                <option v-for="vtt in loaded.vtts" :key="vtt.id" :value="String(vtt.id)">{{ vtt.name }}</option>
              </select>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="flex flex-col gap-1">
              <label for="pref_session_length" :class="LABEL">Durée par session (h)</label>
              <input
                id="pref_session_length"
                v-model.number="values.sessionLength"
                type="number"
                step="0.5"
                min="0.5"
                max="24"
                class="input input-bordered w-full"
              />
            </div>
            <div class="flex flex-col gap-1">
              <label for="pref_party_size" :class="LABEL">Nombre de joueur·euses</label>
              <input
                id="pref_party_size"
                v-model.number="values.partySize"
                type="number"
                step="1"
                min="1"
                max="99"
                class="input input-bordered w-full"
              />
            </div>
            <label class="flex items-center gap-2 cursor-pointer select-none self-end pb-2">
              <input v-model="values.partySelection" type="checkbox" class="toggle toggle-primary toggle-sm" />
              <span class="text-sm text-base-content/70">Sur sélection</span>
            </label>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="flex flex-col gap-1">
              <label for="pref_xp" :class="LABEL">Expérience</label>
              <select id="pref_xp" v-model="values.xp" class="select select-bordered w-full">
                <option value="">{{ NONE }}</option>
                <option v-for="[value, label] in XP_OPTIONS" :key="value" :value="value">{{ label }}</option>
              </select>
            </div>
            <div class="flex flex-col gap-1">
              <label for="pref_characters" :class="LABEL">Personnages</label>
              <select id="pref_characters" v-model="values.characters" class="select select-bordered w-full">
                <option value="">{{ NONE }}</option>
                <option v-for="[value, label] in CHARACTER_OPTIONS" :key="value" :value="value">
                  {{ label }}
                </option>
              </select>
            </div>
          </div>

          <AmbienceToggles v-model="values.ambience" inline />
        </div>
      </div>

      <div class="card bg-base-100 shadow-md">
        <div class="card-body p-4 space-y-3">
          <div class="flex flex-col gap-1">
            <label id="pref_description_label" :class="LABEL" @click="description?.focus()">
              Canevas de description
            </label>
            <MarkdownEditor
              ref="description"
              v-model="values.description"
              label-id="pref_description_label"
              placeholder="Ex. : un plan type avec les sections que vous détaillez habituellement (Pitch, Ambiance, Ce qu'il faut savoir...). Pas une description toute faite : juste de quoi partir plus vite."
            />
          </div>
          <div class="flex flex-col gap-1">
            <label id="pref_complement_label" :class="LABEL" @click="complement?.focus()">
              Canevas d'informations complémentaires
            </label>
            <MarkdownEditor
              ref="complement"
              v-model="values.complement"
              label-id="pref_complement_label"
              min-height="100px"
              placeholder="Ex. : des rappels que vous ajoutez systématiquement (niveau des personnages, utilisation d'IA ou non, partie ou support en anglais…)."
            />
          </div>
        </div>
      </div>

      <div aria-live="polite">
        <div v-if="status" class="alert text-sm" :class="status.ok ? 'alert-success' : 'alert-error'">
          <i class="ph" :class="status.ok ? 'ph-check-circle' : 'ph-x-circle'" aria-hidden="true"></i>
          <span>{{ status.message }}</span>
        </div>
      </div>

      <button type="submit" class="btn btn-primary btn-block gap-2" :disabled="busy">
        <i class="ph ph-floppy-disk" aria-hidden="true"></i> Enregistrer mes préférences
      </button>
    </form>
  </div>
</template>
