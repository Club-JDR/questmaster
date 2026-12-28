<script setup lang="ts">
/**
 * A user's badges (`/admin/users/<id>/trophies`, `trophy.manage`): award one
 * they do not hold, set how many of a cumulative one they hold, take one away.
 */
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { adminError, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminSectionLink from "../../components/admin/AdminSectionLink.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { LABEL } from "@shared/forms";

type UserTrophy = Schemas["UserTrophy"];


const route = useRoute();
// A Discord id: kept as a string (beyond Number's safe integers).
const userId = computed(() => String(route.params.id));

const page = useResource(async () => {
  const [user, owned, trophies] = await Promise.all([
    apiGet("/users/{userId}/", { userId: userId.value }),
    apiGet("/users/{userId}/trophies/", { userId: userId.value }),
    apiGet("/trophies/"),
  ]);
  return { user, owned, trophies };
});

const available = computed(() => {
  const owned = new Set((page.data.value?.owned ?? []).map((row) => row.trophy.id));
  return (page.data.value?.trophies ?? []).filter((trophy) => !owned.has(trophy.id));
});

// The quantity typed in each owned row, reset whenever the badges reload.
const quantities = ref<Record<number, number>>({});
watch(
  () => page.data.value?.owned,
  (owned) => {
    quantities.value = Object.fromEntries((owned ?? []).map((row) => [row.trophy.id, row.quantity]));
  },
);

const award = ref({ trophyId: null as number | null, quantity: 1 });
watch(available, (trophies) => {
  if (!trophies.some((trophy) => trophy.id === award.value.trophyId))
    award.value = { trophyId: trophies[0]?.id ?? null, quantity: 1 };
});

const { busy, run } = useAction();
const status = ref<ActionStatus | null>(null);

async function act(write: () => Promise<unknown>, done: string, failed: string): Promise<void> {
  await run(
    async () => {
      status.value = null;
      await write();
      status.value = { ok: true, message: done };
      await page.refresh();
    },
    (error) => {
      status.value = { ok: false, message: adminError(error, {}, failed) };
    },
  );
}

function setQuantity(trophyId: number, quantity: number): Promise<unknown> {
  return apiSend("put", "/users/{userId}/trophies/{trophyId}/", { userId: userId.value, trophyId }, { quantity });
}

function awardTrophy(): Promise<void> {
  const { trophyId, quantity } = award.value;
  if (trophyId === null) return Promise.resolve();
  return act(() => setQuantity(trophyId, quantity), "Badge attribué.", "L'attribution a échoué.");
}

function saveQuantity(row: UserTrophy): Promise<void> {
  const quantity = quantities.value[row.trophy.id] ?? row.quantity;
  return act(() => setQuantity(row.trophy.id, quantity), "Badge mis à jour.", "La mise à jour a échoué.");
}

function removeTrophy(row: UserTrophy): Promise<void> {
  return act(
    () => apiSend("delete", "/users/{userId}/trophies/{trophyId}/", { userId: userId.value, trophyId: row.trophy.id }),
    "Badge retiré.",
    "Le retrait a échoué.",
  );
}
</script>

<template>
  <AdminPageHeader
    :title="page.data.value ? `Badges de ${page.data.value.user.name}` : 'Badges'"
    icon="ph-medal"
  />
  <AdminSectionLink href="/admin/users/" class="btn btn-ghost btn-sm gap-1 mb-4">
    <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux utilisateurs
  </AdminSectionLink>
  <AdminActionStatus :status="status" />
  <LoadStatus :state="page.state.value" :retry="page.load" loading="Chargement des badges…" not-found="Utilisateur introuvable." failed="Impossible de charger les badges.">
    <!-- The "Attribuer un badge" card (one line of fields), then the member's badges. -->
    <template v-if="!page.data.value" #skeleton>
      <div class="card bg-base-100 mb-6">
        <div class="card-body">
          <div class="card-title text-base mb-2"><span class="skeleton inline-block align-middle h-4 w-36"></span></div>
          <div class="flex items-center gap-3 flex-wrap">
            <div class="skeleton h-4 w-12"></div>
            <div class="skeleton h-10 w-64"></div>
            <div class="skeleton h-4 w-16"></div>
            <div class="skeleton h-10 w-24"></div>
            <div class="skeleton h-10 w-28 ml-auto"></div>
          </div>
        </div>
      </div>
      <SkeletonTable :rows="4" :columns="3" />
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <section v-if="available.length" class="card bg-base-100 mb-6" aria-labelledby="award-title">
      <form class="card-body" @submit.prevent="awardTrophy">
        <h2 id="award-title" class="card-title text-base mb-2">
          <i class="ph ph-plus-circle" aria-hidden="true"></i> Attribuer un badge
        </h2>
        <div class="flex items-center gap-3 flex-wrap">
          <label for="trophy_id" :class="LABEL">Badge</label>
          <select id="trophy_id" v-model="award.trophyId" class="select select-bordered w-64" required>
            <option v-for="trophy in available" :key="trophy.id" :value="trophy.id">
              {{ trophy.name }}{{ trophy.unique ? " (unique)" : "" }}
            </option>
          </select>
          <label for="quantity" :class="LABEL">Quantité</label>
          <input
            id="quantity"
            v-model.number="award.quantity"
            type="number"
            min="1"
            max="10000"
            class="input input-bordered w-24"
            required
          />
          <button type="submit" class="btn btn-primary gap-1 ml-auto" :disabled="busy">
            <i class="ph ph-plus" aria-hidden="true"></i> Attribuer
          </button>
        </div>
      </form>
    </section>

    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Badge</th>
            <th scope="col">Quantité</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in page.data.value.owned" :key="row.trophy.id">
            <td>
              {{ row.trophy.name }}
              <span v-if="row.trophy.unique" class="badge badge-info badge-sm align-middle">Unique</span>
            </td>
            <td>
              <template v-if="row.trophy.unique">{{ row.quantity }}</template>
              <form v-else :id="`ut-${row.trophy.id}`" @submit.prevent="saveQuantity(row)">
                <label :for="`quantity-${row.trophy.id}`" class="sr-only">Quantité de {{ row.trophy.name }}</label>
                <input
                  :id="`quantity-${row.trophy.id}`"
                  v-model.number="quantities[row.trophy.id]"
                  type="number"
                  min="1"
                  max="10000"
                  class="input input-bordered input-sm w-24"
                  required
                />
              </form>
            </td>
            <td class="text-right whitespace-nowrap">
              <button
                v-if="!row.trophy.unique"
                type="submit"
                :form="`ut-${row.trophy.id}`"
                class="btn btn-ghost btn-xs text-success"
                :aria-label="`Enregistrer la quantité de ${row.trophy.name}`"
                :title="`Enregistrer la quantité de ${row.trophy.name}`"
                :disabled="busy"
              >
                <i class="ph ph-check" aria-hidden="true"></i>
              </button>
              <DeleteButton
                :name="row.trophy.name"
                question="Retirer ce badge à l'utilisateur ?"
                :busy="busy"
                @confirm="removeTrophy(row)"
              />
            </td>
          </tr>
          <tr v-if="!page.data.value.owned.length">
            <td colspan="3"><EmptyState text="Aucun badge." /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>
