<script setup lang="ts">
/**
 * One's play wishes being edited, in place on one's own profile: loads what the
 * form needs, the saved values first.
 */
import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useResource } from "@shared/composables/useResource";

import PlayerPreferencesForm from "./PlayerPreferencesForm.vue";

const emit = defineEmits<{ saved: [message: string]; cancel: [] }>();

const page = useResource(async () => {
  const [saved, systems, vtts] = await Promise.all([
    apiGet("/users/me/player-preferences/"),
    apiGet("/systems/"),
    apiGet("/vtts/"),
  ]);
  return { saved, systems, vtts };
});
</script>

<template>
  <div>
    <LoadStatus
      :state="page.state.value" :retry="page.load"
      loading="Chargement de vos envies de jeu…"
      failed="Impossible de charger vos envies de jeu."
    >
      <template v-if="!page.data.value" #skeleton>
        <div class="space-y-4">
          <SkeletonField v-for="index in 4" :key="index" />
        </div>
      </template>
    </LoadStatus>
    <PlayerPreferencesForm
      v-if="page.data.value"
      v-bind="page.data.value"
      @saved="emit('saved', $event)"
      @cancel="emit('cancel')"
    />
    <button v-else type="button" class="btn btn-ghost mt-4" @click="emit('cancel')">Annuler</button>
  </div>
</template>
