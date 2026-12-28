<script setup lang="ts">
/**
 * HelloAsso's return page (`/adherer/merci/?checkoutIntentId=…&code=…`). What the
 * URL says is not trusted: the API re-reads the checkout from HelloAsso.
 */
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { ApiError, apiSend } from "@shared/api/client";
import { logUnexpected } from "@shared/errors";

import { STATUS_TEXT, parseCheckoutReturn, type OwnMembership } from "../membership";

const route = useRoute();
const checkout = computed(() => parseCheckoutReturn(route.query));
const membership = ref<OwnMembership | null>(null);
const state = ref<"loading" | "ready" | "unknown" | "limited" | "failed">("loading");

async function confirm(): Promise<void> {
  const { intentId } = checkout.value;
  if (intentId === null) {
    state.value = "unknown";
    return;
  }
  state.value = "loading";
  try {
    membership.value = await apiSend("post", "/memberships/me/checkout/{intentId}/confirm/", { intentId });
    state.value = "ready";
  } catch (error) {
    logUnexpected("Checkout confirmation failed", error);
    if (error instanceof ApiError && error.status === 404) state.value = "unknown";
    else if (error instanceof ApiError && error.code === "RATE_LIMITED") state.value = "limited";
    else state.value = "failed";
  }
}
onMounted(confirm);
</script>

<template>
  <div class="max-w-xl mx-auto">
    <h1 class="text-center font-black text-2xl my-4">
      <i class="ph ph-hand-heart" aria-hidden="true"></i> Adhésion
    </h1>
    <div class="card bg-base-100">
      <div class="card-body space-y-3" aria-live="polite">
        <p v-if="state === 'loading'">Vérification du paiement auprès de HelloAsso…</p>
        <template v-else-if="state === 'ready' && membership">
          <p>{{ STATUS_TEXT[membership.status] }}</p>
          <p v-if="membership.status === 'pending' && checkout.refused">Le paiement a été refusé.</p>
          <p v-else-if="membership.status === 'pending'" class="text-sm text-base-content/70">
            La confirmation peut prendre quelques minutes : vous recevrez votre rôle sur Discord dès qu'elle arrive.
          </p>
        </template>
        <p v-else-if="state === 'unknown'">Ce paiement est introuvable.</p>
        <p v-else-if="state === 'limited'" role="alert">
          Trop de vérifications d'un coup : réessayez dans quelques minutes. Votre paiement sera de toute façon
          vérifié automatiquement.
        </p>
        <template v-else>
          <p role="alert">HelloAsso ne répond pas pour le moment : votre paiement sera vérifié automatiquement.</p>
          <button type="button" class="btn btn-sm w-fit" @click="confirm">Réessayer</button>
        </template>
        <RouterLink to="/adherer/" class="link">Revenir à l'adhésion</RouterLink>
      </div>
    </div>
  </div>
</template>
