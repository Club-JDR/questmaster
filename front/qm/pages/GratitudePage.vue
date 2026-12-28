<script setup lang="ts">
/**
 * A gratitude campaign's page (`/lettres/<id>/`, members only): its band in the
 * campaign's colour, what it is about, then, while it is open, the form to write
 * a member a letter (signed or anonymous, as the campaign allows) and the
 * letters one wrote, to rewrite or withdraw them until writing closes. Once
 * delivered, it sends the member to the letters they received.
 */
import { computed, defineAsyncComponent, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { pageTitle } from "@shared/a11y";
import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import { eventColors } from "../eventColors";
import { flashNow } from "../flash";
import {
  CAMPAIGN_STATUS_LABELS,
  campaignMoment,
  LETTER_MAX,
  LETTER_STATUS_LABELS,
  type Letter,
  letterError,
  letterFate,
} from "../gratitude";
import { memberPath } from "../members";
import UserAvatar from "@shared/components/UserAvatar.vue";
import { LABEL } from "@shared/forms";

const MarkdownEditor = defineAsyncComponent(() => import("../components/forms/MarkdownEditor.vue"));

const route = useRoute();
const { session } = useSession();
const campaignId = computed(() => Number(route.params.id));

const page = useResource(() => apiGet("/gratitude/campaigns/{campaignId}/", { campaignId: campaignId.value }), {
  key: () => `gratitude ${campaignId.value}`,
});
const campaign = computed(() => page.data.value);
watch(campaign, (data) => {
  if (data) document.title = pageTitle(data.name);
});

const open = computed(() => campaign.value?.status === "open");
const mayWrite = computed(() => open.value && campaign.value?.remaining !== 0);
const canManage = computed(
  () => session.user?.is_admin || session.user?.permissions.includes("gratitude.manage"),
);
const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;

function lettersRule(maxLetters: number | null | undefined): string {
  if (maxLetters === 1) return "Une seule lettre, pour la personne de votre choix.";
  if (maxLetters) return `Jusqu'à ${plural(maxLetters, "lettre")}, une par membre.`;
  return "Autant de lettres que vous voulez, une par membre.";
}

/** The campaign's rules, in a sentence each. */
const rules = computed(() => {
  const data = campaign.value;
  if (!data) return [];
  const result = [
    lettersRule(data.max_letters),
    data.allow_anonymous
      ? "Signée ou anonyme, à vous de choisir : une lettre anonyme cache votre nom à son destinataire, pas aux admins."
      : "Les lettres sont signées.",
    "Une lettre peut être modifiée ou retirée tant que l'écriture est ouverte.",
  ];
  if (data.moderated) result.push("Les admins relisent chaque lettre avant sa distribution.");
  return result;
});

// ------------------------------------------------------------------ writing

const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);
const message = ref("");
const anonymous = ref(false);
const failure = ref("");
const { busy, run } = useAction();
const count = computed(() => `${message.value.length} / ${LETTER_MAX}`);

async function write(): Promise<void> {
  failure.value = "";
  const receiverId = typeahead.value?.resolve();
  if (!receiverId) return;
  if (!message.value.trim()) {
    failure.value = "Écrivez quelques mots.";
    return;
  }
  await run(
    async () => {
      const letter = await apiSend(
        "post",
        "/gratitude/campaigns/{campaignId}/letters/",
        { campaignId: campaignId.value },
        { receiver_id: receiverId, message: message.value.trim(), anonymous: anonymous.value },
      );
      typeahead.value?.clear();
      message.value = "";
      anonymous.value = false;
      flashNow({ category: "success", message: `Lettre pour ${letter.receiver.name} enregistrée. Merci !` });
      await page.refresh();
    },
    (error) => {
      failure.value = letterError(error, "Impossible d'enregistrer cette lettre. Réessayez.");
    },
  );
}

// ------------------------------------------------------- one's own letters

const editing = ref<Letter | null>(null);
const editOpen = ref(false);
const editMessage = ref("");
const editAnonymous = ref(false);
const editFailure = ref("");

function edit(letter: Letter): void {
  editing.value = letter;
  editMessage.value = letter.message;
  editAnonymous.value = letter.anonymous;
  editFailure.value = "";
  editOpen.value = true;
}

async function saveEdit(): Promise<void> {
  const letter = editing.value;
  if (!letter) return;
  editFailure.value = "";
  await run(
    async () => {
      await apiSend(
        "patch",
        "/gratitude/letters/{letterId}/",
        { letterId: letter.id },
        { message: editMessage.value.trim(), anonymous: editAnonymous.value },
      );
      editOpen.value = false;
      flashNow({ category: "success", message: "Lettre modifiée." });
      await page.refresh();
    },
    (error) => {
      editFailure.value = letterError(error, "Impossible de modifier cette lettre. Réessayez.");
    },
  );
}

