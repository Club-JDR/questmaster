<script setup lang="ts">
/**
 * A profile's header: avatar, name, roles, since when, a few all-time figures
 * (DaisyUI `stats`), and what the viewer may do: change what
 * they say of themselves on their own profile, leave (or change) a thumbs-up on a table-mate's.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import { formatDate } from "@shared/format";

import { AGE_LABELS } from "../../ageBracket";
import { EXPERIENCE_LEVELS, GENDER_LABELS } from "../../profileFacts";

type Profile = Schemas["MemberProfile"];

const props = defineProps<{ profile: Profile; own: boolean; busy: boolean }>();
const emit = defineEmits<{
  give: [];
  edit: [kudos: Schemas["Kudos"]];
  withdraw: [kudos: Schemas["Kudos"]];
  editFacts: [];
}>();

const since = computed(() => (props.profile.since ? formatDate(props.profile.since, "monthYear") : null));
/** What the member says of themselves, as far as the viewer may read it. */
const facts = computed(() => {
  const { age, facts: said } = props.profile;
  return [
    { icon: "ph-cake", label: age?.bracket && AGE_LABELS[age.bracket], shown: Boolean(age?.shown) },
    { icon: "ph-user", label: said.gender && GENDER_LABELS[said.gender], shown: said.gender_shown },
    {
      icon: "ph-star",
      label: said.experience && `JDR : ${EXPERIENCE_LEVELS[said.experience]}`,
      shown: said.experience_shown,
    },
  ].filter((fact) => fact.label);
});
const currentGames = computed(() => props.profile.games.player.length + props.profile.games.gm.length);
const tiles = computed(() => [
  { icon: "ph-dice-five", value: currentGames.value, label: "Annonces en cours" },
  { icon: "ph-trophy", value: props.profile.stats.badges, label: "Badges" },
  { icon: "ph-thumbs-up", value: props.profile.kudos.count, label: "Pouces reçus" },
]);
const together = computed(() => props.profile.together);
/** The shared games not thanked for yet. */
const toThank = computed(() => {
  const given = new Set(together.value?.given.map((k) => k.game?.id));
  return (together.value?.shared_games ?? []).filter((game) => !given.has(game.id));
});
const canGive = computed(() => !props.own && !props.profile.former && toThank.value.length > 0);
const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-name">
    <div class="card-body p-4 sm:p-6 gap-4">
      <div class="flex flex-wrap items-center gap-4 sm:gap-6">
        <div class="avatar">
          <div class="w-20 sm:w-24 rounded-full ring ring-primary ring-offset-base-100 ring-offset-2">
            <img :src="profile.user.avatar" alt="" />
          </div>
        </div>
        <div class="flex-[999_1_16rem] min-w-0 space-y-2">
          <p v-if="own" class="text-sm text-base-content/70">Mon profil · tel que les membres le voient</p>
          <h1 id="profile-name" class="text-3xl sm:text-4xl font-black break-words">{{ profile.user.name }}</h1>
          <ul class="flex flex-wrap gap-2" aria-label="Rôles">
            <li v-if="profile.user.is_gm" class="badge color-campaign gap-1">
              <i class="ph ph-crown" aria-hidden="true"></i> MJ
            </li>
            <li class="badge color-oneshot gap-1">
              <i class="ph ph-user" aria-hidden="true"></i> Joueur·euse
            </li>
            <li v-if="since" class="badge badge-ghost">Membre depuis {{ since }}</li>
            <li v-for="fact in facts" :key="fact.icon" class="badge badge-ghost gap-1">
              <i class="ph" :class="fact.shown ? fact.icon : 'ph-lock-simple'" aria-hidden="true"></i>
              {{ fact.label }}<span v-if="!fact.shown">(non affiché aux membres)</span>
            </li>
            <li v-if="profile.former" class="badge badge-neutral">Ancien membre</li>
          </ul>
          <button data-tour="profile-facts" v-if="own" type="button" class="btn btn-sm" aria-haspopup="dialog" @click="emit('editFacts')">
            <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier mes infos
          </button>
          <p v-if="together && together.games" class="text-sm text-base-content/70">
            Vous avez joué ensemble : {{ plural(together.games, "annonce") }},
            {{ plural(together.sessions, "session") }}.
          </p>
        </div>
        <ul class="stats bg-base-200 flex-[1_1_auto] max-w-full">
          <li v-for="tile in tiles" :key="tile.icon" class="stat stat-stacked px-4 py-3">
            <div class="stat-figure">
              <i class="ph text-lg stat-icon" :class="tile.icon" aria-hidden="true"></i>
            </div>
            <p class="stat-value text-primary text-2xl">{{ tile.value }}</p>
            <p class="stat-title text-base-content/70">{{ tile.label }}</p>
          </li>
        </ul>
      </div>

      <div v-if="!own && together" class="flex flex-wrap items-center justify-end gap-2">
        <template v-if="together">
          <template v-for="kudos in together.given" :key="kudos.id">
            <span class="badge badge-outline border-oneshot text-oneshot-accent gap-1 h-auto py-1">
              <i class="ph ph-check" aria-hidden="true"></i> Pouce laissé pour
              {{ kudos.game?.name ?? "une partie supprimée" }}
            </span>
            <button
              type="button"
              class="btn btn-sm btn-ghost"
              :aria-label="`Modifier le pouce laissé pour ${kudos.game?.name ?? 'une partie supprimée'}`"
              :disabled="busy"
              aria-haspopup="dialog"
              @click="emit('edit', kudos)"
            >
              Modifier
            </button>
            <button
              type="button"
              class="btn btn-sm btn-ghost"
              :aria-label="`Retirer le pouce laissé pour ${kudos.game?.name ?? 'une partie supprimée'}`"
              :disabled="busy"
              @click="emit('withdraw', kudos)"
            >
              Retirer
            </button>
          </template>
          <button
            v-if="canGive"
            type="button"
            class="btn btn-primary btn-sm"
            aria-haspopup="dialog"
            :disabled="busy"
            @click="emit('give')"
          >
            <i class="ph ph-thumbs-up" aria-hidden="true"></i> Laisser un pouce
          </button>
          <p v-else-if="!together.shared_games.length && !profile.former" class="text-sm text-base-content/70">
            Vous pourrez laisser un pouce à {{ profile.user.name }} après une session ensemble.
          </p>
        </template>
      </div>
    </div>
  </section>
</template>
