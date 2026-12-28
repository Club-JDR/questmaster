<script setup lang="ts">
/**
 * What one says of oneself, from one's own profile: age bracket, gender and
 * experience, all optional and each private unless they show it. Entering or
 * leaving the 15-17 only asks the admins, who check first; a 15-17 is never
 * offered to show it.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { AGE_LABELS, ageError, ownChoices, type AgeBracket } from "../../ageBracket";
import { EXPERIENCE_LEVELS, GENDER_LABELS, type Gender, type ProfileFacts } from "../../profileFacts";
import { LABEL } from "@shared/forms";


const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [message: string] }>();

const page = useResource(
  async () => {
    const [age, facts] = await Promise.all([apiGet("/users/me/age-bracket/"), apiGet("/users/me/profile-facts/")]);
    return { age, facts };
  },
  { immediate: false },
);

const values = ref({
  bracket: "" as AgeBracket | "",
  ageShown: false,
  gender: "" as Gender | "",
  genderShown: false,
  experience: 0,
  experienceShown: false,
});
watch(page.data, (saved) => {
  if (!saved) return;
  const { age, facts } = saved;
  values.value = {
    bracket: age.bracket ?? "",
    ageShown: age.shown,
    gender: facts.gender ?? "",
    genderShown: facts.gender_shown,
    experience: facts.experience ?? 0,
    experienceShown: facts.experience_shown,
  };
});

const age = computed(() => page.data.value?.age ?? null);
const minor = computed(() => age.value?.bracket === "15-17");
/** Saving would ask the admins: in or out of 15-17. */
const asks = computed(() => minor.value !== (values.value.bracket === "15-17"));
const ageHidden = computed(() => minor.value || asks.value);

const failure = ref("");
// Read again each time: an admin may have answered since.
watch(
  open,
  (value) => {
    if (!value) return;
    failure.value = "";
    page.data.value = null;
    void page.load();
  },
  { immediate: true },
);

/** The body to send for the age bracket, null when nothing changed (or it waits for the admins). */
function ageBody(): Schemas["OwnAgeBracketInput"] | null {
  const saved = age.value;
  if (!saved || saved.pending) return null;
  const bracket = values.value.bracket || null;
  const shown = values.value.ageShown && bracket !== null && !ageHidden.value;
  return bracket === saved.bracket && shown === saved.shown ? null : { bracket, shown };
}

function factsBody(): ProfileFacts {
  const { gender, genderShown, experience, experienceShown } = values.value;
  return {
    gender: gender || null,
    gender_shown: genderShown && gender !== "",
    experience: experience || null,
    experience_shown: experienceShown && experience > 0,
  };
}

const { busy, run } = useAction();

async function save(): Promise<void> {
  failure.value = "";
  await run(
    async () => {
      // Both replace what is saved: sending them again after a failure is harmless.
      await apiSend("put", "/users/me/profile-facts/", {}, factsBody());
      const body = ageBody();
      const saved = body && (await apiSend("put", "/users/me/age-bracket/", {}, body));
      open.value = false;
      emit("saved", saved?.pending ? "Infos mises à jour. Les admins vérifieront votre tranche d'âge." : "Infos mises à jour.");
    },
    (error) => {
      failure.value = ageError(error);
    },
  );
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Mes infos" icon="ph-identification-card">
    <div class="pt-3 space-y-4">
      <p class="text-sm text-base-content/70">
        Tout est facultatif, et privé tant que vous ne l'affichez pas. Vos réponses alimentent les statistiques du
        club, sans votre nom.
      </p>

      <LoadStatus
        :state="page.state.value" :retry="page.load"
        loading="Chargement de vos infos…"
        failed="Impossible de charger vos infos."
      >
        <template v-if="!page.data.value" #skeleton>
          <div class="space-y-4">
            <template v-for="index in 3" :key="index">
              <SkeletonField />
              <SkeletonField shape="toggle" />
            </template>
          </div>
        </template>
      </LoadStatus>

      <form v-if="age" class="space-y-5" @submit.prevent="save">
        <div class="space-y-2">
          <p v-if="age.pending" :class="LABEL">Tranche d'âge</p>
          <label v-else for="age_bracket" :class="LABEL">Tranche d'âge</label>
          <p v-if="age.pending" class="text-sm">
            Vous avez indiqué être dans la tranche <strong>{{ AGE_LABELS[minor ? "18+" : "15-17"] }}</strong>. Un·e
            admin doit le vérifier avant que ce soit enregistré, et vous contactera si besoin.
          </p>
          <template v-else>
            <select
              id="age_bracket"
              v-model="values.bracket"
              class="select select-bordered w-full"
              aria-describedby="age_bracket_hint"
            >
              <option v-if="!age.bracket" value="">Non renseignée</option>
              <option v-for="choice in ownChoices(age.bracket)" :key="choice" :value="choice">
                {{ AGE_LABELS[choice] }}
              </option>
            </select>
            <label v-if="!ageHidden" class="flex items-center gap-2 text-sm">
              <input
                v-model="values.ageShown"
                type="checkbox"
                class="toggle toggle-primary toggle-sm"
                :disabled="!values.bracket"
              />
              Afficher ma tranche d'âge sur mon profil
            </label>
          </template>
          <p v-if="!age.pending" id="age_bracket_hint" class="text-sm text-base-content/70 mt-1">
            <template v-if="asks">Un·e admin vérifiera avant d'enregistrer ce changement. </template>
            <template v-if="values.bracket === '15-17'">Cette tranche n'apparaît jamais sur votre profil. </template>
            Elle sert aussi à protéger les mineur·es : les admins la voient, et les personnes qui accueillent les
            membres savent seulement si vous êtes majeur·e.
          </p>
        </div>

        <div class="space-y-2">
          <label for="profile_gender" :class="LABEL">Genre</label>
          <select id="profile_gender" v-model="values.gender" class="select select-bordered w-full">
            <option value="">Non renseigné</option>
            <option v-for="(label, key) in GENDER_LABELS" :key="key" :value="key">{{ label }}</option>
          </select>
          <label class="flex items-center gap-2 text-sm">
            <input
              v-model="values.genderShown"
              type="checkbox"
              class="toggle toggle-primary toggle-sm"
              :disabled="!values.gender"
            />
            Afficher mon genre sur mon profil
          </label>
        </div>

        <div class="space-y-2">
          <div class="flex justify-between gap-3">
            <label for="profile_experience" :class="LABEL">Expérience en JDR</label>
            <span class="text-sm" aria-hidden="true">{{ EXPERIENCE_LEVELS[values.experience] }}</span>
          </div>
          <input
            id="profile_experience"
            v-model.number="values.experience"
            type="range"
            class="range range-primary range-sm w-full"
            min="0"
            :max="EXPERIENCE_LEVELS.length - 1"
            step="1"
            :aria-valuetext="EXPERIENCE_LEVELS[values.experience]"
          />
          <label class="flex items-center gap-2 text-sm">
            <input
              v-model="values.experienceShown"
              type="checkbox"
              class="toggle toggle-primary toggle-sm"
              :disabled="!values.experience"
            />
            Afficher mon expérience sur mon profil
          </label>
        </div>

        <p v-if="failure" role="alert" class="text-sm text-error-accent">{{ failure }}</p>
        <div class="modal-action">
          <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
          <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
        </div>
      </form>
      <div v-else class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Fermer</button>
      </div>
    </div>
  </ModalDialog>
</template>
