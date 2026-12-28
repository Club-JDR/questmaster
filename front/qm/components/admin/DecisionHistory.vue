<script setup lang="ts">
/**
 * A decision's edits, folded: who, when, why (if they said), the fields before and after,
 * the votes cleared or corrected.
 */
import { formatDate, formatTime } from "@shared/format";

import { CHOICE_LABELS, type Choice, type DecisionEdit, FIELD_LABELS, FORMER, type Outcome, OUTCOMES } from "../../admin/decisions";

defineProps<{ edits: DecisionEdit[] }>();

type Change = DecisionEdit["changes"][number];
const when = (iso: string) => `${formatDate(iso)} à ${formatTime(iso)}`;

function value(change: Change, which: "before" | "after"): string {
  const raw = change[which];
  if (raw === null || raw === "") return "—";
  if (change.field === "ends_at") return when(raw);
  if (change.field === "outcome") return OUTCOMES[raw as Outcome]?.label ?? raw;
  return raw;
}
const choice = (raw: string | null) => (raw ? CHOICE_LABELS[raw as Choice] : null);
function voteLine(vote: DecisionEdit["votes"][number]): string {
  const name = vote.user?.name ?? FORMER;
  if (!vote.before) return `Vote de ${name} ajouté : ${choice(vote.after)}`;
  if (!vote.after) return `Vote de ${name} retiré (${choice(vote.before)})`;
  return `Vote de ${name} : ${choice(vote.before)} → ${choice(vote.after)}`;
}
</script>

<template>
  <details class="text-sm">
    <summary class="cursor-pointer py-1 font-bold">Modifications ({{ edits.length }})</summary>
    <ol class="mt-2 space-y-3">
      <li v-for="edit in [...edits].reverse()" :key="edit.id" class="border-l-2 border-base-300 pl-3 space-y-1">
        <p class="text-base-content/70">Par {{ edit.user?.name ?? FORMER }}, le {{ when(edit.created_at) }}</p>
        <p v-if="edit.reason" class="break-words">« {{ edit.reason }} »</p>
        <ul class="space-y-1">
          <li v-if="edit.reset_votes">Votes remis à zéro, les admins appelé·es à voter à nouveau</li>
          <li v-for="change in edit.changes" :key="change.field" class="break-words whitespace-pre-line">
            <span class="font-bold">{{ FIELD_LABELS[change.field] }} :</span> {{ value(change, "before") }} →
            {{ value(change, "after") }}
          </li>
          <li v-for="(vote, index) in edit.votes" :key="index">{{ voteLine(vote) }}</li>
        </ul>
      </li>
    </ol>
  </details>
</template>
