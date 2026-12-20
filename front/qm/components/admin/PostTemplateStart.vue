<script setup lang="ts">
/**
 * Start a new article from a template (`/admin/site/posts/new`): the template and the month it
 * is about fill the form; nothing is saved. Absent while there is no template.
 */
import { computed, ref, useId, watch } from "vue";

import { apiGet } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import type { ActionStatus } from "../../admin/lists";
import { monthChoices, type SitePostFilled, TEMPLATES_PATH } from "../../admin/postTemplates";
import AdminActionStatus from "./AdminActionStatus.vue";

const emit = defineEmits<{ filled: [values: SitePostFilled] }>();

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const headingId = useId();
const hintId = useId();

const templates = useResource(() => apiGet("/site/post-templates/"));
const months = monthChoices();
const templateId = ref<number | null>(null);
const month = ref(months[0]!.value);
const chosen = computed(() => templates.data.value?.find((template) => template.id === templateId.value) ?? null);

// The monthly news tells the month before; another article, the current one.
watch(chosen, (template) => {
  if (template) month.value = months[template.monthly ? 1 : 0]!.value;
});

const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

async function fill(): Promise<void> {
  const template = chosen.value;
  if (!template) return;
  await run(
    async () => {
      outcome.value = null;
      emit("filled", await apiGet("/site/post-templates/{id}/filled/", { id: template.id }, { month: month.value }));
      outcome.value = {
        ok: true,
        message: `Article rempli avec le modèle « ${template.name} ». Rien n'est enregistré : relisez-le d'abord.`,
      };
    },
    () => {
      outcome.value = { ok: false, message: "Impossible de remplir l'article avec ce modèle." };
    },
  );
}
</script>

<template>
  <section v-if="templates.data.value?.length" class="card bg-base-100 mb-4" :aria-labelledby="headingId">
    <form class="card-body gap-3" @submit.prevent="fill">
      <h2 :id="headingId" class="card-title text-lg">Partir d'un modèle</h2>
      <div class="flex flex-wrap items-end gap-3">
        <div class="flex flex-col gap-1 grow max-w-sm">
          <label for="template" :class="LABEL">Modèle</label>
          <select id="template" v-model="templateId" class="select w-full" required>
            <option :value="null" disabled>Choisir un modèle</option>
            <option v-for="template in templates.data.value" :key="template.id" :value="template.id">
              {{ template.name }}
            </option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="template-month" :class="LABEL">Mois raconté</label>
          <select id="template-month" v-model="month" class="select w-full">
            <option v-for="choice in months" :key="choice.value" :value="choice.value">{{ choice.label }}</option>
          </select>
        </div>
        <button type="submit" class="btn" :disabled="busy || !chosen" :aria-describedby="hintId">Remplir l'article</button>
      </div>
      <p :id="hintId" class="text-sm text-base-content/70">
        Le texte, les images et le référencement du modèle remplacent ce qui est déjà saisi.
        <RouterLink :to="TEMPLATES_PATH" class="link">Gérer les modèles</RouterLink>
      </p>
      <AdminActionStatus :status="outcome" />
    </form>
  </section>
</template>
