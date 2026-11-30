<script setup lang="ts">
/**
 * The admins' hand on a membership (`membership.manage`): record one paid outside
 * HelloAsso (`membership` null), active at once, or correct one (identity, status).
 * The season's role follows the status on Discord. `saved` gives the page what to announce.
 */
import { computed, nextTick, ref, watch } from "vue";

import { apiSend, type Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useAction } from "@shared/composables/useAction";

import { adminError } from "../../admin/lists";
import { PAYMENT_METHOD_LABELS, STATUS_LABELS, parseAmount } from "../../membership";

type Membership = Schemas["AdminMembership"];
type Method = Schemas["ManualMembershipWrite"]["method"];

const props = defineProps<{
  /** The membership to correct, or null to record a new one. */
  membership: Membership | null;
  /** The seasons with a tier (a manual entry needs one, open or closed). */
  seasons: number[];
  /** The season preselected for a new entry. */
  season: number;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [message: string] }>();

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const METHODS: Method[] = ["cheque", "cash", "transfer"];
const ADMIN_STATUSES = ["active", "expired", "cancelled", "refunded"] as const;
const ERRORS: Record<string, string> = {
  season: "Cette saison n'a pas de formule : ouvrez-la d'abord (elle peut rester fermée).",
  user_id: "Ce compte est inconnu, ou a déjà une adhésion cette saison : modifiez-la plutôt.",
  first_name: "Indiquez le prénom.",
  last_name: "Indiquez le nom.",
  email: "Indiquez une adresse e-mail valide.",
  amount_cents: "Le montant payé est invalide.",
  donation_cents: "Le don fait partie du montant payé : il ne peut pas le dépasser.",
  method: "Choisissez un moyen de paiement.",
  status: "Ce statut ne peut pas être choisi.",
};

const adding = computed(() => props.membership === null);
const form = ref({ season: props.season, first_name: "", last_name: "", email: "", amount: "", donation: "", method: "cheque" as Method, status: "active" as Membership["status"] });
const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);
const error = ref<string | null>(null);
const { busy, run } = useAction();

/** The statuses offered: an admin's, plus a pending one's own (left as it is). */
const statuses = computed(() => {
  const current = props.membership?.status;
  return current && !(ADMIN_STATUSES as readonly string[]).includes(current) ? [current, ...ADMIN_STATUSES] : [...ADMIN_STATUSES];
});

watch(open, async (isOpen) => {
  if (!isOpen) return;
  const membership = props.membership;
  error.value = null;
  form.value = {
    season: props.seasons.includes(props.season) ? props.season : (props.seasons[0] ?? props.season),
    first_name: membership?.first_name ?? "",
    last_name: membership?.last_name ?? "",
    email: membership?.email ?? "",
    amount: "",
    donation: "",
    method: "cheque",
    status: membership?.status ?? "active",
  };
  typeahead.value?.clear();
  await nextTick();
  document.getElementById(membership ? "member_first_name" : "member_season")?.focus();
});

async function save(): Promise<void> {
  error.value = null;
  if (props.membership) {
    await send(() => update(props.membership!));
    return;
  }
  const amount = parseAmount(form.value.amount);
  const donation = parseAmount(form.value.donation);
  if (amount === null || donation === null) {
    error.value = "Indiquez les montants en euros, par exemple 15 ou 15,50.";
    return;
  }
  const userId = typeahead.value?.isEmpty() ? null : typeahead.value?.resolve();
  if (userId === undefined) return; // the typeahead says what is wrong
  await send(() => add(amount, donation, userId));
}

async function add(amount: number, donation: number, userId: string | null): Promise<string> {
  const { season, first_name, last_name, email, method } = form.value;
  await apiSend("post", "/memberships/", {}, { season, user_id: userId, first_name, last_name, email, amount_cents: amount, donation_cents: donation, method });
  return `Adhésion ${season} de ${first_name} ${last_name} enregistrée${userId ? " : le rôle Discord suit" : ""}.`;
}

