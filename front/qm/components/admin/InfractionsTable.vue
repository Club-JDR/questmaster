<script setup lang="ts">
/**
 * A table of infractions (the moderation log, a user's history): date in
 * Paris time, severity, rule, reason, moderator, and the row's actions. It
 * scrolls sideways on a phone: a focusable region, even with no link in it.
 */
import EmptyState from "@shared/components/EmptyState.vue";
import { toParisInput } from "@shared/format";

import { citedName, SEVERITY_LABELS, severityBadge, type Infraction } from "../../admin/infractions";
import DeleteButton from "./DeleteButton.vue";

withDefaults(defineProps<{ infractions: Infraction[]; showUser?: boolean; busy?: boolean }>(), {
  showUser: false,
  busy: false,
});
const emit = defineEmits<{ delete: [infraction: Infraction] }>();

function when(infraction: Infraction): string {
  return toParisInput(infraction.created_at).replace("T", " ");
}
</script>

<template>
  <section class="card bg-base-100 overflow-x-auto" tabindex="0" aria-label="Infractions">
    <table class="table table-zebra table-sm">
      <thead>
        <tr>
          <th scope="col">Date</th>
          <th v-if="showUser" scope="col">Utilisateur</th>
          <th scope="col">Gravité</th>
          <th scope="col">Article</th>
          <th scope="col">Raison</th>
          <th scope="col">Admin</th>
          <th scope="col" class="text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="infraction in infractions" :key="infraction.id">
          <td class="whitespace-nowrap font-mono text-xs">{{ when(infraction) }}</td>
          <td v-if="showUser">
            <RouterLink :to="`/admin/infractions/user/${infraction.user.id}`" class="link link-hover">{{
              infraction.user.name
            }}</RouterLink>
          </td>
          <td>
            <span class="badge badge-sm" :class="severityBadge(infraction.severity)">{{
              SEVERITY_LABELS[infraction.severity] ?? infraction.severity
            }}</span>
          </td>
          <td class="text-sm" :title="infraction.cited_article ? `Version ${infraction.cited_article.version}` : undefined">
            {{ citedName(infraction) ?? "—" }}
          </td>
          <td class="text-sm max-w-xs truncate" :title="infraction.reason">{{ infraction.reason }}</td>
          <td class="text-sm">{{ infraction.admin?.name ?? "—" }}</td>
          <td class="text-right whitespace-nowrap">
            <a
              v-if="infraction.message_link"
              :href="infraction.message_link"
              target="_blank"
              rel="noopener noreferrer"
              class="btn btn-ghost btn-xs"
              :aria-label="`Post de modération du ${when(infraction)} (nouvel onglet)`"
              title="Post de modération"
            >
              <i class="ph ph-link" aria-hidden="true"></i>
            </a>
            <RouterLink
              :to="`/admin/infractions/${infraction.id}/edit`"
              class="btn btn-ghost btn-xs"
              :aria-label="`Éditer l'infraction du ${when(infraction)}`"
              :title="`Éditer l'infraction du ${when(infraction)}`"
            >
              <i class="ph ph-pencil-simple" aria-hidden="true"></i>
            </RouterLink>
            <DeleteButton
              :name="`l'infraction du ${when(infraction)}`"
              :busy="busy"
              @confirm="emit('delete', infraction)"
            />
          </td>
        </tr>
        <tr v-if="!infractions.length">
          <td :colspan="showUser ? 7 : 6"><EmptyState text="Aucune infraction." /></td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
