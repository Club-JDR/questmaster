<script setup lang="ts">
/**
 * Edit a decision (any admin). Open: its subject, detail, link and end, no
 * reason asked; « Réinitialiser les votes », in a warning shown once someone
 * voted, clears them and asks the admins to vote again. Closed: its votes alone
 * (change, remove, add an admin's), saying why; it is counted again with its
 * own rules, and a changed outcome is announced on Discord.
 * The page saves; the dialog stays open with `error` when it is refused.
 */
import { computed, reactive, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { toParisInput } from "@shared/format";

import {
  CHOICE_LABELS,
  CHOICES,
  type Choice,
  type Decision,
  type DecisionChange,
  DETAIL_MAX,
  editBody,
  type EditForm,
  FORMER,
  knownVotes,
  LINK_MAX,
  REASON_MAX,
  SUBJECT_MAX,
} from "../../admin/decisions";

const props = defineProps<{ decision: Decision | null; admins: Schemas["PublicUser"][]; busy: boolean; error: string }>();
const emit = defineEmits<{ save: [change: DecisionChange] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const form = reactive<EditForm>({
  reason: "",
  subject: "",
  detail: "",
  link: "",
  endsAt: "",
  votes: {},
  resetVotes: false,
});
const firstEnd = ref("");
const notice = ref("");
const adding = ref("");
const addingChoice = ref<Choice>("for");

watch(open, (shown) => {
  const decision = props.decision;
  if (!shown || !decision) return;
  firstEnd.value = toParisInput(decision.ends_at);
  Object.assign(form, {
    reason: "",
    subject: decision.subject,
    detail: decision.detail,
    link: decision.link ?? "",
    endsAt: firstEnd.value,
    votes: knownVotes(decision),
    resetVotes: false,
  });
  notice.value = "";
  adding.value = "";
});

const closed = computed(() => Boolean(props.decision?.closed_at));
const names = computed(() => {
  const known = new Map(props.admins.map((admin) => [admin.id, admin.name]));
  for (const vote of props.decision?.votes ?? []) if (vote.user) known.set(vote.user.id, vote.user.name);
  return known;
});
const title = computed(() => (closed.value ? "Corriger les votes" : "Modifier la décision"));
const resetWords = computed(() =>
  props.decision?.votes.length === 1 ? "Le vote sera remis" : `Les ${props.decision?.votes.length} votes seront remis`,
);
const formerVotes = computed(() => props.decision?.votes.filter((vote) => !vote.user) ?? []);
const voters = computed(() => Object.keys(form.votes));
const addable = computed(() => props.admins.filter((admin) => !(admin.id in form.votes)));

function addVote(): void {
  if (!adding.value) return;
  form.votes = { ...form.votes, [adding.value]: addingChoice.value };
  adding.value = "";
}
function removeVote(userId: string): void {
  const { [userId]: _removed, ...rest } = form.votes;
  form.votes = rest;
}

function submit(): void {
  if (!props.decision) return;
  const body = editBody(props.decision, form, firstEnd.value);
  if (closed.value && !form.reason.trim()) notice.value = "Dites pourquoi vous corrigez les votes.";
  else notice.value = body ? "" : "Rien n'a changé.";
  if (body && !notice.value) emit("save", body);
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="closed ? 'ph-list-checks' : 'ph-pencil-simple'">
    <form v-if="decision" class="space-y-3 pt-3" @submit.prevent="submit">
      <template v-if="!closed">
        <p>Le vote est en cours : la modification est gardée dans l'historique et écrite sous le message Discord, avec votre nom.</p>
        <div>
          <label :for="`${id}-subject`" class="label text-base-content font-bold">Sujet</label>
          <input :id="`${id}-subject`" v-model="form.subject" class="input w-full" required :maxlength="SUBJECT_MAX" />
        </div>
        <div>
          <label :for="`${id}-detail`" class="label text-base-content font-bold">Ce qui est décidé si c'est acté</label>
          <textarea :id="`${id}-detail`" v-model="form.detail" class="textarea w-full" rows="4" required :maxlength="DETAIL_MAX"></textarea>
        </div>
        <div>
          <label :for="`${id}-link`" class="label text-base-content font-bold">Lien du message (facultatif)</label>
          <input :id="`${id}-link`" v-model="form.link" type="url" class="input w-full" :maxlength="LINK_MAX" placeholder="https://" />
        </div>
        <div>
          <label :for="`${id}-end`" class="label text-base-content font-bold">Fin du vote (heure de Paris)</label>
          <input :id="`${id}-end`" v-model="form.endsAt" type="datetime-local" class="input w-full" required />
        </div>
        <div v-if="decision.votes.length" class="alert alert-warning text-sm" data-reset-votes>
          <i class="ph ph-warning text-lg" aria-hidden="true"></i>
          <div class="space-y-1">
            <label class="flex items-center gap-2 cursor-pointer font-bold text-base">
              <input v-model="form.resetVotes" type="checkbox" class="checkbox" />
              Réinitialiser les votes
            </label>
            <p v-if="form.resetVotes" role="status" class="font-bold">{{ resetWords }} à zéro à l'enregistrement.</p>
          </div>
        </div>
      </template>
      <template v-else>
        <p>
          Le vote sur « {{ decision.subject }} » est clos : seuls les votes se corrigent. Le résultat est recompté avec les
          règles de la décision ; s'il change, le bot l'annonce sur Discord. La correction et sa raison sont gardées dans
          l'historique, avec votre nom.
        </p>
        <fieldset class="space-y-2">
          <legend class="font-bold mb-1">Votes</legend>
          <ul v-if="voters.length || formerVotes.length" class="space-y-2">
            <li v-for="userId in voters" :key="userId" class="flex items-center gap-2 flex-wrap">
              <label :for="`${id}-vote-${userId}`" class="min-w-32">{{ names.get(userId) ?? FORMER }}</label>
              <select :id="`${id}-vote-${userId}`" v-model="form.votes[userId]" class="select select-sm w-auto">
                <option v-for="choice in CHOICES" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
              </select>
              <button type="button" class="btn btn-sm btn-ghost" @click="removeVote(userId)">
                Retirer<span class="sr-only"> le vote de {{ names.get(userId) ?? FORMER }}</span>
              </button>
            </li>
            <li v-for="vote in formerVotes" :key="vote.id" class="text-base-content/70">
              {{ FORMER }} : {{ CHOICE_LABELS[vote.choice] }} (compte supprimé, non modifiable)
            </li>
          </ul>
          <p v-else class="text-sm text-base-content/70">Aucun vote.</p>
          <div v-if="addable.length" class="flex items-end gap-2 flex-wrap">
            <div>
              <label :for="`${id}-add`" class="label text-base-content text-sm">Ajouter le vote de</label>
              <select :id="`${id}-add`" v-model="adding" class="select select-sm w-auto">
                <option value="">Choisir un·e admin</option>
                <option v-for="admin in addable" :key="admin.id" :value="admin.id">{{ admin.name }}</option>
              </select>
            </div>
            <div>
              <label :for="`${id}-add-choice`" class="label text-base-content text-sm">Vote</label>
              <select :id="`${id}-add-choice`" v-model="addingChoice" class="select select-sm w-auto">
                <option v-for="choice in CHOICES" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
              </select>
            </div>
            <button type="button" class="btn btn-sm" :disabled="!adding" @click="addVote">Ajouter</button>
          </div>
        </fieldset>
        <div>
          <label :for="`${id}-reason`" class="label text-base-content font-bold">Pourquoi vous corrigez les votes</label>
          <textarea :id="`${id}-reason`" v-model="form.reason" class="textarea w-full" rows="2" required :maxlength="REASON_MAX"></textarea>
        </div>
      </template>
      <p v-if="notice" role="alert" class="text-sm text-error-accent">{{ notice }}</p>
      <p v-else-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
      </div>
    </form>
  </ModalDialog>
</template>
