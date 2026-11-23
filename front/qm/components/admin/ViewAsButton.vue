<script setup lang="ts">
/**
 * "Incarner": view the site as a member (admins only, never oneself, not from
 * inside a view-as). Confirms first; a refusal is worded by its code.
 */
import { computed, ref } from "vue";

import { ApiError } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useSession, viewAs } from "@shared/composables/useSession";

import { mayLeave } from "../../unsaved";

const props = withDefaults(defineProps<{ userId: string; name: string; labelled?: boolean }>(), {
  labelled: false,
});

const { session } = useSession();
const shown = computed(() => {
  const user = session.user;
  return !!user && user.is_admin && !user.impersonator && user.id !== props.userId;
});

const open = ref(false);
const busy = ref(false);
const error = ref<string | null>(null);

const REFUSALS: Record<string, string> = {
  ALREADY_IMPERSONATING: "Vous incarnez déjà un autre utilisateur.",
  NOT_FOUND: "Utilisateur introuvable.",
  ADMIN_REQUIRED: "Seuls les administrateurs peuvent incarner un utilisateur.",
};

async function confirm(): Promise<void> {
  if (busy.value || !(await mayLeave())) return;
  busy.value = true;
  error.value = null;
  try {
    await viewAs(props.userId);
  } catch (failure) {
    const code = failure instanceof ApiError ? failure.code : "";
    error.value = REFUSALS[code] ?? "L'incarnation a échoué : reconnectez-vous puis réessayez.";
    busy.value = false;
  }
}
</script>

<template>
  <template v-if="shown">
    <button
      type="button"
      :class="labelled ? 'btn btn-ghost btn-sm gap-1' : 'btn btn-ghost btn-xs'"
      :aria-label="labelled ? undefined : `Incarner ${name}`"
      :title="`Incarner ${name}`"
      @click="open = true"
    >
      <i class="ph ph-eye" aria-hidden="true"></i><template v-if="labelled"> Incarner</template>
    </button>
    <ModalDialog v-model:open="open" :title="`Incarner ${name}`" icon="ph-eye">
      <p class="py-4 text-left whitespace-normal">
        Vous verrez le site comme {{ name }} et agirez en son nom ; vos actions sont journalisées sous votre identité
        réelle. « Revenir à mon compte » y met fin.
      </p>
      <p v-if="error" role="alert" class="text-sm text-error-accent text-left whitespace-normal">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="button" class="btn btn-primary" :disabled="busy" @click="confirm">Incarner</button>
      </div>
    </ModalDialog>
  </template>
</template>
