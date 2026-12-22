<script setup lang="ts">
/**
 * The Discord categories game channels are filed under (`/admin/channels/`,
 * `channel.manage`): their fill level, a recount on Discord, and the
 * auto-provisioning settings (threshold, a name template per game type).
 * Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, ref, watch } from "vue";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import type { SearchSchema } from "@shared/search/query";

import { CATEGORY_TYPE_LABELS, CATEGORY_TYPES } from "../../admin/categories";
import { adminError, matchesSearch, paginate, useDeletion, type ActionStatus } from "../../admin/lists";
import { matchesFilters, useAdminSearch } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { CHANNELS_TOUR } from "../../tours";

type Category = Schemas["Category"];

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-xs text-base-content/70";

const SCHEMA: SearchSchema = {
  text: "l'id de la catégorie",
  fields: [
    {
      key: "type",
      description: "Le type d'annonces qu'elle range",
      kind: "enum",
      values: [
        { value: "oneshot", label: "one-shot", aliases: ["oneshot", "os"] },
        { value: "campaign", label: "campagne", aliases: ["campaign", "campagnes"] },
      ],
    },
  ],
};
const QUICK = CATEGORY_TYPES.map((type) => ({
  label: CATEGORY_TYPE_LABELS[type],
  query: `type:${type === "oneshot" ? "one-shot" : "campagne"}`,
}));
const { page, parsed } = useAdminSearch(() => SCHEMA);
const categories = useResource(() => apiGet("/discord/categories/"));
const settings = useResource(() => apiGet("/discord/category-settings/"));
const shown = computed(() =>
  paginate(
    (categories.data.value ?? []).filter(
      (category) =>
        matchesSearch(parsed.value.text, category.id, category.type, CATEGORY_TYPE_LABELS[category.type]) &&
        matchesFilters(parsed.value, category, { type: (row) => row.type }),
    ),
    page.value,
  ),
);

function almostFull(category: Category): boolean {
  const threshold = settings.data.value?.auto_threshold;
  return threshold !== undefined && category.size >= threshold;
}

const outcome = ref<ActionStatus | null>(null);
const deletion = useDeletion(
  (category: Category) => apiSend("delete", "/discord/categories/{categoryId}/", { categoryId: category.id }),
  categories.refresh,
  { done: "Catégorie supprimée." },
);
// One message above the list: the last action's.
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});

const { busy: recounting, run: runRecount } = useAction();
async function recount(): Promise<void> {
  await runRecount(
    async () => {
      outcome.value = null;
      const { corrections } = await apiSend("post", "/discord/categories/reconcile/", {});
      outcome.value = corrections.length
        ? { ok: true, message: `${corrections.length} catégorie(s) corrigée(s).` }
        : { ok: true, message: "Toutes les catégories étaient déjà à jour." };
      await categories.refresh();
    },
    () => {
      outcome.value = { ok: false, message: "La synchronisation avec Discord a échoué." };
    },
  );
}

// ── Settings ──
const settingsForm = ref({ autoThreshold: 0, templates: {} as Record<string, string> });
watch(settings.data, (loaded) => {
  if (loaded) settingsForm.value = { autoThreshold: loaded.auto_threshold, templates: { ...loaded.name_templates } };
});
const { busy: savingSettings, run: runSettings } = useAction();
const settingsStatus = ref<ActionStatus | null>(null);

const SETTINGS_ERRORS: Record<string, string> = {
  category_auto_threshold: "Le seuil doit être un entier entre 1 et la limite de Discord.",
  auto_threshold: "Le seuil doit être un entier entre 1 et la limite de Discord.",
  ...Object.fromEntries(
    CATEGORY_TYPES.map((type) => [
      type,
      `Le modèle de nom (${CATEGORY_TYPE_LABELS[type]}) ne peut pas être vide et doit contenir « {n} », sans autre accolade.`,
    ]),
  ),
};

async function saveSettings(): Promise<void> {
  await runSettings(
    async () => {
      settingsStatus.value = null;
      const saved = await apiSend(
        "patch",
        "/discord/category-settings/",
        {},
        { auto_threshold: settingsForm.value.autoThreshold, name_templates: settingsForm.value.templates },
      );
      settings.data.value = saved;
      settingsStatus.value = { ok: true, message: "Paramètres des catégories mis à jour." };
    },
    async (error) => {
      const message = adminError(error, SETTINGS_ERRORS, "L'enregistrement des paramètres a échoué.");
      settingsStatus.value = { ok: false, message };
      // Show what is stored.
      if (error instanceof ApiError) await settings.refresh();
    },
  );
}
</script>

<template>
  <PageTour :steps="CHANNELS_TOUR" :ready="!!categories.data.value" />
  <AdminPageHeader title="Catégories (salons)" icon="ph-hash">
    <button type="button" data-tour="channels-recount" class="btn btn-outline btn-sm gap-1" :disabled="recounting" @click="recount">
      <i class="ph ph-arrows-clockwise" aria-hidden="true"></i> Recompter les salons
    </button>
    <RouterLink to="/admin/channels/new" data-tour="channels-new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle catégorie
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar placeholder="ID… ou type:campagne" :schema="SCHEMA" :quick="QUICK" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="categories.state.value" :retry="categories.load" loading="Chargement des catégories…" failed="Impossible de charger les catégories.">
    <!-- A few categories. -->
    <template v-if="!categories.data.value" #skeleton>
      <SkeletonTable :rows="4" />
    </template>
  </LoadStatus>
  <template v-if="categories.data.value">
    <div data-tour="channels-list" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Type</th>
            <th scope="col">Taille</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="category in shown.items" :key="category.id">
            <td class="font-mono text-xs">{{ category.id }}</td>
            <td>
              <span class="badge badge-outline">{{ CATEGORY_TYPE_LABELS[category.type] }}</span>
            </td>
            <td>
              {{ category.size }}
              <span
                v-if="almostFull(category)"
                class="badge badge-warning badge-sm gap-1 ml-1"
                :title="`Proche de la limite Discord (${settings.data.value?.channel_limit})`"
              >
                <i class="ph ph-warning" aria-hidden="true"></i> Presque pleine
              </span>
            </td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/channels/${category.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer la catégorie ${category.id}`"
                :title="`Éditer la catégorie ${category.id}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton
                :name="`la catégorie ${category.id}`"
                question="Ne plus suivre cette catégorie ? Elle reste sur Discord."
                :busy="deletion.busy.value"
                @confirm="deletion.run(category)"
              />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="4" class="text-center text-base-content/70 py-6">Aucune catégorie.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des catégories" />
  </template>

  <section data-tour="channels-settings" class="card bg-base-100 mt-6" aria-labelledby="category-settings">
    <form id="category-settings-form" class="card-body space-y-4" @submit.prevent="saveSettings">
      <h2 id="category-settings" class="font-semibold text-base flex items-center gap-2">
        <i class="ph ph-gear" aria-hidden="true"></i> Paramètres des catégories
      </h2>
      <LoadStatus :state="settings.state.value" :retry="settings.load" loading="Chargement des paramètres…" failed="Impossible de charger les paramètres.">
        <!-- The threshold, the two name templates, the save button. -->
        <template v-if="!settings.data.value" #skeleton>
          <div class="space-y-4">
            <div class="flex flex-col gap-1 max-w-xs">
              <SkeletonField />
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-full"></span></span>
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-2/3"></span></span>
            </div>
            <div class="grid gap-4 sm:grid-cols-2">
              <SkeletonField />
              <SkeletonField />
            </div>
            <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-3/4"></span></span>
            <div class="flex justify-end"><div class="skeleton h-10 w-28"></div></div>
          </div>
        </template>
      </LoadStatus>
      <template v-if="settings.data.value">
        <div class="flex flex-col gap-1 max-w-xs">
          <label for="auto_threshold" :class="LABEL">Seuil d'auto-création</label>
          <input
            id="auto_threshold"
            v-model.number="settingsForm.autoThreshold"
            type="number"
            min="1"
            :max="settings.data.value.channel_limit"
            class="input input-bordered w-full font-mono"
            aria-describedby="auto_threshold_help"
            required
          />
          <span id="auto_threshold_help" :class="HINT">
            Une nouvelle catégorie est créée automatiquement quand toutes les catégories d'un type atteignent ce
            nombre de salons (max {{ settings.data.value.channel_limit }}).
          </span>
        </div>
        <div class="grid gap-4 sm:grid-cols-2">
          <div v-for="type in CATEGORY_TYPES" :key="type" class="flex flex-col gap-1">
            <label :for="`template_${type}`" :class="LABEL">Modèle de nom — {{ CATEGORY_TYPE_LABELS[type] }}</label>
            <input
              :id="`template_${type}`"
              v-model="settingsForm.templates[type]"
              type="text"
              class="input input-bordered w-full font-mono"
              aria-describedby="template_help"
              required
              autocomplete="off"
            />
          </div>
        </div>
        <span id="template_help" :class="HINT">
          Le marqueur <span class="font-mono">{n}</span> est remplacé par le numéro de séquence de la catégorie (ex.
          <span class="font-mono">🎲 CAMPAGNES {n} 📖</span>).
        </span>
        <AdminActionStatus :status="settingsStatus" />
        <div class="flex justify-end">
          <button type="submit" class="btn btn-primary" :disabled="savingSettings">Enregistrer</button>
        </div>
      </template>
    </form>
  </section>
</template>
