<script setup lang="ts">
/**
 * Messages sent to Discord from the admin (`/admin/discord/`, `discord.send`):
 * the channels they may go to, and the sent messages grouped by channel
 * (searched by text, what they hold and channel, paginated by the API). Deleting a message deletes it on
 * Discord too. Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useResource } from "@shared/composables/useResource";
import { fromNaiveUtc, toParisInput } from "@shared/format";
import { clausesOf, type SearchSchema } from "@shared/search/query";

import { messagePreview, type DiscordMessage } from "../../admin/discordMessages";
import { ADMIN_PAGE_SIZE, useDeletion, type ActionStatus } from "../../admin/lists";
import { compactQuery, useAdminSearch, valueParam } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { DISCORD_MESSAGES_TOUR } from "../../tours";

type PostChannel = Schemas["PostChannel"];

const channels = useResource(() => apiGet("/discord/channels/"));

// ── Search: the text, `type:` (what the message holds, `-type:` what it lacks) and `salon:` ──
const schema = computed<SearchSchema>(() => ({
  text: "le contenu et les embeds",
  fields: [
    {
      key: "type",
      aliases: ["forme", "contient"],
      description: "Ce que le message contient (-type: ce qu'il n'a pas)",
      kind: "enum",
      multiple: false,
      values: [
        { value: "content", label: "texte", aliases: ["contenu", "text"] },
        { value: "embeds", label: "embed", aliases: ["embeds", "integre"] },
        { value: "buttons", label: "boutons", aliases: ["bouton", "buttons", "liens"] },
      ],
    },
    {
      key: "salon",
      aliases: ["canal", "channel"],
      description: "Le salon où il a été envoyé",
      kind: "enum",
      multiple: false,
      negatable: false,
      values: (channels.data.value ?? []).map((channel) => ({ value: channel.channel_id, label: channel.label })),
    },
  ],
}));
const QUICK = [
  { label: "Avec embed", query: "type:embed" },
  { label: "Texte seul", query: "type:texte -type:embed -type:boutons" },
  { label: "Avec boutons", query: "type:boutons" },
];
const { page, parsed } = useAdminSearch(() => schema.value);
const query = computed(() => {
  const asked = parsed.value;
  const parts = clausesOf(asked, "type");
  return {
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
    search: asked.text || undefined,
    channel_id: valueParam(asked, "salon"),
    with: parts.filter((clause) => !clause.negated).map((clause) => clause.values[0]!),
    without: parts.filter((clause) => clause.negated).map((clause) => clause.values[0]!),
  };
});
const messages = useResource(() => apiGet("/discord/messages/", {}, compactQuery(query.value)), { immediate: false });
// A channel is named, so the list waits for them (else it would load unfiltered first).
watch(
  [() => channels.state.value !== "loading", () => JSON.stringify(query.value)],
  ([loaded]) => {
    if (loaded) void messages.load();
  },
  { immediate: true },
);

/** The page's messages by channel, in the list's order. */
const groups = computed(() => {
  const byLabel = new Map<string, DiscordMessage[]>();
  for (const message of messages.data.value?.items ?? []) {
    const label = message.channel_label || "Salon inconnu";
    byLabel.set(label, [...(byLabel.get(label) ?? []), message]);
  }
  return [...byLabel];
});

function sentAt(message: DiscordMessage): string {
  return message.sent_at ? toParisInput(fromNaiveUtc(message.sent_at)).replace("T", " ") : "—";
}

function preview(message: DiscordMessage): string {
  const text = messagePreview(message);
  return text.length > 80 ? `${text.slice(0, 77)}...` : text;
}

const outcome = ref<ActionStatus | null>(null);
const channelRemoval = useDeletion(
  (channel: PostChannel) => apiSend("delete", "/discord/channels/{channelId}/", { channelId: channel.channel_id }),
  channels.refresh,
  { done: "Salon retiré." },
);
const messageDeletion = useDeletion(
  (message: DiscordMessage) => apiSend("delete", "/discord/messages/{messageId}/", { messageId: message.id }),
  messages.refresh,
  { done: "Message supprimé.", failed: "La suppression a échoué (Discord a refusé ?)." },
);
// One message above the page: the last action's.
for (const deletion of [channelRemoval, messageDeletion]) {
  watch(deletion.status, (status) => {
    if (status) outcome.value = status;
  });
}
</script>

