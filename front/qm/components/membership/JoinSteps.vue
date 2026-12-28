<script setup lang="ts">
/**
 * Joining in five steps, before HelloAsso's payment page: what membership gives
 * (the tier's text), the conditions and the internal rules to accept, the payer's identity,
 * an optional donation, then a summary. Each step is its own form, so the browser
 * checks its fields; a refusal from the API sends the member back to the field's step.
 * `preview` (the admins' « Aperçu ») walks the same steps but never opens a checkout.
 */
import { computed, nextTick, ref, watch } from "vue";

import { apiPost } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";

import {
  DONATION_PRESETS,
  JOIN_STEPS,
  checkoutError,
  checkoutErrorStep,
  formatPrice,
  parseDonation,
  type MembershipOverview,
  type OwnMembership,
} from "../../membership";
import { LABEL } from "@shared/forms";

const props = defineProps<{
  season: number;
  tier: NonNullable<MembershipOverview["tier"]>;
  donationMaxCents: number;
  /** A pending membership's identity, to prefill the form. */
  previous: OwnMembership | null;
  /** An admin's preview: the last step says so instead of paying. */
  preview?: boolean;
}>();

const LAST = JOIN_STEPS.length - 1;

const step = ref(0);
const heading = ref<HTMLElement | null>(null);
const identity = ref({
  first_name: props.previous?.first_name ?? "",
  last_name: props.previous?.last_name ?? "",
  email: props.previous?.email ?? "",
});
const acceptsRules = ref(false);
/** A preset in cents, or "other" with the amount typed in `otherDonation`. */
const donationChoice = ref<number | "other">(0);
const otherDonation = ref("");

const donationCents = computed(() =>
  donationChoice.value === "other"
    ? parseDonation(otherDonation.value, props.donationMaxCents)
    : donationChoice.value,
);
const total = computed(() => props.tier.price_cents + (donationCents.value ?? 0));

async function goTo(index: number): Promise<void> {
  step.value = index;
  await nextTick();
  heading.value?.focus();
}

const donationError = ref<string | null>(null);
function advance(): void {
  if (step.value === 3 && donationCents.value === null) {
    donationError.value = `Indiquez un montant entre 0 et ${formatPrice(props.donationMaxCents)}.`;
    return;
  }
  donationError.value = null;
  void goTo(step.value + 1);
}

watch(donationChoice, () => (donationError.value = null));

const { busy, run } = useAction();
const error = ref<string | null>(null);
const previewDone = ref(false);
async function pay(): Promise<void> {
  if (props.preview) {
    previewDone.value = true;
    return;
  }
  await run(
    async () => {
      error.value = null;
      const { redirect_url } = await apiPost("/memberships/me/checkout/", {}, {
        ...identity.value,
        accepts_rules: acceptsRules.value,
        donation_cents: donationCents.value ?? 0,
      });
      window.location.assign(redirect_url);
    },
    async (failure) => {
      error.value = checkoutError(failure);
      const back = checkoutErrorStep(failure);
      if (back !== null) await goTo(back);
    },
  );
}

const endsOn = computed(() => `31 décembre ${props.season}`);
</script>

