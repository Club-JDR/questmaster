<script setup lang="ts">
/**
 * The gratitude campaigns' admin list (`/admin/gratitude/`, `gratitude.manage`),
 * the latest to open first: their moment, period and letters per status, with
 * links to their letters, their page, their edition.
 */
import { computed } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useResource } from "@shared/composables/useResource";

import { paginate, useDeletion, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { eventColors } from "../../eventColors";
import { type Campaign, CAMPAIGN_STATUS_LABELS, longDay } from "../../gratitude";
import { GRATITUDE_TOUR } from "../../tours";

const { page } = useListQuery();
const campaigns = useResource(() => apiGet("/gratitude/campaigns/"));
const shown = computed(() => paginate(campaigns.data.value ?? [], page.value));

const deletion = useDeletion(
  (campaign: Campaign) => apiSend("delete", "/gratitude/campaigns/{campaignId}/", { campaignId: campaign.id }),
  campaigns.refresh,
  {
    done: "Campagne supprimée.",
    inUse: "Des lettres ont été écrites dans cette campagne : elle ne peut pas être supprimée.",
  },
);

const STATUS_BADGES: Record<Campaign["status"], string> = {
  upcoming: "badge-ghost",
  open: "badge-success",
  closed: "badge-warning",
  delivered: "badge-info",
};
</script>

<template>
  <PageTour :steps="GRATITUDE_TOUR" :ready="!!campaigns.data.value" />
  <AdminPageHeader title="Lettres de gratitude" icon="ph-envelope-simple">
    <RouterLink data-tour="gratitude-new" to="/admin/gratitude/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle campagne
    </RouterLink>
  </AdminPageHeader>
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="campaigns.state.value"
    :retry="campaigns.load"
    :skeleton="campaigns.data.value ? undefined : 'table'"
    loading="Chargement des campagnes…"
    failed="Impossible de charger les campagnes."
  />
  <template v-if="campaigns.data.value">
    <div data-tour="gratitude-campaigns" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Campagne</th>
            <th scope="col">Moment</th>
            <th scope="col">Écriture</th>
            <th scope="col">Distribution</th>
            <th scope="col">Lettres</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="campaign in shown.items" :key="campaign.id">
            <td>
              <span class="inline-flex items-center gap-2">
                <span class="w-4 h-4 rounded border border-base-300 shrink-0" :style="eventColors(campaign.color)" aria-hidden="true"></span>
                <span><span v-if="campaign.emoji" class="mr-1" aria-hidden="true">{{ campaign.emoji }}</span>{{ campaign.name }}</span>
              </span>
            </td>
            <td>
              <span class="badge badge-sm" :class="STATUS_BADGES[campaign.status]">{{ CAMPAIGN_STATUS_LABELS[campaign.status] }}</span>
            </td>
            <td class="whitespace-nowrap">{{ longDay(campaign.opens_at) }} → {{ longDay(campaign.closes_at) }}</td>
            <td class="whitespace-nowrap">{{ longDay(campaign.delivered_at ?? campaign.delivers_at) }}</td>
            <td class="whitespace-nowrap text-sm">
              <template v-if="campaign.counts">
                <template v-if="campaign.moderated">{{ campaign.counts.pending }} à valider · </template>
                {{ campaign.counts.approved }} validée{{ campaign.counts.approved > 1 ? "s" : "" }}
                <template v-if="campaign.counts.rejected"> · {{ campaign.counts.rejected }} refusée{{ campaign.counts.rejected > 1 ? "s" : "" }}</template>
              </template>
            </td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/gratitude/${campaign.id}/letters`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Lettres de ${campaign.name}`"
                :title="`Lettres de ${campaign.name}`"
              >
                <i class="ph ph-envelope-simple" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink
                :to="`/lettres/${campaign.id}/`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Page de ${campaign.name}`"
                :title="`Page de ${campaign.name}`"
              >
                <i class="ph ph-eye" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink
                :to="`/admin/gratitude/${campaign.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${campaign.name}`"
                :title="`Éditer ${campaign.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton :name="campaign.name" :busy="deletion.busy.value" @confirm="deletion.run(campaign)" />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="6"><EmptyState text="Aucune campagne." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des campagnes" />
  </template>
</template>
