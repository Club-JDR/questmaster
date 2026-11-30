<script setup lang="ts">
/**
 * A profile's kudos. They are private: the other members only see how many.
 * On one's own profile, two lists (`?liste=`): the kudos received, to report
 * one, and the ones sent, to rewrite or withdraw them. A moderator
 * (`moderation.manage`) reads a member's received kudos, to delete one.
 */
import { computed, ref } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { KUDOS_SORTS, type KudosSort, type KudosTab, kudosTabFrom } from "../../members";
import KudosList from "./KudosList.vue";

const props = defineProps<{
  memberId: string;
  name: string;
  count: number;
  own: boolean;
  canModerate: boolean;
  revision: number;
}>();
const emit = defineEmits<{ changed: [message: string] }>();

const route = useRoute();
const tab = computed(() => kudosTabFrom(route.query));
const TABS: { id: KudosTab; label: string }[] = [
  { id: "recus", label: "Reçus" },
  { id: "envoyes", label: "Envoyés" },
];
function tabLink(id: KudosTab) {
  const { liste: _dropped, ...rest } = route.query;
  return { query: id === "recus" ? rest : { ...rest, liste: id } };
}

const sort = ref<KudosSort>("date");
const listed = computed(() => props.own || props.canModerate);
const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;
</script>

<template>
  <section id="remerciements" class="card bg-base-100" aria-labelledby="profile-kudos">
    <div class="card-body p-4 sm:p-6">
      <div class="flex flex-wrap items-baseline gap-3">
        <h2 id="profile-kudos" class="card-title text-xl font-black">
          <i class="ph ph-thumbs-up text-primary" aria-hidden="true"></i> Remerciements
        </h2>
        <p class="text-sm text-base-content/70">{{ plural(count, "pouce") }} reçu{{ count > 1 ? "s" : "" }}</p>
      </div>
      <p class="text-sm text-base-content/70">
        <template v-if="own">
          Vos remerciements sont privés : les autres membres ne voient que leur nombre. Un message modifié
          ou retiré reste conservé pour la modération.
        </template>
        <template v-else-if="canModerate">
          Remerciements privés de {{ name }}, affichés pour la modération.
        </template>
        <template v-else>Les remerciements sont privés : seul·e {{ name }} peut les lire.</template>
      </p>

      <template v-if="listed">
        <div class="flex flex-wrap items-center justify-between gap-3 mt-2">
          <nav v-if="own" aria-label="Remerciements reçus ou envoyés" class="tabs tabs-box">
            <RouterLink
              v-for="item in TABS"
              :key="item.id"
              :to="tabLink(item.id)"
              replace
              class="tab"
              :class="{ 'tab-active': tab === item.id }"
              :aria-current="tab === item.id ? 'page' : undefined"
            >
              {{ item.label }}
            </RouterLink>
          </nav>
          <label class="flex items-center gap-2 text-sm">
            Trier
            <select v-model="sort" class="select select-sm select-bordered w-auto">
              <option v-for="option in KUDOS_SORTS" :key="option.id" :value="option.id">{{ option.label }}</option>
            </select>
          </label>
        </div>
        <KudosList
          :mode="own && tab === 'envoyes' ? 'sent' : 'received'"
          :member-id="memberId"
          :name="name"
          :sort="sort"
          :own="own"
          :can-moderate="canModerate"
          :revision="revision"
          @changed="(message) => emit('changed', message)"
        />
      </template>
    </div>
  </section>
</template>