<template>
  <div class="space-y-4">
    <ol class="steps steps-horizontal w-full text-xs" aria-label="Étapes de l'adhésion">
      <li
        v-for="(label, index) in JOIN_STEPS"
        :key="label"
        class="step"
        :class="{ 'step-primary': index <= step }"
        :aria-current="index === step ? 'step' : undefined"
      >
        {{ label }}<span v-if="index < step" class="sr-only"> (fait)</span>
      </li>
    </ol>

    <div v-if="error" role="alert" class="alert alert-error text-sm">
      <i class="ph ph-x-circle" aria-hidden="true"></i><span>{{ error }}</span>
    </div>
    <div v-if="previewDone" role="status" class="alert alert-info text-sm">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Aperçu : ici, le membre part payer sur HelloAsso. Rien n'a été envoyé.</span>
    </div>

    <form
      class="space-y-3"
      aria-labelledby="join-step-heading"
      @submit.prevent="step === LAST ? pay() : advance()"
    >
      <h2 id="join-step-heading" ref="heading" tabindex="-1" class="font-bold text-lg outline-none">
        <span class="sr-only">Étape {{ step + 1 }} sur {{ JOIN_STEPS.length }} : </span>
        <template v-if="step === 0">Ce que donne l'adhésion</template>
        <template v-else-if="step === 1">Les conditions</template>
        <template v-else-if="step === 2">Vos coordonnées</template>
        <template v-else-if="step === 3">Un don pour le club ?</template>
        <template v-else>Récapitulatif</template>
      </h2>

      <template v-if="step === 0">
        <!-- Sanitized server-side (core/web/markdown.py). -->
        <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
        <div v-if="tier.description_html" class="prose prose-sm max-w-none" v-html="tier.description_html"></div>
        <!-- eslint-enable vue/no-v-html -->
        <p v-else>Adhérer, c'est soutenir le club et participer à sa vie associative.</p>
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt class="text-base-content/70">Saison</dt>
          <dd>{{ season }}, jusqu'au {{ endsOn }}</dd>
          <dt class="text-base-content/70">Cotisation</dt>
          <dd class="font-semibold">{{ formatPrice(tier.price_cents) }}</dd>
          <dt class="text-base-content/70">Sur Discord</dt>
          <dd>le rôle « Adhérent·es {{ season }} », dès le paiement confirmé</dd>
        </dl>
      </template>

      <template v-else-if="step === 1">
        <ul class="space-y-1 text-sm">
          <li><i class="ph ph-check-circle text-success-accent" aria-hidden="true"></i> Vous avez déjà joué sur notre serveur.</li>
          <li><i class="ph ph-check-circle text-success-accent" aria-hidden="true"></i> Aucun avertissement récent de la modération.</li>
        </ul>
        <label class="flex items-start gap-2 cursor-pointer">
          <input v-model="acceptsRules" type="checkbox" class="checkbox checkbox-primary mt-0.5" required />
          <span>
            J'ai lu et j'accepte
            <a v-if="tier.rules_url" :href="tier.rules_url" target="_blank" rel="noopener" class="link">
              le règlement intérieur<span class="sr-only"> (sur Discord, nouvel onglet)</span></a>
            <template v-else>le règlement intérieur</template>
            du club.
          </span>
        </label>
      </template>

      <template v-else-if="step === 2">
        <p class="text-sm text-base-content/70">
          Elles figurent sur votre reçu HelloAsso et au registre des adhérent·es du club. Elles ne sont pas
          affichées sur QuestMaster.
        </p>
        <div class="flex flex-col gap-1">
          <label for="first_name" :class="LABEL">Prénom</label>
          <input id="first_name" v-model="identity.first_name" type="text" class="input input-bordered w-full" autocomplete="given-name" required maxlength="128" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="last_name" :class="LABEL">Nom</label>
          <input id="last_name" v-model="identity.last_name" type="text" class="input input-bordered w-full" autocomplete="family-name" required maxlength="128" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="email" :class="LABEL">Adresse e-mail</label>
          <input id="email" v-model="identity.email" type="email" class="input input-bordered w-full" autocomplete="email" required maxlength="254" />
        </div>
      </template>

      <template v-else-if="step === 3">
        <p class="text-sm text-base-content/70">
          Facultatif : il s'ajoute à la cotisation, dans le même paiement, et aide le club à financer ses activités.
        </p>
        <fieldset class="space-y-2">
          <legend :class="LABEL">Montant du don</legend>
          <div class="flex flex-wrap gap-2">
            <label v-for="preset in DONATION_PRESETS" :key="preset" class="flex items-center gap-1.5 cursor-pointer">
              <input v-model="donationChoice" type="radio" name="donation" class="radio radio-primary radio-sm" :value="preset" />
              {{ preset ? formatPrice(preset) : "Pas de don" }}
            </label>
            <label class="flex items-center gap-1.5 cursor-pointer">
              <input v-model="donationChoice" type="radio" name="donation" class="radio radio-primary radio-sm" value="other" />
              Autre montant
            </label>
          </div>
          <div v-if="donationChoice === 'other'" class="flex flex-col gap-1">
            <label for="donation_other" :class="LABEL">Montant (en euros)</label>
            <input
              id="donation_other"
              v-model="otherDonation"
              type="text"
              inputmode="decimal"
              class="input input-bordered w-40"
              :aria-invalid="donationError ? 'true' : undefined"
              aria-describedby="donation_error"
            />
          </div>
          <p v-if="donationError" id="donation_error" role="alert" class="text-sm text-error-accent">{{ donationError }}</p>
        </fieldset>
      </template>

      <template v-else>
        <dl class="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
          <dt>{{ tier.label }} {{ season }}</dt>
          <dd class="text-right">{{ formatPrice(tier.price_cents) }}</dd>
          <template v-if="donationCents">
            <dt>Don au club</dt>
            <dd class="text-right">{{ formatPrice(donationCents) }}</dd>
          </template>
          <dt class="font-bold border-t border-base-300 pt-1">Total</dt>
          <dd class="font-bold text-right border-t border-base-300 pt-1">{{ formatPrice(total) }}</dd>
        </dl>
        <p class="text-sm">
          Au nom de {{ identity.first_name }} {{ identity.last_name }} ({{ identity.email }}).
        </p>
        <p class="text-sm text-base-content/70">
          Le paiement se fait sur HelloAsso, qui vous proposera aussi une contribution facultative à son propre
          fonctionnement : elle ne va pas au club. Votre adhésion est confirmée dès le paiement reçu.
        </p>
      </template>

      <div class="flex justify-between gap-2 pt-2">
        <button v-if="step > 0" type="button" class="btn btn-ghost gap-1" @click="goTo(step - 1)">
          <i class="ph ph-arrow-left" aria-hidden="true"></i> Précédent
        </button>
        <span v-else></span>
        <button v-if="step < LAST" type="submit" class="btn btn-primary gap-1">
          Continuer <i class="ph ph-arrow-right" aria-hidden="true"></i>
        </button>
        <button v-else type="submit" class="btn btn-primary gap-1" :disabled="busy">
          <i class="ph ph-credit-card" aria-hidden="true"></i> Payer {{ formatPrice(total) }} sur HelloAsso
        </button>
      </div>
    </form>
  </div>
</template>