<template>
  <PageTour :steps="DISCORD_MESSAGES_TOUR" :ready="!!channels.data.value && !!messages.data.value" />
  <AdminPageHeader title="Messages Discord" icon="ph-paper-plane-tilt">
    <RouterLink to="/admin/discord/channels/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Ajouter un salon
    </RouterLink>
    <RouterLink to="/admin/discord/compose" data-tour="discord-compose" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Composer un message
    </RouterLink>
  </AdminPageHeader>
  <AdminActionStatus :status="outcome" />

  <h2 data-tour="discord-channels" class="font-semibold text-base mb-2">Salons de publication</h2>
  <LoadStatus :state="channels.state.value" :retry="channels.load" loading="Chargement des salons…" failed="Impossible de charger les salons.">
    <!-- A few channels, compact rows (table-sm). -->
    <template v-if="!channels.data.value" #skeleton>
      <SkeletonTable small :rows="2" :columns="3" class="mb-6" />
    </template>
  </LoadStatus>
  <div v-if="channels.data.value" class="card bg-base-100 overflow-x-auto mb-6">
    <table class="table table-sm">
      <thead>
        <tr>
          <th scope="col">Nom</th>
          <th scope="col">ID du salon</th>
          <th scope="col" class="text-right">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="channel in channels.data.value" :key="channel.channel_id">
          <td>{{ channel.label }}</td>
          <td class="font-mono text-xs">{{ channel.channel_id }}</td>
          <td class="text-right">
            <DeleteButton
              :name="`le salon ${channel.label}`"
              question="Retirer ce salon ? Les messages déjà envoyés restent."
              :busy="channelRemoval.busy.value"
              @confirm="channelRemoval.run(channel)"
            />
          </td>
        </tr>
        <tr v-if="!channels.data.value.length">
          <td colspan="3"><EmptyState text="Aucun salon de publication. Ajoutez-en un pour pouvoir composer un message." /></td>
        </tr>
      </tbody>
    </table>
  </div>

  <h2 data-tour="discord-sent" class="font-semibold text-base mb-2">Messages envoyés</h2>
  <AdminSearchBar placeholder="Titre, contenu… ou type:embed salon:…" :schema="schema" :quick="QUICK" />
  <LoadStatus :state="messages.state.value" :retry="messages.load" loading="Chargement des messages…" failed="Impossible de charger les messages.">
    <!-- A channel's messages. -->
    <template v-if="!messages.data.value" #skeleton>
      <SkeletonTable :rows="6" :columns="4" class="mb-4" />
    </template>
  </LoadStatus>
  <template v-if="messages.data.value">
    <div v-for="[label, items] in groups" :key="label" class="card bg-base-100 overflow-x-auto mb-4">
      <table class="table table-zebra">
        <caption class="text-left font-semibold text-sm px-4 pt-3">
          <i class="ph ph-hash" aria-hidden="true"></i> {{ label }}
        </caption>
        <thead>
          <tr>
            <th scope="col">Envoyé le</th>
            <th scope="col">Type</th>
            <th scope="col">Aperçu</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="message in items" :key="message.id">
            <td class="whitespace-nowrap text-sm">{{ sentAt(message) }}</td>
            <td>
              <span v-if="message.embeds.length" class="badge badge-info badge-sm">Embed</span>
              <span v-else class="badge badge-sm">Texte</span>
            </td>
            <td class="max-w-xs truncate">{{ preview(message) }}</td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/discord/${message.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer le message du ${sentAt(message)}`"
                :title="`Éditer le message du ${sentAt(message)}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton
                :name="`le message du ${sentAt(message)}`"
                question="Supprimer ce message (aussi sur Discord) ?"
                :busy="messageDeletion.busy.value"
                @confirm="messageDeletion.run(message)"
              />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="!groups.length" class="card bg-base-100 p-4 text-sm text-base-content/70">
      Aucun message envoyé.
    </div>
    <AdminPager
      :page="messages.data.value.page"
      :pages="messages.data.value.pages"
      :total="messages.data.value.total"
      label="Pages des messages"
    />
  </template>
</template>
