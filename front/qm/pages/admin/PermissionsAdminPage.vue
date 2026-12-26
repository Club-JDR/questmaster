<script setup lang="ts">
/**
 * The admin capabilities and who holds them (`/admin/permissions/`,
 * admins only): grant one to a Discord role (picked by name) or a member
 * (searched), revoke a grant, each capability saying what it opens.
 * Admins hold every capability.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { optionsOf, useDiscordDirectory } from "../../admin/discordDirectory";
import { adminError, useDeletion, type ActionStatus } from "../../admin/lists";
import { opensOf } from "../../admin/sections";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import DiscordDirectoryStatus from "../../components/admin/DiscordDirectoryStatus.vue";
import DiscordIdPicker from "../../components/admin/DiscordIdPicker.vue";

type Grant = Schemas["PermissionGrant"];
type SubjectType = Grant["subject_type"];

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";

const permissions = useResource(() => apiGet("/permissions/"));
const grantsByKey = computed(() => {
  const byKey = new Map<string, Grant[]>();
  for (const grant of permissions.data.value?.grants ?? []) {
    byKey.set(grant.permission_key, [...(byKey.get(grant.permission_key) ?? []), grant]);
  }
  return byKey;
});
const labels = computed(
  () => new Map((permissions.data.value?.catalog ?? []).map((permission) => [permission.key, permission.label])),
);

const { directory, asking, failed, reread } = useDiscordDirectory();
const roleOptions = computed(() => optionsOf(directory.data.value, "role"));
const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);

const outcome = ref<ActionStatus | null>(null);
const form = ref({ key: "", subjectType: "role" as SubjectType, subjectId: "" });
const { busy: granting, run: runGrant } = useAction();
// The first capability is picked until the admin chooses one.
watch(permissions.data, (loaded) => {
  if (loaded && !form.value.key) form.value.key = loaded.catalog[0]?.key ?? "";
});

async function grant(): Promise<void> {
  const subjectId = form.value.subjectType === "role" ? form.value.subjectId.trim() : typeahead.value?.resolve();
  if (!subjectId) return; // the field says why
  await runGrant(
    async () => {
      outcome.value = null;
      await apiSend(
        "post",
        "/permissions/grants/",
        {},
        {
          permission_key: form.value.key,
          subject_type: form.value.subjectType,
          subject_id: subjectId,
        },
      );
      outcome.value = { ok: true, message: "Permission accordée." };
      form.value.subjectId = "";
      typeahead.value?.clear();
      await permissions.refresh();
    },
    (error) => {
      outcome.value = { ok: false, message: adminError(error, {}, "Permission invalide ; vérifiez les champs saisis.") };
    },
  );
}

const revocation = useDeletion(
  (row: Grant) => apiSend("delete", "/permissions/grants/{grantId}/", { grantId: row.id }),
  permissions.refresh,
  { done: "Permission révoquée.", failed: "La révocation a échoué." },
);
// One message above the page: the last action's.
watch(revocation.status, (status) => {
  if (status) outcome.value = status;
});

function grantName(row: Grant): string {
  return `la permission « ${labels.value.get(row.permission_key) ?? row.permission_key} » de ${row.subject_label}`;
}
</script>

<template>
  <AdminPageHeader title="Permissions" icon="ph-shield-check" />
  <p class="text-base-content/70 mb-4">
    Accordez une capacité d'administration à un rôle Discord ou à un utilisateur précis. Les administrateurs disposent
    de toutes les capacités.
  </p>
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="permissions.state.value" :retry="permissions.load" loading="Chargement des permissions…" failed="Impossible de charger les permissions.">
    <!-- The grant form (one row of four), then a capability per row. -->
    <template v-if="!permissions.data.value" #skeleton>
      <div class="card bg-base-100 mb-6">
        <div class="card-body grid gap-3 sm:grid-cols-4 sm:items-end">
          <SkeletonField />
          <div class="flex flex-col gap-1">
            <span class="block text-sm mb-0.5"><span class="skeleton inline-block align-middle h-4 w-28"></span></span>
            <div class="flex gap-4 items-center h-12">
              <div class="skeleton h-5 w-16"></div>
              <div class="skeleton h-5 w-24"></div>
            </div>
          </div>
          <SkeletonField />
          <div class="skeleton h-10 w-full"></div>
        </div>
      </div>
      <SkeletonTable :rows="12" :columns="3" :actions="false" />
    </template>
  </LoadStatus>
  <template v-if="permissions.data.value">
    <div class="card bg-base-100 mb-6">
      <form id="grant-form" class="card-body grid gap-3 sm:grid-cols-4 sm:items-end" @submit.prevent="grant">
        <div class="flex flex-col gap-1">
          <label for="permission_key" :class="LABEL">Capacité</label>
          <select id="permission_key" v-model="form.key" class="select select-bordered w-full" aria-describedby="permission_opens">
            <option v-for="permission in permissions.data.value.catalog" :key="permission.key" :value="permission.key">
              {{ permission.label }}
            </option>
          </select>
        </div>
        <fieldset class="flex flex-col gap-1">
          <legend :class="LABEL">Type de sujet</legend>
          <div class="flex gap-4 items-center h-12">
            <label class="flex items-center gap-2 cursor-pointer">
              <input v-model="form.subjectType" type="radio" name="subject_type" value="role" class="radio radio-sm" />
              <span>Rôle</span>
            </label>
            <label class="flex items-center gap-2 cursor-pointer">
              <input v-model="form.subjectType" type="radio" name="subject_type" value="user" class="radio radio-sm" />
              <span>Utilisateur</span>
            </label>
          </div>
        </fieldset>
        <div v-if="form.subjectType === 'role'" class="flex flex-col gap-1">
          <label for="subject_id" :class="LABEL">Rôle Discord</label>
          <DiscordIdPicker v-model="form.subjectId" input-id="subject_id" :options="roleOptions" empty-label="— Choisir un rôle —" required />
        </div>
        <div v-else class="flex flex-col gap-1">
          <span :class="LABEL" aria-hidden="true">Membre</span>
          <UserTypeahead ref="typeahead" input-id="subject_user" label="Membre" placeholder="Nom, pseudo ou ID Discord" />
        </div>
        <div>
          <button type="submit" class="btn btn-primary w-full gap-1" :disabled="granting">
            <i class="ph ph-plus" aria-hidden="true"></i> Accorder
          </button>
        </div>
        <p id="permission_opens" class="sm:col-span-4 text-sm text-base-content/70">
          <template v-if="form.key">« {{ labels.get(form.key) }} » ouvre : {{ opensOf(form.key) }}.</template>
        </p>
      </form>
      <DiscordDirectoryStatus
        v-if="form.subjectType === 'role'"
        class="px-6 pb-4"
        :directory="directory.data.value"
        :asking="asking"
        :failed="failed"
        @reread="reread"
      />
    </div>

    <div class="card bg-base-100 overflow-x-auto">
      <table class="table">
        <thead>
          <tr>
            <th scope="col">Capacité</th>
            <th scope="col">Clé</th>
            <th scope="col">Bénéficiaires</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="permission in permissions.data.value.catalog" :key="permission.key">
            <td>
              <span class="font-semibold">{{ permission.label }}</span>
              <span class="block text-xs text-base-content/70">Ouvre : {{ opensOf(permission.key) }}</span>
            </td>
            <td class="text-xs font-mono text-base-content/70">{{ permission.key }}</td>
            <td>
              <ul v-if="grantsByKey.get(permission.key)?.length" class="flex flex-wrap gap-2">
                <li
                  v-for="row in grantsByKey.get(permission.key)"
                  :key="row.id"
                  class="badge badge-outline gap-1 py-3"
                  :title="row.subject_id"
                >
                  <i class="ph" :class="row.subject_type === 'role' ? 'ph-users-three' : 'ph-user'" aria-hidden="true"></i>
                  <span class="sr-only">{{ row.subject_type === "role" ? "Rôle" : "Utilisateur" }} :</span>
                  <span class="text-xs">{{ row.subject_label }}</span>
                  <DeleteButton
                    :name="grantName(row)"
                    question="Révoquer cette permission ?"
                    :busy="revocation.busy.value"
                    @confirm="revocation.run(row)"
                  />
                </li>
              </ul>
              <span v-else class="text-base-content/70 text-sm">Aucun</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>
