<script setup lang="ts">
/**
 * « Ma réponse »: what the admin usually answers a member whose request is
 * done. Both fields empty, the club's GIF is sent.
 */
import { ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { GIF_URL_MAX, REPLY_MAX, type TodoReplySetting } from "../../admin/todos";
import TodoGif from "./TodoGif.vue";

const props = defineProps<{ usual: TodoReplySetting | null; busy: boolean; error: string }>();
const emit = defineEmits<{ save: [reply: Schemas["TodoReplySettingInput"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const text = ref("");
const gifUrl = ref("");
watch(open, (shown) => {
  if (!shown) return;
  text.value = props.usual?.text ?? "";
  gifUrl.value = props.usual?.gif_url ?? "";
});
const submit = () => emit("save", { text: text.value.trim() || null, gif_url: gifUrl.value.trim() || null });
</script>

<template>
  <ModalDialog v-model:open="open" title="Ma réponse" icon="ph-gif">
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <p>Proposée quand vous terminez une tâche demandée par un membre sur Discord. Chaque admin règle la sienne.</p>
      <div>
        <label :for="`${id}-gif`" class="label text-base-content font-bold">Lien de mon GIF (facultatif)</label>
        <input
          :id="`${id}-gif`"
          v-model="gifUrl"
          type="url"
          class="input w-full"
          pattern="https://.+"
          title="Une adresse qui commence par https://"
          :maxlength="GIF_URL_MAX"
          :aria-describedby="`${id}-gif-help`"
        />
        <p :id="`${id}-gif-help`" class="text-sm text-base-content/70 pt-1">
          De préférence l'adresse de l'image elle-même, qui finit par .gif. Elle commence par https://.
        </p>
        <TodoGif v-if="gifUrl.startsWith('https://')" :url="gifUrl" />
      </div>
      <div>
        <label :for="`${id}-text`" class="label text-base-content font-bold">Mon message (facultatif)</label>
        <textarea :id="`${id}-text`" v-model="text" class="textarea w-full" rows="2" :maxlength="REPLY_MAX"></textarea>
      </div>
      <p v-if="!text.trim() && !gifUrl.trim()" class="text-sm text-base-content/70">Les deux vides : le bot envoie le GIF du club.</p>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
      </div>
    </form>
  </ModalDialog>
</template>