async function update(membership: Membership): Promise<string> {
  const { first_name, last_name, email, status } = form.value;
  // A pending membership's status is left as it is: only an admin's statuses are sent.
  const changed = status !== membership.status && status !== "pending" ? { status } : {};
  await apiSend("patch", "/memberships/{membershipId}/", { membershipId: membership.id }, { first_name, last_name, email, ...changed });
  return `Adhésion de ${first_name} ${last_name} modifiée.`;
}

async function send(action: () => Promise<string>): Promise<void> {
  await run(
    async () => {
      emit("saved", await action());
      open.value = false;
    },
    (failure) => {
      error.value = adminError(failure, ERRORS, "L'adhésion n'a pas pu être enregistrée.");
    },
  );
}
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="adding ? 'Ajouter un·e adhérent·e' : `Modifier l'adhésion ${membership!.season}`"
    :icon="adding ? 'ph-user-plus' : 'ph-pencil-simple'"
  >
    <form class="space-y-3" @submit.prevent="save">
      <p v-if="adding" class="text-sm text-base-content/70">
        Une adhésion payée hors HelloAsso (espèces, chèque, virement), active dès l'enregistrement.
      </p>
      <p v-if="error" role="alert" class="alert alert-error text-sm">{{ error }}</p>

      <template v-if="adding">
        <div class="flex flex-wrap gap-3">
          <div class="flex flex-col gap-1">
            <label for="member_season" :class="LABEL">Saison</label>
            <select id="member_season" v-model.number="form.season" class="select select-bordered w-28">
              <option v-for="year in seasons" :key="year" :value="year">{{ year }}</option>
            </select>
          </div>
          <div class="flex flex-col gap-1 flex-1 min-w-48">
            <span :class="LABEL" aria-hidden="true">Membre Discord (facultatif)</span>
            <UserTypeahead ref="typeahead" input-id="member_user" label="Membre Discord (facultatif)" placeholder="Nom ou ID Discord" />
          </div>
        </div>
      </template>

      <div class="flex flex-col gap-1">
        <label for="member_first_name" :class="LABEL">Prénom</label>
        <input id="member_first_name" v-model="form.first_name" type="text" class="input input-bordered w-full" maxlength="128" required />
      </div>
      <div class="flex flex-col gap-1">
        <label for="member_last_name" :class="LABEL">Nom</label>
        <input id="member_last_name" v-model="form.last_name" type="text" class="input input-bordered w-full" maxlength="128" required />
      </div>
      <div class="flex flex-col gap-1">
        <label for="member_email" :class="LABEL">Adresse e-mail</label>
        <input id="member_email" v-model="form.email" type="email" class="input input-bordered w-full" maxlength="254" required />
      </div>

      <div v-if="adding" class="flex flex-wrap gap-3">
        <div class="flex flex-col gap-1">
          <label for="member_amount" :class="LABEL">Montant payé (€)</label>
          <input id="member_amount" v-model="form.amount" type="text" inputmode="decimal" class="input input-bordered w-28 font-mono" required aria-describedby="member_amount_help" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="member_donation" :class="LABEL">Dont don (€)</label>
          <input id="member_donation" v-model="form.donation" type="text" inputmode="decimal" class="input input-bordered w-28 font-mono" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="member_method" :class="LABEL">Moyen de paiement</label>
          <select id="member_method" v-model="form.method" class="select select-bordered">
            <option v-for="method in METHODS" :key="method" :value="method">{{ PAYMENT_METHOD_LABELS[method] }}</option>
          </select>
        </div>
        <p id="member_amount_help" class="basis-full text-xs text-base-content/70">
          Le don éventuel compris ; 0 pour une adhésion offerte.
        </p>
      </div>
      <div v-else class="flex flex-col gap-1">
        <label for="member_status" :class="LABEL">Statut</label>
        <select id="member_status" v-model="form.status" class="select select-bordered w-48" aria-describedby="member_status_help">
          <option v-for="status in statuses" :key="status" :value="status" :disabled="status === 'pending'">{{ STATUS_LABELS[status] }}</option>
        </select>
        <p id="member_status_help" class="text-xs text-base-content/70">
          Active : le rôle Discord de la saison est donné. Sinon, il est retiré.
        </p>
      </div>

      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
      </div>
    </form>
  </ModalDialog>
</template>
