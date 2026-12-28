<script setup lang="ts">
/**
 * A gratitude campaign's letters for the admins (`/admin/gratitude/<id>/letters`,
 * `gratitude.manage`): their writers named, anonymous or not, filtered by
 * moderation status (`?status=`, the letters to validate first), to approve or
 * reject one by one or all at once; then, once writing closed, to deliver them
 * before the scheduled time.
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { useListQuery } from "../../admin/lists";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import { eventColors } from "../../eventColors";
import { flashNow } from "../../flash";
import {
  CAMPAIGN_STATUS_LABELS,
  campaignAdminError,
  campaignMoment,
  dayAndTime,
  type Letter,
  LETTER_STATUS_LABELS,
  type LetterStatus,
} from "../../gratitude";
import { memberPath } from "../../members";
import { GRATITUDE_LETTERS_TOUR } from "../../tours";

const PER_PAGE = 50;
const route = useRoute();
const router = useRouter();
const { page } = useListQuery();
const campaignId = computed(() => Number(route.params.id));
const STATUSES: (LetterStatus | null)[] = ["pending", "approved", "rejected", null];
const status = computed<LetterStatus | null>(() => {
  const raw = route.query.status;
  return raw === "pending" || raw === "approved" || raw === "rejected" ? raw : null;
});
const tabLabel = (value: LetterStatus | null) => (value ? LETTER_STATUS_LABELS[value] : "Toutes");
function tabLink(value: LetterStatus | null) {
  return { query: value ? { status: value } : {} };
}
const statusLinks = STATUSES.map((value) => ({ key: value ?? "all", label: tabLabel(value), to: tabLink(value) }));

const campaign = useResource(() => apiGet("/gratitude/campaigns/{campaignId}/", { campaignId: campaignId.value }));
const letters = useResource(() =>
  apiGet(
    "/gratitude/campaigns/{campaignId}/letters/",
    { campaignId: campaignId.value },
    { ...(status.value ? { status: status.value } : {}), page: page.value, per_page: PER_PAGE },
  ),
);
watch([status, page], () => void letters.load());
const pages = computed(() => Math.max(1, Math.ceil((letters.data.value?.total ?? 0) / PER_PAGE)));

const { busy, run } = useAction();
const failure = ref("");

async function act(task: () => Promise<unknown>, done: string): Promise<void> {
  failure.value = "";
  await run(
    async () => {
      await task();
      flashNow({ category: "success", message: done });
      await Promise.all([campaign.refresh(), letters.refresh()]);
    },
    (error) => {
      failure.value = campaignAdminError(error, "Impossible d'enregistrer ce changement. Réessayez.");
    },
  );
}

const moderate = (letter: Letter, approve: boolean) =>
  act(
    () => apiSend("post", approve ? "/gratitude/letters/{letterId}/approve/" : "/gratitude/letters/{letterId}/reject/", { letterId: letter.id }),
    approve ? `Lettre pour ${letter.receiver.name} validée.` : `Lettre pour ${letter.receiver.name} refusée.`,
  );

const approveAll = () =>
  act(
    () => apiSend("post", "/gratitude/campaigns/{campaignId}/approve-pending/", { campaignId: campaignId.value }),
    "Lettres en attente validées.",
  );

const deliverOpen = ref(false);
async function deliver(): Promise<void> {
  await act(
    () => apiSend("post", "/gratitude/campaigns/{campaignId}/deliver/", { campaignId: campaignId.value }),
    "Lettres distribuées.",
  );
  deliverOpen.value = false;
  if (status.value) await router.replace({ query: {} });
}

const STATUS_BADGES: Record<LetterStatus, string> = {
  pending: "badge-ghost",
  approved: "badge-success",
  rejected: "badge-error",
};
</script>

<template>
  <PageTour :steps="GRATITUDE_LETTERS_TOUR" :ready="!!campaign.data.value && !!letters.data.value" />
  <AdminPageHeader :title="campaign.data.value ? `Lettres : ${campaign.data.value.name}` : 'Lettres de la campagne'" icon="ph-envelope-simple">
    <RouterLink to="/admin/gratitude/" class="btn btn-ghost btn-sm">Revenir aux campagnes</RouterLink>
  </AdminPageHeader>
  <LoadStatus :state="campaign.state.value" :retry="campaign.load" not-found="Campagne introuvable." failed="Impossible de charger la campagne." />

  <template v-if="campaign.data.value">
    <div data-tour="gratitude-summary" class="card bg-base-100 mb-4 overflow-hidden">
      <div class="px-4 py-3" :style="eventColors(campaign.data.value.color)">
        <p class="font-bold">
          <span v-if="campaign.data.value.emoji" class="mr-1" aria-hidden="true">{{ campaign.data.value.emoji }}</span>{{ campaign.data.value.name }}
          · {{ CAMPAIGN_STATUS_LABELS[campaign.data.value.status] }}
        </p>
        <p class="text-sm">{{ campaignMoment(campaign.data.value) }}</p>
      </div>
      <div class="card-body p-4 gap-3">
        <p v-if="campaign.data.value.counts" class="text-sm">
          <template v-if="campaign.data.value.moderated">
            <strong>{{ campaign.data.value.counts.pending }}</strong> à valider ·
          </template>
          <strong>{{ campaign.data.value.counts.approved }}</strong> validée(s) ·
          <strong>{{ campaign.data.value.counts.rejected }}</strong> refusée(s).
          <template v-if="!campaign.data.value.moderated">Cette campagne ne demande pas de validation.</template>
        </p>
        <p class="text-sm text-base-content/70">
          Distribution prévue le {{ dayAndTime(campaign.data.value.delivers_at) }}. Une lettre validée après la
          distribution arrive aussitôt ; refusée, elle est retirée à son destinataire.
        </p>
        <div data-tour="gratitude-bulk" class="flex flex-wrap gap-2 empty:hidden">
          <button
            v-if="campaign.data.value.moderated && campaign.data.value.counts?.pending"
            type="button"
            class="btn btn-sm btn-success"
            :disabled="busy"
            @click="approveAll"
          >
            <i class="ph ph-checks" aria-hidden="true"></i> Valider les {{ campaign.data.value.counts.pending }} en attente
          </button>
          <button
            v-if="campaign.data.value.status === 'closed'"
            type="button"
            class="btn btn-sm btn-primary"
            aria-haspopup="dialog"
            :disabled="busy"
            @click="deliverOpen = true"
          >
            <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Distribuer maintenant
          </button>
        </div>
        <p v-if="failure" role="alert" class="text-sm text-error-accent">{{ failure }}</p>
      </div>
    </div>

    <ViewSwitch
      v-if="campaign.data.value.moderated"
      data-tour="gratitude-status"
      :model-value="status ?? 'all'"
      label="Lettres par statut"
      :items="statusLinks"
      replace
      class="mb-4"
    />

    <LoadStatus :state="letters.state.value" :retry="letters.load" :skeleton="letters.data.value ? undefined : 'lines'" failed="Impossible de charger les lettres." />
    <ul v-if="letters.data.value" class="space-y-3">
      <li
        v-for="letter in letters.data.value.items"
        :key="letter.id"
        data-tour="gratitude-letter"
        class="card bg-base-100"
      >
        <div class="card-body p-4 gap-2">
          <p class="text-sm flex flex-wrap items-center gap-x-2 gap-y-1">
            <RouterLink v-if="letter.giver" :to="memberPath(letter.giver.id)" class="link link-hover font-bold">{{ letter.giver.name }}</RouterLink>
            <span class="text-base-content/70">→</span>
            <RouterLink :to="memberPath(letter.receiver.id)" class="link link-hover font-bold">{{ letter.receiver.name }}</RouterLink>
            <span v-if="letter.anonymous" class="badge badge-sm badge-outline">Anonyme</span>
            <span v-if="campaign.data.value.moderated" class="badge badge-sm" :class="STATUS_BADGES[letter.status]">
              {{ LETTER_STATUS_LABELS[letter.status] }}
            </span>
            <span v-if="letter.reported" class="badge badge-sm badge-error badge-outline">Signalée</span>
          </p>
          <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
          <div class="prose prose-sm max-w-none break-words" v-html="letter.message_html"></div>
          <div v-if="campaign.data.value.moderated" class="flex flex-wrap gap-2 justify-end">
            <button
              v-if="letter.status !== 'approved'"
              type="button"
              class="btn btn-sm btn-success btn-outline"
              :aria-label="`Valider la lettre pour ${letter.receiver.name}`"
              :disabled="busy"
              @click="moderate(letter, true)"
            >
              <i class="ph ph-check" aria-hidden="true"></i> Valider
            </button>
            <button
              v-if="letter.status !== 'rejected'"
              type="button"
              class="btn btn-sm btn-error btn-outline"
              :aria-label="`Refuser la lettre pour ${letter.receiver.name}`"
              :disabled="busy"
              @click="moderate(letter, false)"
            >
              <i class="ph ph-x" aria-hidden="true"></i> Refuser
            </button>
          </div>
        </div>
      </li>
      <li v-if="!letters.data.value.items.length"><EmptyState icon="ph-envelope-simple" text="Aucune lettre." /></li>
    </ul>
    <AdminPager :page="page" :pages="pages" :total="letters.data.value?.total ?? 0" label="Pages des lettres" />
  </template>

  <ModalDialog v-model:open="deliverOpen" title="Distribuer les lettres maintenant ?" icon="ph-paper-plane-tilt">
    <p class="py-3 text-sm">
      Les lettres validées arrivent tout de suite à leurs destinataires et le salon des membres est prévenu.
      <template v-if="campaign.data.value?.counts?.pending">
        Les {{ campaign.data.value.counts.pending }} lettres encore à valider attendront votre validation.
      </template>
    </p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="deliverOpen = false">Annuler</button>
      <button type="button" class="btn btn-primary" :disabled="busy" @click="deliver">Distribuer</button>
    </div>
  </ModalDialog>
</template>
