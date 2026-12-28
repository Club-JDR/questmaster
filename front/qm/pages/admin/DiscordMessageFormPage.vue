<script setup lang="ts">
/**
 * Compose a Discord message, or edit a sent one (`/admin/discord/compose`,
 * `/admin/discord/<id>/edit`, `discord.send`): channel, content, up to ten
 * embeds and five link buttons, with a live preview. The channel is any text channel
 * of the server but the games' own, by category, as the scheduler last read them
 * (« Relire » for one created since). Editing may move the message to another channel,
 * or keep its own even when no longer listed. Sending calls Discord at once.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import {
  blankEmbed,
  embedHasContent,
  MAX_BUTTONS,
  MAX_EMBEDS,
  MESSAGE_ERRORS,
  messageBody,
  toMessageForm,
} from "../../admin/discordMessages";
import { byCategory, useDiscordDirectory } from "../../admin/discordDirectory";
import { adminError } from "../../admin/lists";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DiscordDirectoryStatus from "../../components/admin/DiscordDirectoryStatus.vue";
import { flashOnNextPage } from "../../flash";
import { useUnsavedGuard } from "../../unsaved";
import { LABEL } from "@shared/forms";

const OPTIONAL = "font-normal text-xs text-base-content/70";
const LIST = "/admin/discord/";

const route = useRoute();
const router = useRouter();
const messageId = computed(() => (route.params.id ? Number(route.params.id) : null));

const page = useResource(async () => {
  const [channels, message] = await Promise.all([
    apiGet("/discord/channels/"),
    messageId.value === null ? null : apiGet("/discord/messages/{messageId}/", { messageId: messageId.value }),
  ]);
  return { channels, message };
});
const form = ref(toMessageForm(null));
const { saved: markSaved } = useUnsavedGuard(() => form.value);
const channels = ref<Schemas["PostChannel"][]>([]);
watch(page.data, (loaded) => {
  if (!loaded) return;
  channels.value = loaded.channels;
  form.value = toMessageForm(loaded.message);
  markSaved();
});

const channelGroups = computed(() => byCategory(channels.value));
/** An edited message's own channel, no longer listed (a game's, or gone): it may stay there. */
const ownChannel = computed(() => {
  const message = page.data.value?.message;
  if (!message || channels.value.some((channel) => channel.channel_id === message.channel_id)) return null;
  return { id: message.channel_id, label: `#${message.channel_label || "salon inconnu"} (salon actuel)` };
});

const { directory, asking, failed, reread } = useDiscordDirectory();
async function rereadChannels(): Promise<void> {
  await reread();
  try {
    channels.value = await apiGet("/discord/channels/");
  } catch {
    // The list stays as it was; the status line says when it was read.
  }
}

function addEmbed(): void {
  if (form.value.embeds.length < MAX_EMBEDS) form.value.embeds.push(blankEmbed());
}
function addButton(): void {
  if (form.value.buttons.length < MAX_BUTTONS) form.value.buttons.push({ label: "", url: "" });
}

const previewEmbeds = computed(() => form.value.embeds.filter(embedHasContent));
const previewButtons = computed(() => form.value.buttons.filter((button) => button.label.trim() && button.url.trim()));
const previewEmpty = computed(
  () => !form.value.content.trim() && !previewEmbeds.value.length && !previewButtons.value.length,
);

const { busy, run } = useAction();
const error = ref<string | null>(null);
async function submit(): Promise<void> {
  await run(
    async () => {
      error.value = null;
      const body = messageBody(form.value);
      if (messageId.value === null) await apiSend("post", "/discord/messages/", {}, body);
      else await apiSend("put", "/discord/messages/{messageId}/", { messageId: messageId.value }, body);
      markSaved();
      flashOnNextPage({ category: "success", message: messageId.value === null ? "Message envoyé." : "Message mis à jour." });
      await router.push(LIST);
    },
    (failure) => {
      error.value =
        failure instanceof ApiError && failure.code === "DISCORD_API_ERROR"
          ? "Discord a refusé le message : vérifiez le salon et les permissions du bot."
          : adminError(failure, MESSAGE_ERRORS, "Les informations saisies sont invalides.");
    },
  );
}
</script>

