<script setup lang="ts">
/**
 * A member's age bracket on their admin page (`member.welcome`): 15-17 or 18 and
 * over, as `/accueillir` records it, saved apart from the rest of the form.
 */
import { ref, watch } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { formatDate } from "@shared/format";

import { AGE_LABELS, STAFF_CHOICES, ageError, staffBracket, type StaffBracket } from "../../ageBracket";

const props = defineProps<{ userId: string }>();

const page = useResource(() => apiGet("/users/{userId}/age-bracket/", { userId: props.userId }));
const choice = ref<StaffBracket | "">("");
watch(page.data, (saved) => (choice.value = staffBracket(saved?.bracket ?? null) ?? ""), { immediate: true });

const { busy, run } = useAction();
const status = ref<{ ok: boolean; message: string } | null>(null);

async function save(): Promise<void> {
  const bracket = choice.value;
  if (!bracket) return;
  status.value = null;
  await run(
    async () => {
      page.data.value = await apiSend("put", "/users/{userId}/age-bracket/", { userId: props.userId }, { bracket });
      status.value = { ok: true, message: "Tranche d'âge enregistrée." };
    },
    (failure) => {
      status.value = { ok: false, message: ageError(failure) };
    },
  );
}
</script>

<template>
  <section class="card bg-base-100 max-w-xl mt-4" aria-labelledby="member-age-title">
    <div class="card-body space-y-3">
      <div>
        <h2 id="member-age-title" class="font-bold">Tranche d'âge</h2>
        <p class="text-sm text-base-content/70">
          Passer à 15-17 ans ouvre le « téléphone rouge » au membre sur Discord, passer à 18 ans et plus le ferme.
          Enregistrer la même tranche la confirme pour un an.
        </p>
      </div>
      <LoadStatus
        :state="page.state.value" :retry="page.load"
        loading="Chargement de la tranche d'âge…"
        failed="Impossible de charger la tranche d'âge."
      >
        <template v-if="!page.data.value" #skeleton><SkeletonField /></template>
      </LoadStatus>
      <form v-if="page.data.value" class="flex flex-wrap items-end gap-2" @submit.prevent="save">
        <div class="flex-1 min-w-48">
          <label for="member_age" class="text-sm font-semibold text-base-content/70 mb-0.5 block">Tranche</label>
          <select id="member_age" v-model="choice" class="select select-bordered w-full" required>
            <option value="" disabled>Non renseignée</option>
            <option v-for="key in STAFF_CHOICES" :key="key" :value="key">{{ AGE_LABELS[key] }}</option>
          </select>
        </div>
        <button type="submit" class="btn btn-primary" :disabled="busy || !choice">Enregistrer la tranche</button>
      </form>
      <p v-if="page.data.value?.set_at" class="text-xs text-base-content/70">
        Renseignée ou confirmée le {{ formatDate(page.data.value.set_at, "long") }}.
      </p>
      <p aria-live="polite" class="text-sm empty:hidden" :class="status?.ok ? 'text-success-accent' : 'text-error-accent'">{{ status?.message }}</p>
    </div>
  </section>
</template>
