<script setup lang="ts">
/**
 * While an admin views the site as a member (view-as): who they are seen as,
 * that their actions are logged under their own identity, and the way back.
 */
import { computed, ref } from "vue";

import { stopViewing, useSession } from "@shared/composables/useSession";

import { mayLeave } from "../unsaved";

const { session } = useSession();
const impersonator = computed(() => session.user?.impersonator ?? null);
const busy = ref(false);
const failed = ref(false);

async function stop(): Promise<void> {
  if (busy.value || !(await mayLeave())) return;
  busy.value = true;
  failed.value = false;
  try {
    await stopViewing();
  } catch {
    failed.value = true;
    busy.value = false;
  }
}
</script>

<template>
  <div
    v-if="session.user && impersonator"
    role="region"
    aria-label="Incarnation"
    class="alert alert-warning rounded-none justify-center gap-3 flex-wrap"
  >
    <i class="ph ph-eye text-lg" aria-hidden="true"></i>
    <span>
      Vous incarnez <strong>{{ session.user.name }}</strong> — les actions effectuées sont journalisées sous votre
      identité réelle ({{ impersonator.name }}).
    </span>
    <button type="button" class="btn btn-sm btn-outline" :disabled="busy" @click="stop">Revenir à mon compte</button>
    <span v-if="failed" role="alert">Impossible de revenir à votre compte : reconnectez-vous.</span>
  </div>
</template>