<template>
  <AdminPageHeader :title="messageId === null ? 'Composer un message' : 'Éditer le message'" icon="ph-paper-plane-tilt" />
  <LoadStatus :state="page.state.value" :retry="page.load" not-found="Message introuvable." failed="Impossible de charger le message.">
    <!-- The compose card (channel, text, embeds, buttons, footer) and the preview beside it. -->
    <template v-if="!page.data.value" #skeleton>
      <div class="grid gap-4 lg:grid-cols-2 items-start">
        <div class="card bg-base-100">
          <div class="card-body space-y-3">
            <SkeletonField />
            <SkeletonField shape="textarea" />
            <div v-for="index in 2" :key="index" class="space-y-2">
              <span class="block text-sm mb-0.5"><span class="skeleton inline-block align-middle h-4 w-24"></span></span>
              <div class="skeleton h-8 w-40"></div>
            </div>
            <div></div>
            <div class="flex justify-end gap-2 pt-2">
              <div class="skeleton h-10 w-20"></div>
              <div class="skeleton h-10 w-28"></div>
            </div>
          </div>
        </div>
        <div class="card bg-base-100">
          <div class="card-body">
            <div class="text-base mb-1"><span class="skeleton inline-block align-middle h-4 w-20"></span></div>
            <div class="skeleton h-24 w-full"></div>
          </div>
        </div>
      </div>
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <div class="grid gap-4 lg:grid-cols-2 items-start">
      <div class="card bg-base-100">
        <form id="compose-form" class="card-body space-y-3" @submit.prevent="submit">
          <div class="flex flex-col gap-1">
            <label for="channel" :class="LABEL">Salon</label>
            <select
              id="channel"
              v-model="form.channelId"
              class="select select-bordered w-full"
              required
              :aria-describedby="messageId !== null ? 'channel_help' : undefined"
            >
              <option value=""></option>
              <option v-if="ownChannel" :value="ownChannel.id">{{ ownChannel.label }}</option>
              <template v-for="[category, items] in channelGroups" :key="category">
                <optgroup v-if="category" :label="category">
                  <option v-for="channel in items" :key="channel.channel_id" :value="channel.channel_id">#{{ channel.label }}</option>
                </optgroup>
                <template v-else>
                  <option v-for="channel in items" :key="channel.channel_id" :value="channel.channel_id">#{{ channel.label }}</option>
                </template>
              </template>
            </select>
            <DiscordDirectoryStatus :directory="directory.data.value" :asking="asking" :failed="failed" :typed="false" @reread="rereadChannels" />
            <span v-if="messageId !== null" id="channel_help" class="text-xs text-base-content/70">
              Changer de salon renvoie le message dans le nouveau salon et supprime l'ancien.
            </span>
          </div>
          <div class="flex flex-col gap-1">
            <label for="content" :class="LABEL">Contenu <span :class="OPTIONAL">(optionnel si embed)</span></label>
            <textarea id="content" v-model="form.content" rows="4" maxlength="2000" class="textarea textarea-bordered w-full"></textarea>
          </div>

          <div class="space-y-3 pt-2 border-t border-base-300">
            <h2 :class="LABEL">Embeds</h2>
            <fieldset
              v-for="(embed, index) in form.embeds"
              :key="index"
              class="rounded-box border border-base-300 p-3 space-y-2"
            >
              <legend class="flex items-center justify-between w-full font-semibold text-sm">
                <span>Embed {{ index + 1 }}</span>
                <button
                  type="button"
                  class="btn btn-ghost btn-xs text-error-accent"
                  :aria-label="`Supprimer l'embed ${index + 1}`"
                  @click="form.embeds.splice(index, 1)"
                >
                  <i class="ph ph-trash" aria-hidden="true"></i>
                </button>
              </legend>
              <label class="flex flex-col gap-1">
                <span :class="LABEL">Titre</span>
                <input v-model="embed.title" type="text" maxlength="256" class="input input-bordered input-sm w-full" />
              </label>
              <label class="flex flex-col gap-1">
                <span :class="LABEL">Description</span>
                <textarea
                  v-model="embed.description"
                  rows="4"
                  maxlength="4096"
                  class="textarea textarea-bordered textarea-sm w-full"
                ></textarea>
              </label>
              <div class="flex flex-wrap gap-4">
                <label class="flex flex-col gap-1">
                  <span :class="LABEL">Couleur</span>
                  <input v-model="embed.color" type="color" class="h-9 w-16 p-0 border-none cursor-pointer bg-transparent" />
                </label>
                <label class="flex flex-col gap-1 grow">
                  <span :class="LABEL">Pied de page <span :class="OPTIONAL">(optionnel)</span></span>
                  <input v-model="embed.footer" type="text" maxlength="2048" class="input input-bordered input-sm w-full" />
                </label>
              </div>
              <label class="flex flex-col gap-1">
                <span :class="LABEL">Image (URL) <span :class="OPTIONAL">(optionnel)</span></span>
                <input v-model="embed.imageUrl" type="url" class="input input-bordered input-sm w-full" />
              </label>
            </fieldset>
            <button
              type="button"
              class="btn btn-sm btn-outline gap-1"
              :disabled="form.embeds.length >= MAX_EMBEDS"
              @click="addEmbed"
            >
              <i class="ph ph-plus" aria-hidden="true"></i> Ajouter un embed
            </button>
          </div>

          <div class="space-y-2 pt-2 border-t border-base-300">
            <h2 :class="LABEL">Boutons (liens)</h2>
            <div v-for="(button, index) in form.buttons" :key="index" class="flex items-end gap-2">
              <label class="flex flex-col gap-1 grow">
                <span :class="LABEL">Libellé</span>
                <input v-model="button.label" type="text" maxlength="80" class="input input-bordered input-sm w-full" />
              </label>
              <label class="flex flex-col gap-1 grow">
                <span :class="LABEL">URL</span>
                <input v-model="button.url" type="url" class="input input-bordered input-sm w-full" />
              </label>
              <button
                type="button"
                class="btn btn-ghost btn-sm text-error-accent"
                :aria-label="`Supprimer le bouton ${index + 1}`"
                @click="form.buttons.splice(index, 1)"
              >
                <i class="ph ph-trash" aria-hidden="true"></i>
              </button>
            </div>
            <button
              type="button"
              class="btn btn-sm btn-outline gap-1"
              :disabled="form.buttons.length >= MAX_BUTTONS"
              @click="addButton"
            >
              <i class="ph ph-plus" aria-hidden="true"></i> Ajouter un bouton
            </button>
          </div>

          <AdminFormFooter
            :error="error"
            :busy="busy"
            :cancel="LIST"
            :submit="messageId === null ? 'Envoyer' : 'Enregistrer'"
          />
        </form>
      </div>

      <div class="card bg-base-100 lg:sticky lg:top-4">
        <div class="card-body">
          <h2 class="font-semibold text-base mb-1">Aperçu</h2>
          <div class="rounded-box bg-base-200 p-4 space-y-2 text-sm" aria-hidden="true">
            <div v-if="form.content.trim()" class="whitespace-pre-wrap">{{ form.content }}</div>
            <div
              v-for="(embed, index) in previewEmbeds"
              :key="index"
              class="rounded bg-base-100 p-3 border-l-4"
              :style="{ borderLeftColor: embed.color }"
            >
              <div v-if="embed.title.trim()" class="font-semibold">{{ embed.title }}</div>
              <div v-if="embed.description.trim()" class="whitespace-pre-wrap">{{ embed.description }}</div>
              <img v-if="embed.imageUrl.trim()" :src="embed.imageUrl" alt="" class="rounded mt-2 max-h-48" />
              <div v-if="embed.footer.trim()" class="text-xs text-base-content/70 mt-2">{{ embed.footer }}</div>
            </div>
            <div v-if="previewButtons.length" class="flex flex-wrap gap-2 pt-1">
              <span v-for="(button, index) in previewButtons" :key="index" class="btn btn-sm no-animation">{{
                button.label
              }}</span>
            </div>
            <EmptyState v-if="previewEmpty" section text="Rien à prévisualiser pour le moment." />
          </div>
        </div>
      </div>
    </div>
  </template>
</template>
