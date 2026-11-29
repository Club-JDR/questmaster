<script setup lang="ts">
/**
 * The admin capabilities and who holds them (`/admin/permissions/`,
 * admins only): grant one to a Discord role or a user, revoke a
 * grant. Admins hold every capability.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { adminError, useDeletion, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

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

const outcome = ref<ActionStatus | null>(null);
const form = ref({ key: "", subjectType: "role" as SubjectType, subjectId: "" });
const { busy: granting, run: runGrant } = useAction();
// The first capability is picked until the admin chooses one.
watch(permissions.data, (loaded) => {
  if (loaded && !form.value.key) form.value.key = loaded.catalog[0]?.key ?? "";
});

async function grant(): Promise<void> {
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
          subject_id: form.value.subjectId.trim(),
        },
      );
      outcome.value = { ok: true, message: "Permission accordée." };
      form.value.subjectId = "";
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
          <select id="permission_key" v-model="form.key" class="select select-bordered w-full">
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
        <div class="flex flex-col gap-1">
          <label for="subject_id" :class="LABEL">ID Discord (rôle ou utilisateur)</label>
          <input
            id="subject_id"
            v-model="form.subjectId"
            type="text"
            class="input input-bordered w-full font-mono"
            placeholder="123456789012345678"
            autocomplete="off"
            required
          />
        </div>
        <div>
          <button type="submit" class="btn btn-primary w-full gap-1" :disabled="granting">
            <i class="ph ph-plus" aria-hidden="true"></i> Accorder
          </button>
        </div>
      </form>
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
            <td class="font-semibold">{{ permission.label }}</td>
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
