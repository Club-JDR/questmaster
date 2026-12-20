<script setup lang="ts">
/**
 * The admins' decisions (`/admin/decisions/`, admins only), the latest first:
 * what was asked, who voted what, the outcome. Read-only: they are asked and
 * voted on Discord (`/decision`).
 */
import { watch } from "vue";

import { apiGet, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { formatDate, formatTime } from "@shared/format";

import { MAJORITY_LABELS } from "../../admin/decisions";
import { ADMIN_PAGE_SIZE, useListQuery } from "../../admin/lists";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";

type Decision = Schemas["Decision"];
type Vote = Decision["votes"][number];

const OUTCOMES: Record<NonNullable<Decision["outcome"]>, { label: string; badge: string }> = {
  adopted: { label: "Actée", badge: "badge-success" },
  rejected: { label: "Rejetée", badge: "badge-error" },
  no_quorum: { label: "Sans suite", badge: "badge-warning" },
  cancelled: { label: "Annulée", badge: "badge-ghost" },
};
const OPEN = { label: "En cours", badge: "badge-info" };
const CHOICES: { value: Vote["choice"]; label: string }[] = [
  { value: "for", label: "Pour" },
  { value: "against", label: "Contre" },
  { value: "abstain", label: "NSPP" },
];
const FORMER = "Ancien membre";

const { page } = useListQuery();
const decisions = useResource(() => apiGet("/decisions/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE }));
watch(page, () => void decisions.load());

const stateOf = (decision: Decision) => (decision.outcome ? OUTCOMES[decision.outcome] : OPEN);
const voters = (decision: Decision, choice: Vote["choice"]) =>
  decision.votes.filter((vote) => vote.choice === choice).map((vote) => vote.user?.name ?? FORMER);
const when = (iso: string) => `${formatDate(iso)} à ${formatTime(iso)}`;
</script>

<template>
  <AdminPageHeader title="Décisions" icon="ph-gavel" />
  <p class="mb-4 text-base-content/70">
    Les votes des admins se demandent et se font sur Discord, avec la commande <code>/decision</code>.
  </p>
  <LoadStatus
    :state="decisions.state.value"
    :retry="decisions.load"
    :skeleton="decisions.data.value ? undefined : 'lines'"
    loading="Chargement des décisions…"
    failed="Impossible de charger les décisions."
  />
  <template v-if="decisions.data.value">
    <div class="space-y-4">
      <article
        v-for="decision in decisions.data.value.items"
        :key="decision.id"
        class="card bg-base-100"
        :aria-labelledby="`decision-${decision.id}`"
      >
        <div class="card-body p-4 gap-2">
          <p class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-base-content/70">
            <span class="badge badge-sm" :class="stateOf(decision).badge">{{ stateOf(decision).label }}</span>
            <span>Demandée par {{ decision.created_by?.name ?? FORMER }}, le {{ when(decision.created_at) }}</span>
            <span v-if="decision.closed_at">Vote clos le {{ when(decision.closed_at) }}</span>
            <span v-else>
              Fin du vote : {{ when(decision.ends_at) }}<template v-if="decision.closes_early">, ou dès que tous les admins ont voté</template>
            </span>
            <span>{{ MAJORITY_LABELS[decision.majority] }}</span>
          </p>
          <h2 :id="`decision-${decision.id}`" class="font-bold text-lg leading-snug break-words">{{ decision.subject }}</h2>
          <p class="whitespace-pre-line break-words">{{ decision.detail }}</p>
          <dl class="grid gap-2 sm:grid-cols-3">
            <div v-for="choice in CHOICES" :key="choice.value">
              <dt class="font-bold">{{ choice.label }} ({{ voters(decision, choice.value).length }})</dt>
              <dd class="break-words">{{ voters(decision, choice.value).join(", ") || "—" }}</dd>
            </div>
          </dl>
          <ul v-if="decision.link || decision.message_url" class="flex flex-wrap gap-x-4 text-sm" :aria-label="`Liens de ${decision.subject}`">
            <li v-if="decision.message_url"><a :href="decision.message_url" class="link inline-block py-1">Vote sur Discord</a></li>
            <li v-if="decision.link"><a :href="decision.link" class="link inline-block py-1">Message d'origine</a></li>
          </ul>
        </div>
      </article>
    </div>
    <p v-if="!decisions.data.value.items.length" class="card bg-base-100 p-6 text-center text-base-content/70">Aucune décision.</p>
    <AdminPager
      :page="decisions.data.value.page"
      :pages="decisions.data.value.pages"
      :total="decisions.data.value.total"
      label="Pages des décisions"
    />
  </template>
</template>
