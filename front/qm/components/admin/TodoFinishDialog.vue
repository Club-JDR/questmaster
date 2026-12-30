<script setup lang="ts">
/**
 * Before a task is finished: the subtasks left, the tasks of its project it
 * still waits on, and the answer to the member whose message it was made from,
 * filled with the admin's usual one.
 */
import { computed, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { REPLY_MAX, type Todo, type TodoReplySetting } from "../../admin/todos";
import TodoGif from "./TodoGif.vue";
import { LABEL } from "@shared/forms";

const props = defineProps<{
  todo: Todo | null;
  busy: boolean;
  /** What the admin usually answers, once known. */
  usual: TodoReplySetting | null;
}>();
const emit = defineEmits<{ finish: [reply: Schemas["TodoReply"] | null] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const left = computed(() => props.todo?.steps.filter((step) => !step.done) ?? []);
const waiting = computed(() => props.todo?.after.filter((other) => !other.done) ?? []);
const answering = ref(true);
const text = ref("");
const gif = ref(true);
watch(open, (shown) => {
  if (!shown) return;
  answering.value = true;
  text.value = props.usual?.text ?? "";
  gif.value = true;
});

const title = computed(() => {
  if (props.todo?.can_reply) return `Terminer et répondre à ${props.todo.origin_author}`;
  return left.value.length ? "Il reste des sous-tâches" : "Elle attend d'autres tâches";
});
const empty = computed(() => !text.value.trim() && !(gif.value && props.usual?.gif));

function submit(): void {
  const reply = props.todo?.can_reply && answering.value && !empty.value;
  emit("finish", reply ? { text: text.value.trim() || null, gif: gif.value && Boolean(props.usual?.gif) } : null);
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" icon="ph-list-checks">
    <form v-if="todo" class="space-y-3 pt-3" @submit.prevent="submit">
      <div v-if="left.length">
        <p>« {{ todo.title }} » a encore :</p>
        <ul class="list-disc pl-6 py-2">
          <li v-for="step in left" :key="step.id" class="break-words">{{ step.label }}</li>
        </ul>
        <p class="text-sm text-base-content/70">Le journal notera qu'elles n'étaient pas cochées.</p>
      </div>
      <div v-if="waiting.length" data-finish-waiting>
        <p>« {{ todo.title }} » attend encore :</p>
        <ul class="list-disc pl-6 py-2">
          <li v-for="other in waiting" :key="other.id" class="break-words">{{ other.title }}</li>
        </ul>
        <p class="text-sm text-base-content/70">Vous pouvez la terminer avant elles.</p>
      </div>
      <template v-if="todo.can_reply">
        <label class="flex items-center gap-2 cursor-pointer py-1">
          <input v-model="answering" type="checkbox" class="checkbox checkbox-sm" /> Répondre à son message sur Discord
        </label>
        <template v-if="answering">
          <div>
            <label :for="`${id}-text`" :class="LABEL">Message (facultatif)</label>
            <textarea :id="`${id}-text`" v-model="text" class="textarea w-full" rows="2" :maxlength="REPLY_MAX"></textarea>
          </div>
          <div v-if="usual?.gif">
            <label class="flex items-center gap-2 cursor-pointer py-1">
              <input v-model="gif" type="checkbox" class="checkbox checkbox-sm" /> Envoyer {{ usual.gif_url ? "mon GIF" : "le GIF du club" }}
            </label>
            <TodoGif :url="usual.gif" />
          </div>
          <p class="text-sm text-base-content/70">
            {{ empty ? "Sans message ni GIF, rien ne sera envoyé." : "Le bot répond avec votre nom et votre avatar." }}
          </p>
        </template>
      </template>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ left.length || waiting.length ? "Terminer quand même" : "Terminer" }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
