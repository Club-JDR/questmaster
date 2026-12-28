<script setup lang="ts">
/**
 * Edit an infraction (`/admin/infractions/<id>/edit`, `moderation.manage`):
 * the warned member and the moderator stay; saving goes back to the member's
 * history.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { INFRACTION_ERRORS, infractionBody, toInfractionForm } from "../../admin/infractions";
import { adminError } from "../../admin/lists";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import InfractionFields from "../../components/admin/InfractionFields.vue";
import { flashOnNextPage } from "../../flash";
import { useUnsavedGuard } from "../../unsaved";

const route = useRoute();
const router = useRouter();
const infractionId = computed(() => Number(route.params.id));

const infraction = useResource(() => apiGet("/infractions/{infractionId}/", { infractionId: infractionId.value }));
const form = ref(toInfractionForm(null));
const { saved: markSaved } = useUnsavedGuard(() => form.value);
watch(infraction.data, (loaded) => {
  if (!loaded) return;
  form.value = toInfractionForm(loaded);
  markSaved();
});
const history = computed(() =>
  infraction.data.value ? `/admin/infractions/user/${infraction.data.value.user.id}` : "/admin/infractions/",
);

const { busy, run } = useAction();
const error = ref<string | null>(null);
async function submit(): Promise<void> {
  await run(
    async () => {
      error.value = null;
      await apiSend("patch", "/infractions/{infractionId}/", { infractionId: infractionId.value }, infractionBody(form.value));
      markSaved();
      flashOnNextPage({ category: "success", message: "Infraction mise à jour." });
      await router.push(history.value);
    },
    (failure) => {
      error.value = adminError(failure, INFRACTION_ERRORS, "Les informations saisies sont invalides.");
    },
  );
}
</script>

<template>
  <AdminPageHeader title="Modifier une infraction" icon="ph-warning-octagon" />
  <LoadStatus :state="infraction.state.value" :retry="infraction.load" not-found="Infraction introuvable." failed="Impossible de charger l'infraction.">
    <!-- The member's line, then InfractionFields. -->
    <template v-if="!infraction.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'textarea', 'input', 'input']">
        <template #title>
          <p class="text-sm"><span class="skeleton inline-block align-middle h-4 w-48"></span></p>
        </template>
      </SkeletonForm>
    </template>
  </LoadStatus>
  <div v-if="infraction.data.value" class="card bg-base-100 max-w-xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <p class="text-sm text-base-content/70">
        Utilisateur :
        <RouterLink :to="history" class="link link-hover font-semibold">{{ infraction.data.value.user.name }}</RouterLink>
      </p>
      <InfractionFields
        v-model="form"
        :cited="infraction.data.value.cited_article"
        :legacy="infraction.data.value.rule_article"
        :member-id="infraction.data.value.user.id"
      />
      <AdminFormFooter :error="error" :busy="busy" :cancel="history" />
    </form>
  </div>
</template>
