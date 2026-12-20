<script setup lang="ts">
/** « Mes annonces par défaut » on a GM's own profile: loads what the form needs. */
import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useResource } from "@shared/composables/useResource";

import GameDefaultsForm from "./GameDefaultsForm.vue";

/** A field label's line in the skeleton (the form's label: text-sm, mb-0.5). */
const SKELETON_LABEL = "block text-sm mb-0.5";

const page = useResource(async () => {
  const [gm, systems, vtts] = await Promise.all([
    apiGet("/users/me/preferences/"),
    apiGet("/systems/"),
    apiGet("/vtts/"),
  ]);
  return { gameDefaults: gm.game_defaults, systems, vtts };
});
</script>

<template>
  <div>
    <LoadStatus
      :state="page.state.value" :retry="page.load"
      loading="Chargement de vos annonces par défaut…"
      failed="Impossible de charger vos annonces par défaut."
    >
      <!-- GameDefaultsForm's blocks: the intro, the fields' card, the two Markdown editors. -->
      <template v-if="!page.data.value" #skeleton>
        <div class="space-y-4">
          <p class="text-sm">
            <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
            <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
            <span class="skeleton inline-block align-middle h-4 w-1/4"></span>
          </p>
          <div class="card bg-base-100">
            <div class="card-body p-4 space-y-3">
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <SkeletonField v-for="index in 3" :key="index" />
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <SkeletonField v-for="index in 2" :key="index" />
                <SkeletonField shape="toggle" class="self-end pb-2" />
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <SkeletonField v-for="index in 2" :key="index" />
              </div>
              <div>
                <span :class="SKELETON_LABEL"><span class="skeleton inline-block align-middle h-4 w-20"></span></span>
                <div class="flex flex-wrap gap-4 text-sm">
                  <span v-for="index in 4" :key="index" class="flex items-center gap-2">
                    <span class="skeleton h-5 w-9 rounded-full"></span>
                    <span class="skeleton inline-block align-middle h-4 w-20"></span>
                  </span>
                </div>
              </div>
            </div>
          </div>
          <div class="card bg-base-100">
            <div class="card-body p-4 space-y-3">
              <SkeletonField v-for="index in 2" :key="index" shape="editor" />
            </div>
          </div>
          <div></div>
          <div class="skeleton h-10 w-full"></div>
        </div>
      </template>
    </LoadStatus>
    <GameDefaultsForm
      v-if="page.data.value?.gameDefaults"
      :saved="page.data.value.gameDefaults"
      :systems="page.data.value.systems"
      :vtts="page.data.value.vtts"
    />
  </div>
</template>
