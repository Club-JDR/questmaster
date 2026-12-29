<script setup lang="ts">
/**
 * The admins choose where a delegate of `discord.send` (or an article's writer who is no
 * admin) may post as the bot: the channels an admin may post in, ticked by category. The
 * admins themselves post anywhere. Saved as a whole; `error` says a refusal.
 */
import { computed, ref, watch } from "vue";

import { type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { byCategory } from "../../admin/discordDirectory";

const props = defineProps<{ channels: Schemas["PostChannel"][]; busy: boolean; error: string }>();
const emit = defineEmits<{ save: [channelIds: string[]] }>();
const open = defineModel<boolean>("open", { required: true });

const picked = ref<string[]>([]);
watch(
  open,
  (opened) => {
    if (opened) picked.value = props.channels.filter((channel) => channel.delegates).map((channel) => channel.channel_id);
  },
  { immediate: true },
);
const groups = computed(() => byCategory(props.channels));
</script>

<template>
  <ModalDialog v-model:open="open" title="Salons des personnes déléguées" icon="ph-users-three">
    <form class="space-y-3 pt-3" @submit.prevent="emit('save', picked)">
      <p>
        Les admins écrivent dans tous ces salons. Une personne déléguée (« Envoyer des messages Discord » sans être admin)
        n'écrit que dans ceux cochés, et n'annonce ses articles que là.
      </p>
      <div v-if="channels.length" class="max-h-80 overflow-y-auto space-y-2">
        <fieldset v-for="[category, items] in groups" :key="category">
          <legend class="text-sm font-semibold">{{ category || "Sans catégorie" }}</legend>
          <ul>
            <li v-for="channel in items" :key="channel.channel_id">
              <label class="flex items-center gap-2 py-1 cursor-pointer text-sm">
                <input v-model="picked" type="checkbox" class="checkbox checkbox-sm" :value="channel.channel_id" />
                <span>#{{ channel.label }}</span>
              </label>
            </li>
          </ul>
        </fieldset>
      </div>
      <EmptyState v-else section text="Aucun salon lu : relisez les salons Discord dans les paramètres." />
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
      </div>
    </form>
  </ModalDialog>
</template>
