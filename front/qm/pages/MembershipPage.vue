<script setup lang="ts">
/**
 * Join the club (`/adherer/`): an active membership, closed joining or what bars
 * the member; else the joining steps (JoinSteps) that end on HelloAsso's payment
 * page. `?erreur=1` is HelloAsso's return after a technical failure.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { useResource } from "@shared/composables/useResource";

import JoinSteps from "../components/membership/JoinSteps.vue";
import { REASON_TEXT, STATUS_TEXT } from "../membership";

const route = useRoute();
const overview = useResource(() => apiGet("/memberships/me/", {}));

const active = computed(() => overview.data.value?.membership?.status === "active");
const expiresOn = computed(() => {
  const iso = overview.data.value?.membership?.expires_on;
  return iso ? new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { dateStyle: "long" }) : null;
});
const failedReturn = computed(() => route.query.erreur === "1");
</script>

<template>
  <div class="max-w-xl mx-auto">
    <h1 class="text-center font-black text-2xl my-4">
      <i class="ph ph-hand-heart" aria-hidden="true"></i> Adhérer au club
    </h1>
    <LoadStatus :state="overview.state.value" :retry="overview.load" failed="Impossible de charger votre adhésion.">
      <template v-if="!overview.data.value" #skeleton>
        <SkeletonForm :fields="['input', 'input', 'input']" />
      </template>
    </LoadStatus>

    <div v-if="overview.data.value" class="card bg-base-100">
      <div class="card-body space-y-3">
        <div v-if="failedReturn && !active" role="alert" class="alert alert-warning text-sm">
          Le paiement n'a pas abouti. Vous pouvez réessayer.
        </div>

        <template v-if="active">
          <p>{{ STATUS_TEXT.active }}</p>
          <p v-if="expiresOn" class="text-sm text-base-content/70">Valable jusqu'au {{ expiresOn }}.</p>
        </template>

        <p v-else-if="!overview.data.value.tier">Les adhésions ne sont pas ouvertes en ce moment.</p>

        <template v-else-if="overview.data.value.reasons.length">
          <p v-for="reason in overview.data.value.reasons" :key="reason" class="alert alert-info text-sm">
            {{ REASON_TEXT[reason] }}
          </p>
        </template>

        <JoinSteps
          v-else
          :season="overview.data.value.season"
          :tier="overview.data.value.tier"
          :donation-max-cents="overview.data.value.donation_max_cents"
          :previous="overview.data.value.membership"
        />
      </div>
    </div>
  </div>
</template>
