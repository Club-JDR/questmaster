<script setup lang="ts">
/**
 * Accept the rules before acting: the general rules before a first registration, the GMs'
 * before publishing an announcement. Opened when the session asks for them; `accepted` lets the
 * action go on.
 */
import { ref, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { actionError } from "../gameDetails";
import { acceptRules, RULES, type RulesDocument } from "../rules";

const props = defineProps<{ document: RulesDocument }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ accepted: [] }>();

const TEXT: Record<RulesDocument, { why: string; read: string }> = {
  general: {
    why: "Avant de vous inscrire à une partie, lisez le règlement du Club et acceptez-le.",
    read: "Lire le règlement du Club (nouvel onglet)",
  },
  gm: {
    why: "Avant de publier une annonce, lisez le règlement des MJ et acceptez-le.",
    read: "Lire le règlement des MJ (nouvel onglet)",
  },
};

const busy = ref(false);
const error = ref("");
watch(open, (now) => {
  if (now) error.value = "";
});

async function accept(): Promise<void> {
  busy.value = true;
  error.value = "";
  try {
    await acceptRules(props.document);
    open.value = false;
    emit("accepted");
  } catch (error_) {
    error.value = actionError(error_, "Impossible d'enregistrer votre acceptation. Réessayez.", {
      VIEWING_AS: "On n'accepte pas le règlement au nom d'un·e membre en l'incarnant.",
      NOT_FOUND: "Ce règlement n'est plus publié : rechargez la page.",
    });
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="RULES[document].name" icon="ph-scroll">
    <p class="py-2">{{ TEXT[document].why }}</p>
    <p>
      <a :href="RULES[document].path" target="_blank" rel="noopener" class="link">{{ TEXT[document].read }}</a>
    </p>
    <p v-if="error" role="alert" class="text-sm text-error-accent mt-2">{{ error }}</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
      <button type="button" class="btn btn-primary" :disabled="busy" @click="accept">J'accepte le règlement</button>
    </div>
  </ModalDialog>
</template>
