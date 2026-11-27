<script setup lang="ts">
/**
 * A member's badges (`/badges/`, members only): the viewer's own, or anyone's
 * through the search (`?user_id=`).
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useSession } from "@shared/composables/useSession";
import { useResource } from "@shared/composables/useResource";

import StaleToast from "../components/StaleToast.vue";

const DISCORD_ID_HELP =
  "https://support.discord.com/hc/fr/articles/206346498-O%C3%B9-trouver-l-ID-de-mon-compte-utilisateur-serveur-message";

const route = useRoute();
const router = useRouter();
const { session } = useSession();

const userId = computed(() => {
  const requested = route.query.user_id;
  return typeof requested === "string" && requested ? requested : (session.user?.id ?? null);
});

const page = useResource(
  async () => {
    const id = userId.value as string;
    const [user, badges] = await Promise.all([
      apiGet("/users/{userId}/", { userId: id }),
      apiGet("/users/{userId}/badges/", { userId: id }),
    ]);
    badges.sort((a, b) => a.name.localeCompare(b.name, "fr"));
    return { user, badges };
  },
  { immediate: false, key: () => `badges ${userId.value}` },
);
// The route guard has loaded the session: the viewer's id is known.
watch(userId, (id) => id && void page.load(), { immediate: true });

const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);

function lookUp(): void {
  const id = typeahead.value?.resolve();
  if (id) void router.push({ query: { user_id: id } });
}

const heading = computed(() =>
  page.data.value ? `Badges de ${page.data.value.user.name}` : "Badges",
);
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-trophy" aria-hidden="true"></i> {{ heading }}
  </h1>

  <form class="mb-6" role="search" aria-label="Badges d'un·e membre" @submit.prevent="lookUp">
    <div class="max-w-md mx-auto flex gap-2 items-start">
      <UserTypeahead
        ref="typeahead"
        input-id="badgeUserSearch"
        label="Rechercher un·e utilisateur·rice"
        placeholder="Nom d'utilisateur·rice ou ID Discord"
      />
      <button class="btn btn-primary" type="submit">Rechercher</button>
    </div>
  </form>

  <LoadStatus :state="page.state.value" loading="Chargement des badges…" failed="Impossible de charger ces badges.">
    <!-- The badge cards below: icon, name, count. -->
    <template v-if="!page.data.value" #skeleton>
      <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
        <div v-for="index in 10" :key="index" class="card bg-base-100">
          <div class="card-body items-center text-center py-4 px-3">
            <div class="skeleton w-16 h-16 rounded-full"></div>
            <div class="text-sm mt-2 w-full"><span class="skeleton inline-block align-middle h-4 w-2/3"></span></div>
            <div class="skeleton h-5 w-8 rounded-full"></div>
          </div>
        </div>
      </div>
    </template>
    <template #not-found>
      Utilisateur introuvable. Veuillez entrer un ID valide. Si vous ne savez pas comment le
      trouver, vous pouvez consulter
      <a :href="DISCORD_ID_HELP" target="_blank" rel="noopener noreferrer" class="link"
        >cet article<span class="sr-only"> (nouvel onglet)</span></a
      >.
    </template>
  </LoadStatus>

  <template v-if="page.data.value">
    <ul
      v-if="page.data.value.badges.length"
      class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4"
    >
      <li v-for="badge in page.data.value.badges" :key="badge.name" class="card bg-base-100">
        <div class="card-body items-center text-center py-4 px-3">
          <img :src="badge.icon" class="w-16 h-16 object-contain" alt="" />
          <h2 class="font-semibold text-sm mt-2">{{ badge.name }}</h2>
          <span class="badge badge-ghost badge-sm"
            ><span class="sr-only">obtenu </span>×{{ badge.quantity
            }}<span class="sr-only"> fois</span></span
          >
        </div>
      </li>
    </ul>
    <p v-else class="text-center text-base-content/70">Aucun badge pour l'instant.</p>
  </template>
  <StaleToast :stale="page.stale.value" />
</template>
