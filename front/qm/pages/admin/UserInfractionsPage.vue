<script setup lang="ts">
/**
 * A member's moderation history (`/admin/infractions/user/<id>`,
 * `moderation.manage`), and a new infraction against them, issued by the
 * caller. A Discord id stays a string. Its guided tour has its button only
 * (the page depends on the member). From a task (`?tache=<id>`, its « Sanctionner »), the new
 * infraction comes from it, in its moderation post.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import {
  INFRACTION_ERRORS,
  infractionBody,
  toInfractionForm,
  type Infraction,
} from "../../admin/infractions";
import { adminError, useDeletion, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import InfractionFields from "../../components/admin/InfractionFields.vue";
import InfractionsTable from "../../components/admin/InfractionsTable.vue";
import { MEMBER_MODERATION_TOUR } from "../../tours";
import { useUnsavedGuard } from "../../unsaved";

const route = useRoute();
const router = useRouter();
const userId = computed(() => String(route.params.id));

const page = useResource(async () => {
  const infractions = await apiGet("/users/{userId}/infractions/", { userId: userId.value });
  try {
    const { name } = await apiGet("/users/{userId}/", { userId: userId.value });
    return { name, infractions, deleted: false };
  } catch (error) {
    // A deleted account: its infractions are all that is left.
    const [last] = infractions;
    if (!last || !(error instanceof ApiError && error.status === 404)) throw error;
    return { name: last.user.name, infractions, deleted: true };
  }
});
const title = computed(() => (page.data.value ? `Infractions de ${page.data.value.name}` : "Infractions"));

/** The task the infraction comes from, its « Sanctionner ». */
const fromTask = computed(() => (/^\d+$/.test(String(route.query.tache ?? "")) ? Number(route.query.tache) : null));
const form = ref(toInfractionForm(null, fromTask.value));
const { saved: markSaved } = useUnsavedGuard(() => form.value);
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

async function create(): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      await apiSend("post", "/users/{userId}/infractions/", { userId: userId.value }, infractionBody(form.value));
      outcome.value = { ok: true, message: "Infraction enregistrée." };
      form.value = toInfractionForm(null);
      markSaved();
      if (fromTask.value) await router.replace({ query: {} });
      await page.refresh();
    },
    (error) => {
      outcome.value = { ok: false, message: adminError(error, INFRACTION_ERRORS, "Les informations saisies sont invalides.") };
    },
  );
}

const deletion = useDeletion(
  (infraction: Infraction) => apiSend("delete", "/infractions/{infractionId}/", { infractionId: infraction.id }),
  page.refresh,
  { done: "Infraction supprimée." },
);
// One message above the page: the last action's.
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});
</script>

<template>
  <PageTour :steps="MEMBER_MODERATION_TOUR" :ready="!!page.data.value" />
  <AdminPageHeader :title="title" icon="ph-warning-octagon" />
  <RouterLink to="/admin/infractions/" class="btn btn-ghost btn-sm gap-1 mb-4">
    <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir à la modération
  </RouterLink>
  <LoadStatus :state="page.state.value" :retry="page.load" loading="Chargement des infractions…" not-found="Utilisateur introuvable." failed="Impossible de charger les infractions.">
    <!-- The "Nouvelle infraction" card (InfractionFields), then the member's infractions. -->
    <template v-if="!page.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'textarea', 'input', 'input']" footer="submit" class="mb-6">
        <template #title>
          <div class="card-title text-base"><span class="skeleton inline-block align-middle h-4 w-40"></span></div>
        </template>
      </SkeletonForm>
      <SkeletonTable small :rows="4" :columns="6" />
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <AdminActionStatus :status="outcome" />
    <p v-if="page.data.value.deleted" class="mb-4">
      Ce compte a été supprimé ; ses infractions sont conservées.
    </p>
    <div v-else class="card bg-base-100 mb-6 max-w-xl">
      <form id="new-infraction" class="card-body space-y-3" @submit.prevent="create">
        <h2 class="card-title text-base">
          <i class="ph ph-plus-circle" aria-hidden="true"></i> Nouvelle infraction
        </h2>
        <InfractionFields v-model="form" :user-id="userId" :member-id="userId" />
        <div class="flex justify-end pt-2">
          <button type="submit" data-tour="infraction-save" class="btn btn-primary gap-1" :disabled="busy">
            <i class="ph ph-plus" aria-hidden="true"></i> Enregistrer
          </button>
        </div>
      </form>
    </div>
    <InfractionsTable
      data-tour="infraction-history"
      :infractions="page.data.value.infractions" :busy="deletion.busy.value" @delete="deletion.run" />
  </template>
</template>