const withdrawing = ref<Letter | null>(null);
const withdrawOpen = ref(false);
const listFailure = ref("");

function askWithdraw(letter: Letter): void {
  withdrawing.value = letter;
  listFailure.value = "";
  withdrawOpen.value = true;
}

async function confirmWithdraw(): Promise<void> {
  const letter = withdrawing.value;
  if (!letter) return;
  await run(
    async () => {
      await apiSend("delete", "/gratitude/letters/{letterId}/", { letterId: letter.id });
      flashNow({ category: "success", message: `Lettre pour ${letter.receiver.name} retirée.` });
      await page.refresh();
    },
    (error) => {
      listFailure.value = letterError(error, "Impossible de retirer cette lettre. Réessayez.");
    },
  );
  withdrawOpen.value = false;
}

const STATUS_BADGES: Record<Letter["status"], string> = {
  pending: "badge-ghost",
  approved: "badge-success",
  rejected: "badge-error",
};
</script>

<template>
  <LoadStatus
    :state="page.state.value"
    :retry="page.load"
    not-found="Cette campagne n'existe pas ou n'a pas encore commencé."
    failed="Impossible de charger la campagne."
    :skeleton="campaign ? undefined : 'form'"
    page
  />
  <div v-if="campaign" class="max-w-3xl mx-auto space-y-6">
    <!-- The h1 in the theme's title colour, as every page's; the band carries the campaign's colour. -->
    <h1 class="text-2xl font-black">
      <span v-if="campaign.emoji" aria-hidden="true">{{ campaign.emoji }}</span>{{ campaign.name }}
    </h1>
    <header class="rounded-box overflow-hidden shadow-sm">
      <div class="px-5 py-4 sm:px-8" :style="eventColors(campaign.color)">
        <p class="text-sm font-bold uppercase tracking-wide">
          {{ CAMPAIGN_STATUS_LABELS[campaign.status] }}
        </p>
        <p class="mt-1">{{ campaignMoment(campaign) }}</p>
      </div>
      <div class="bg-base-100 px-5 py-4 sm:px-8 space-y-3">
        <p v-if="campaign.intro" class="whitespace-pre-line">{{ campaign.intro }}</p>
        <ul class="list-disc pl-5 space-y-1 text-sm text-base-content/70">
          <li v-for="rule in rules" :key="rule">{{ rule }}</li>
        </ul>
        <p v-if="campaign.status === 'delivered'">
          <RouterLink to="/profil/?onglet=remerciements#lettres" class="btn btn-primary btn-sm">
            <i class="ph ph-envelope-open" aria-hidden="true"></i> Lire mes lettres reçues
          </RouterLink>
        </p>
        <p v-if="canManage">
          <RouterLink :to="`/admin/gratitude/${campaign.id}/letters`" class="link text-sm">
            Gérer les lettres de cette campagne
          </RouterLink>
        </p>
      </div>
    </header>

    <section v-if="open" class="card bg-base-100" aria-labelledby="write-title">
      <div class="card-body p-5 sm:p-8">
        <h2 id="write-title" class="card-title text-xl font-black">
          <i class="ph ph-pen-nib text-primary" aria-hidden="true"></i> Écrire une lettre
        </h2>
        <p v-if="!mayWrite" class="text-base-content/70">
          Vous avez écrit toutes les lettres que permet cette campagne. Vous pouvez encore les modifier ci-dessous.
        </p>
        <form v-else class="space-y-4 mt-2" @submit.prevent="write">
          <p v-if="campaign.remaining !== null" class="text-sm text-base-content/70">
            Encore {{ plural(campaign.remaining, "lettre") }} possible{{ campaign.remaining > 1 ? "s" : "" }}.
          </p>
          <div>
            <span :class="LABEL" aria-hidden="true">Pour qui ?</span>
            <UserTypeahead ref="typeahead" input-id="letter-receiver" label="Pour qui ?" placeholder="Nom du membre" />
          </div>
          <div class="form-control w-full">
            <span id="letter-label" :class="LABEL">Votre lettre</span>
            <MarkdownEditor
              v-model="message"
              label-id="letter-label"
              min-height="180px"
              placeholder="Un souvenir de partie, un merci, ce que cette personne apporte au club…"
              required
              gifs
            />
            <span class="flex justify-between gap-3 mt-1 text-xs text-base-content/70">
              <span id="letter-help">
                Lue par son destinataire à la distribution. Mise en forme et GIF Giphy ou Tenor (bouton GIF : collez le
                lien de l'image).
              </span>
              <span id="letter-count" class="shrink-0" :class="{ 'text-error-accent': message.length > LETTER_MAX }">{{
                count
              }}</span>
            </span>
          </div>
          <label v-if="campaign.allow_anonymous" class="flex items-start gap-3 cursor-pointer">
            <input v-model="anonymous" type="checkbox" class="checkbox checkbox-primary mt-0.5" />
            <span>
              Envoyer anonymement
              <span class="block text-xs text-base-content/70">Votre nom est caché au destinataire, pas aux admins.</span>
            </span>
          </label>
          <p v-if="failure" role="alert" class="text-sm text-error-accent">{{ failure }}</p>
          <button type="submit" class="btn btn-primary" :disabled="busy">
            <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Enregistrer la lettre
          </button>
        </form>
      </div>
    </section>

    <section v-if="campaign.my_letters.length || open" class="card bg-base-100" aria-labelledby="mine-title">
      <div class="card-body p-5 sm:p-8">
        <h2 id="mine-title" class="card-title text-xl font-black">
          <i class="ph ph-envelope-simple text-primary" aria-hidden="true"></i> Mes lettres
          <span class="badge badge-sm badge-secondary">{{ campaign.my_letters.length }}</span>
        </h2>
        <p v-if="!campaign.my_letters.length" class="text-base-content/70">Vous n'avez pas encore écrit de lettre.</p>
        <p v-if="listFailure" role="alert" class="text-sm text-error-accent">{{ listFailure }}</p>
        <ul class="space-y-3 mt-2">
          <li
            v-for="letter in campaign.my_letters"
            :key="letter.id"
            class="rounded-box bg-base-200 p-3 sm:p-4 flex gap-3 items-start"
          >
            <RouterLink :to="memberPath(letter.receiver.id)" class="shrink-0 rounded-full" :aria-label="`Profil de ${letter.receiver.name}`">
              <UserAvatar :user="letter.receiver" size="lg" />
            </RouterLink>
            <div class="flex-1 min-w-0 space-y-1">
              <p class="text-sm flex flex-wrap items-center gap-x-2 gap-y-1">
                <span><span class="text-base-content/70">Pour </span>
                  <RouterLink :to="memberPath(letter.receiver.id)" class="link link-hover font-bold">{{ letter.receiver.name }}</RouterLink></span>
                <span v-if="letter.anonymous" class="badge badge-sm badge-outline">Anonyme</span>
                <span v-if="campaign.moderated" class="badge badge-sm" :class="STATUS_BADGES[letter.status]">
                  {{ LETTER_STATUS_LABELS[letter.status] }}
                </span>
              </p>
              <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
              <div class="prose prose-sm max-w-none break-words" v-html="letter.message_html"></div>
              <p class="text-xs text-base-content/70">{{ letterFate(letter, campaign) }}</p>
            </div>
            <div v-if="open" class="flex flex-wrap gap-1 shrink-0 justify-end">
              <button
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`Modifier la lettre pour ${letter.receiver.name}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="edit(letter)"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier
              </button>
              <button
                type="button"
                class="btn btn-sm btn-ghost text-error-accent"
                :aria-label="`Retirer la lettre pour ${letter.receiver.name}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askWithdraw(letter)"
              >
                <i class="ph ph-trash" aria-hidden="true"></i>
              </button>
            </div>
          </li>
        </ul>
      </div>
    </section>

    <ModalDialog v-model:open="editOpen" :title="`Lettre pour ${editing?.receiver.name ?? ''}`" icon="ph-pencil-simple">
      <form class="py-3 space-y-4" @submit.prevent="saveEdit">
        <div class="form-control w-full">
          <span id="edit-letter-label" :class="LABEL">Votre lettre</span>
          <MarkdownEditor
            v-if="editOpen"
            v-model="editMessage"
            label-id="edit-letter-label"
            min-height="160px"
            required
            gifs
          />
          <span id="edit-letter-help" class="text-xs text-base-content/70 mt-1">
            {{ editMessage.length }} / {{ LETTER_MAX }}.
            <template v-if="campaign.moderated">Modifiée, elle repasse en validation.</template>
          </span>
        </div>
        <label v-if="campaign.allow_anonymous" class="flex items-center gap-3 cursor-pointer">
          <input v-model="editAnonymous" type="checkbox" class="checkbox checkbox-primary" />
          <span>Envoyer anonymement</span>
        </label>
        <p v-if="editFailure" role="alert" class="text-sm text-error-accent">{{ editFailure }}</p>
        <div class="modal-action">
          <button type="button" class="btn btn-ghost" @click="editOpen = false">Annuler</button>
          <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
        </div>
      </form>
    </ModalDialog>

    <ModalDialog v-model:open="withdrawOpen" title="Retirer cette lettre ?" icon="ph-trash" icon-class="text-error-accent">
      <p class="py-3 text-sm">
        La lettre pour {{ withdrawing?.receiver.name }} sera retirée : elle ne sera pas distribuée.
      </p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="withdrawOpen = false">Annuler</button>
        <button type="button" class="btn btn-error" :disabled="busy" @click="confirmWithdraw">Retirer</button>
      </div>
    </ModalDialog>
  </div>
</template>
