<script setup lang="ts">
/**
 * A member's profile (`/membres/<id>/`, members only), one's own at `/profil/`:
 * a header (roles, figures, the thumbs-up), then sections in a side menu
 * (`?onglet=`): current games, play wishes, kudos,
 * badges, statistics (`?period=`) and network. One edits one's facts (age,
 * gender, experience) and play wishes here, and finds one's own settings (saved
 * searches, a GM's game defaults), for oneself only. One's own profile has a
 * guided tour per section that has things to do, the profile's for the others.
 */
import { computed, defineAsyncComponent, reactive, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiSend, apiGet, type Schemas } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import StaleToast from "../components/StaleToast.vue";
import MyStatsPanel from "../components/dashboard/MyStatsPanel.vue";
import GratitudeLetters from "../components/profile/GratitudeLetters.vue";
import KudosBoard from "../components/profile/KudosBoard.vue";
import KudosDialog from "../components/profile/KudosDialog.vue";
import ProfileBadges from "../components/profile/ProfileBadges.vue";
import ProfileGames from "../components/profile/ProfileGames.vue";
import ProfileHeader from "../components/profile/ProfileHeader.vue";
import ProfileInterests from "../components/profile/ProfileInterests.vue";
import ProfileNetwork from "../components/profile/ProfileNetwork.vue";
import { kudosError, privateSections, PROFILE_SECTIONS, sectionFrom, sectionQuery, type ProfileSection } from "../members";
import { parsePeriod } from "../periods";
import { profileTour } from "../tours";

const ProfileFactsDialog = defineAsyncComponent(() => import("../components/profile/ProfileFactsDialog.vue"));
const SavedSearchesManager = defineAsyncComponent(() => import("../components/profile/SavedSearchesManager.vue"));
const GameDefaultsEditor = defineAsyncComponent(() => import("../components/profile/GameDefaultsEditor.vue"));

const route = useRoute();
const { session } = useSession();

/** The route guard has loaded the session: the viewer's id is known on `/profil/`. */
const userId = computed(() =>
  typeof route.params.id === "string" ? route.params.id : (session.user?.id ?? null),
);
const period = computed(() => parsePeriod(route.query));

const page = useResource(
  () => apiGet("/users/{userId}/profile/", { userId: userId.value as string }, { period: period.value }),
  { immediate: false, key: () => `profile ${userId.value} ${period.value}` },
);
watch([userId, period], ([id]) => id && void page.load(), { immediate: true });

const profile = computed(() => page.data.value);
const own = computed(() => Boolean(profile.value && profile.value.user.id === session.user?.id));
const settings = computed(() => (own.value ? privateSections(Boolean(session.user?.is_gm)) : []));
const section = computed(() => sectionFrom(route.query, [...PROFILE_SECTIONS, ...settings.value]));
/** One's settings already opened: kept while another section is read, their unsaved values with them. */
const opened = reactive(new Set<ProfileSection>());
watch(section, (id) => opened.add(id), { immediate: true });
watch(
  profile,
  (data) => {
    if (data) document.title = pageTitle(own.value ? "Mon profil" : `Profil de ${data.user.name}`);
  },
  { immediate: true },
);

const counts = computed<Partial<Record<ProfileSection, string>>>(() => {
  const data = profile.value;
  if (!data) return {};
  return {
    parties: String(data.games.player.length + data.games.gm.length),
    remerciements: String(data.kudos.count),
    badges: String(data.badges.reduce((sum, badge) => sum + badge.quantity, 0)),
    entourage: String(data.stats.network.gm_count + data.stats.network.player_count),
  };
});

function sectionLink(id: ProfileSection) {
  return { query: sectionQuery(route.query, id) };
}

// One's own facts, edited on the spot.
const factsOpen = ref(false);
const editingWishes = ref(false);
watch(userId, () => (editingWishes.value = false));
async function wishesSaved(message: string): Promise<void> {
  editingWishes.value = false;
  await changed(message);
}

// The thumbs-up: left, rewritten or withdrawn from the header.
const status = ref("");
const failure = ref("");
const dialogOpen = ref(false);
const editing = ref<Schemas["Kudos"] | null>(null);
const toThank = computed(() => {
  const together = profile.value?.together;
  const given = new Set(together?.given.map((k) => k.game?.id));
  return (together?.shared_games ?? []).filter((game) => !given.has(game.id));
});

function give(): void {
  editing.value = null;
  dialogOpen.value = true;
}
function edit(kudos: Schemas["Kudos"]): void {
  editing.value = kudos;
  dialogOpen.value = true;
}

/** Bumped after each kudos write: the kudos list on show is read again. */
const revision = ref(0);
async function changed(message: string): Promise<void> {
  failure.value = "";
  status.value = "";
  revision.value += 1;
  await page.refresh();
  status.value = message;
}

const { busy, run } = useAction();
async function withdraw(kudos: Schemas["Kudos"]): Promise<void> {
  status.value = "";
  failure.value = "";
  await run(
    async () => {
      await apiSend("delete", "/kudos/{kudosId}/", { kudosId: kudos.id });
      await changed("Pouce retiré.");
    },
    (error) => {
      failure.value = kudosError(error, "Impossible de retirer ce pouce. Réessayez.");
    },
  );
}
</script>

