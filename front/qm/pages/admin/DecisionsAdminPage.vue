<script setup lang="ts">
/**
 * The admins' decisions (`/admin/decisions/`, admins only), the latest first:
 * what was asked, who voted what, the outcome, the edits. A decision is asked
 * here or on Discord (`/decision`) and voted on Discord; any admin edits an
 * open one's text and end, or corrects a closed one's votes, saying why (never
 * a cancelled one's).
 */
import { ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { formatDate, formatTime } from "@shared/format";

import {
  CHOICES,
  type Choice,
  type Decision,
  type DecisionChange,
  decisionError,
  FORMER,
  MAJORITY_LABELS,
  OPEN,
  OUTCOMES,
  votesWords,
} from "../../admin/decisions";
import { ADMIN_PAGE_SIZE, type ActionStatus, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import DecisionAskDialog from "../../components/admin/DecisionAskDialog.vue";
import DecisionEditDialog from "../../components/admin/DecisionEditDialog.vue";
import DecisionHistory from "../../components/admin/DecisionHistory.vue";
import DetailsToggle from "@shared/components/DetailsToggle.vue";


const { page } = useListQuery();
const decisions = useResource(() => apiGet("/decisions/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE }));
watch(page, () => void decisions.load());
// Whose vote may be added to a closed decision: the admins QuestMaster saw last.
const admins = ref<Schemas["PublicUser"][]>([]);

/** The decisions whose edits are unfolded. */
const unfolded = ref(new Set<number>());
function unfold(id: number, open: boolean): void {
  const next = new Set(unfolded.value);
  if (open) next.add(id);
  else next.delete(id);
  unfolded.value = next;
}
const stateOf = (decision: Decision) => (decision.outcome ? OUTCOMES[decision.outcome] : OPEN);
const voters = (decision: Decision, choice: Choice) =>
  decision.votes.filter((vote) => vote.choice === choice).map((vote) => vote.user?.name ?? FORMER);
const when = (iso: string) => `${formatDate(iso)} à ${formatTime(iso)}`;

// ── Writes ──
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);
const dialogError = ref("");

async function act(write: () => Promise<unknown>, done: string): Promise<boolean> {
  outcome.value = null;
  dialogError.value = "";
  return run(
    async () => {
      await write();
      await decisions.refresh();
      outcome.value = { ok: true, message: done };
    },
    (error) => {
      dialogError.value = decisionError(error);
    },
  );
}

const asking = ref(false);
function openAsk(): void {
  dialogError.value = "";
  asking.value = true;
}
async function ask(decision: Schemas["DecisionInput"]): Promise<void> {
  const done = `« ${decision.subject} » est demandée : le bot la poste dans le salon des décisions.`;
  if (await act(() => apiSend("post", "/decisions/", {}, decision), done)) asking.value = false;
}

const editing = ref<Decision | null>(null);
const editOpen = ref(false);
async function openEdit(decision: Decision): Promise<void> {
  dialogError.value = "";
  editing.value = decision;
  editOpen.value = true;
  if (decision.closed_at && !admins.value.length) {
    admins.value = await apiGet("/projects/admins/").catch(() => []);
  }
}
async function save(change: DecisionChange): Promise<void> {
  const decision = editing.value!;
  let done = `« ${decision.subject} » est modifiée.`;
  if (change.votes) done = `Les votes de « ${decision.subject} » sont corrigés et recomptés.`;
  else if (change.reset_votes) done = `« ${decision.subject} » est modifiée : les votes sont effacés, le bot demande aux admins de revoter.`;
  if (await act(() => apiSend("put", "/decisions/{decisionId}/", { decisionId: decision.id }, change), done))
    editOpen.value = false;
}
</script>

<template>
  <AdminPageHeader title="Décisions" icon="ph-gavel">
    <button type="button" class="btn btn-primary btn-sm gap-1" aria-haspopup="dialog" @click="openAsk">
      <i class="ph ph-plus" aria-hidden="true"></i> Demander une décision…
    </button>
  </AdminPageHeader>
  <p class="mb-4 text-base-content/70">
    Une décision se demande ici ou sur Discord avec <code>/decision</code> ; les admins votent sur Discord.
  </p>
  <AdminActionStatus :status="outcome" />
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
        class="card bg-base-100 border border-base-300"
        :aria-labelledby="`decision-${decision.id}`"
      >
        <div class="card-body p-4 gap-3">
          <div class="flex items-start gap-2">
            <div class="flex-1 min-w-0 space-y-1">
              <div class="flex items-center gap-2 flex-wrap">
                <h2 :id="`decision-${decision.id}`" class="card-title font-bold text-lg leading-snug break-words">{{ decision.subject }}</h2>
                <span class="badge badge-sm" :class="stateOf(decision).badge">{{ stateOf(decision).label }}</span>
              </div>
              <p class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-base-content/70">
                <span>Demandée par {{ decision.created_by?.name ?? FORMER }}, le {{ when(decision.created_at) }}</span>
                <span v-if="decision.closed_at">Vote clos le {{ when(decision.closed_at) }}</span>
                <span v-else>
                  Fin du vote : {{ when(decision.ends_at) }}<template v-if="decision.closes_early">, ou dès que tous les admins ont voté</template>
                </span>
                <span>{{ MAJORITY_LABELS[decision.majority] }}, {{ votesWords(decision.min_votes) }} au minimum</span>
              </p>
            </div>
            <button
              v-if="decision.outcome !== 'cancelled'"
              type="button"
              class="btn btn-sm btn-ghost btn-square shrink-0"
              :title="decision.closed_at ? 'Corriger les votes' : 'Modifier'"
              aria-haspopup="dialog"
              :disabled="busy"
              @click="openEdit(decision)"
            >
              <i class="ph" :class="decision.closed_at ? 'ph-list-checks' : 'ph-pencil-simple'" aria-hidden="true"></i>
              <span v-if="decision.closed_at" class="sr-only">Corriger les votes de « {{ decision.subject }} »</span>
              <span v-else class="sr-only">Modifier « {{ decision.subject }} »</span>
            </button>
          </div>
          <p class="whitespace-pre-line break-words">{{ decision.detail }}</p>
          <section :aria-labelledby="`decision-${decision.id}-votes`">
            <h3 :id="`decision-${decision.id}-votes`" class="text-sm font-bold">Votes</h3>
            <dl class="grid gap-2 sm:grid-cols-3 mt-1">
              <div v-for="choice in CHOICES" :key="choice.value">
                <dt class="text-sm text-base-content/70">{{ choice.label }} ({{ voters(decision, choice.value).length }})</dt>
                <dd class="break-words">{{ voters(decision, choice.value).join(", ") || "—" }}</dd>
              </div>
            </dl>
          </section>
          <ul v-if="decision.link || decision.message_url" class="flex flex-wrap gap-x-4 text-sm" :aria-label="`Liens de ${decision.subject}`">
            <li v-if="decision.message_url"><a :href="decision.message_url" class="link inline-block py-1">Vote sur Discord</a></li>
            <li v-if="decision.link"><a :href="decision.link" class="link inline-block py-1">Message d'origine</a></li>
          </ul>
          <template v-if="decision.edits.length">
            <div class="border-t border-base-300 pt-3">
              <DetailsToggle
                :model-value="unfolded.has(decision.id)"
                :controls="`decision-${decision.id}-edits`"
                :count="decision.edits.length"
                label="Modifications"
                @update:model-value="unfold(decision.id, $event)"
              />
            </div>
            <DecisionHistory
              v-if="unfolded.has(decision.id)"
              :id="`decision-${decision.id}-edits`"
              class="border-t border-base-300 pt-3"
              :edits="decision.edits"
            />
          </template>
        </div>
      </article>
    </div>
    <EmptyState v-if="!decisions.data.value.items.length" icon="ph-gavel" text="Aucune décision." />
    <AdminPager
      :page="decisions.data.value.page"
      :pages="decisions.data.value.pages"
      :total="decisions.data.value.total"
      label="Pages des décisions"
    />
  </template>
  <DecisionAskDialog v-model:open="asking" :busy="busy" :error="dialogError" @ask="ask" />
  <DecisionEditDialog v-model:open="editOpen" :decision="editing" :admins="admins" :busy="busy" :error="dialogError" @save="save" />
</template>