<template>
  <div class="max-w-6xl mx-auto">
    <LoadStatus
      :state="page.state.value"
      loading="Chargement du profil…"
      not-found="Membre introuvable."
      failed="Impossible de charger ce profil."
      page
      :retry="page.load"
    >
      <!-- The header card, then the side menu and a section. -->
      <template v-if="!page.data.value" #skeleton>
        <div class="card bg-base-100">
          <div class="card-body p-4 sm:p-6 flex-row flex-wrap items-center gap-6">
            <div class="skeleton w-24 h-24 rounded-full shrink-0"></div>
            <div class="flex-1 space-y-3 min-w-48">
              <div class="skeleton h-9 w-2/3"></div>
              <div class="skeleton h-5 w-1/2"></div>
            </div>
            <div class="skeleton h-20 w-80 max-w-full"></div>
          </div>
        </div>
        <div class="flex flex-col md:flex-row gap-4 mt-4">
          <div class="skeleton w-full md:w-56 h-12 md:h-72 shrink-0"></div>
          <div class="skeleton flex-1 h-96"></div>
        </div>
      </template>
    </LoadStatus>

    <template v-if="profile">
      <PageTour v-if="own" :steps="profileTour(section)" />
      <ProfileHeader
        data-tour="profile-header"
        :profile="profile"
        :own="own"
        :busy="busy"
        @give="give"
        @edit="edit"
        @withdraw="withdraw"
        @edit-facts="factsOpen = true"
      />
      <!-- Always rendered: a live region inserted with its text is often not announced. -->
      <p role="status" class="text-sm text-success-accent empty:hidden mt-3 text-center">{{ status }}</p>
      <p v-if="failure" role="alert" class="text-sm text-error-accent mt-3 text-center">{{ failure }}</p>

      <div class="flex flex-col md:flex-row gap-4 items-start mt-4">
        <nav data-tour="profile-sections" class="w-full md:w-56 shrink-0" aria-label="Sections du profil">
          <div class="card glass-nav bg-base-100 md:sticky md:top-24">
            <ul
              class="menu w-full max-md:menu-horizontal max-md:flex-nowrap max-md:overflow-x-auto max-md:justify-start"
            >
              <li v-for="tab in PROFILE_SECTIONS" :key="tab.id">
                <RouterLink
                  :to="sectionLink(tab.id)"
                  replace
                  class="whitespace-nowrap"
                  :class="{ 'menu-active': section === tab.id }"
                  :aria-current="section === tab.id ? 'page' : undefined"
                >
                  <i class="ph" :class="tab.icon" aria-hidden="true"></i> {{ tab.label }}
                  <span v-if="counts[tab.id]" class="badge badge-sm badge-secondary ml-auto">{{ counts[tab.id] }}</span>
                </RouterLink>
              </li>
              <li data-tour="profile-private" v-if="settings.length" class="menu-title max-md:hidden">
                <span><i class="ph ph-lock-simple" aria-hidden="true"></i> Visibles par vous seul·e</span>
              </li>
              <li v-for="tab in settings" :key="tab.id">
                <RouterLink
                  :to="sectionLink(tab.id)"
                  replace
                  class="whitespace-nowrap"
                  :class="{ 'menu-active': section === tab.id }"
                  :aria-current="section === tab.id ? 'page' : undefined"
                >
                  <i class="ph" :class="tab.icon" aria-hidden="true"></i> {{ tab.label }}
                </RouterLink>
              </li>
            </ul>
          </div>
        </nav>

        <div class="flex-1 min-w-0 w-full" :aria-busy="page.state.value === 'loading'">
          <!-- Being edited, it is kept while another section is read: the typed values with it. -->
          <ProfileInterests
            data-tour="profile-wishes"
            v-if="section === 'envies' || (own && editingWishes)"
            v-show="section === 'envies'"
            v-model:editing="editingWishes"
            :interests="profile.interests"
            :own="own"
            @saved="wishesSaved"
          />
          <template v-for="tab in settings" :key="tab.id">
            <div v-if="opened.has(tab.id)" v-show="section === tab.id">
              <SavedSearchesManager v-if="tab.id === 'recherches'" data-tour="profile-searches" />
              <GameDefaultsEditor v-else data-tour="profile-defaults" />
            </div>
          </template>
          <ProfileGames
            v-if="section === 'parties'"
            :key="profile.user.id"
            :games="profile.games"
            :name="profile.user.name"
            :own="own"
          />
          <template v-else-if="section === 'remerciements'">
            <KudosBoard
              data-tour="profile-kudos"
              :member-id="profile.user.id"
              :name="profile.user.name"
              :count="profile.kudos.count"
              :own="own"
              :can-moderate="profile.can_moderate"
              :revision="revision"
              @changed="changed"
            />
            <GratitudeLetters
              data-tour="profile-letters"
              v-if="own || profile.can_moderate"
              :member-id="profile.user.id"
              :name="profile.user.name"
              :own="own"
              :can-moderate="profile.can_moderate"
              :revision="revision"
              @changed="changed"
            />
          </template>
          <ProfileBadges v-else-if="section === 'badges'" :badges="profile.badges" :own="own" />
          <div v-else-if="section === 'statistiques'" class="card bg-base-100">
            <div class="card-body p-4 sm:p-6">
              <MyStatsPanel :stats="profile.stats" :period="period" :owner="own ? undefined : profile.user.name" :network="false"
                :framed="false"
              />
            </div>
          </div>
          <ProfileNetwork v-else-if="section === 'entourage'" :network="profile.stats.network" :user="profile.user" :own="own" />
        </div>
      </div>

      <ProfileFactsDialog v-if="own" v-model:open="factsOpen" @saved="changed" />
      <KudosDialog
        v-if="profile.together"
        v-model:open="dialogOpen"
        :member-id="profile.user.id"
        :name="profile.user.name"
        :games="toThank"
        :editing="editing"
        @saved="changed"
      />
    </template>
    <StaleToast :stale="page.stale.value" />
  </div>
</template>
