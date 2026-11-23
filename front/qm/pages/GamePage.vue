<script setup lang="ts">
/**
 * A game's page (`/annonces/<slug>/`): the announcement, its sessions and
 * players, and every action on it — sign up, follow, report; for its GM and
 * the admins: roster, sessions, notification, publish/close/reopen, archive,
 * and the roster step after "One-shot ponctuel" (`?branch_from=<slug>`).
 * Public; a draft is its GM's and the admins'.
 *
 * Each action calls the API, reloads the page's data and says what happened
 * in a live region; a dialog shows its own errors.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type Ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, apiSend, ApiError, type Schemas } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useAction } from "@shared/composables/useAction";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { formatSessionDay, formatTime, toParisInput } from "@shared/format";

import ArchiveDialog from "../components/game/ArchiveDialog.vue";
import BranchRosterDialog from "../components/game/BranchRosterDialog.vue";
import GameAbout from "../components/game/GameAbout.vue";
import GameActions from "../components/game/GameActions.vue";
import GameActivity from "../components/game/GameActivity.vue";
import GameHero from "../components/game/GameHero.vue";
import GameRoster from "../components/game/GameRoster.vue";
import GameSessions from "../components/game/GameSessions.vue";
import MessageDialog from "../components/game/MessageDialog.vue";
import SessionDialog from "../components/game/SessionDialog.vue";
import { flashOnNextPage } from "../flash";
import { actionError, nextSessionDefaults } from "../gameDetails";
import { GAME_TOUR, MANAGE_TOUR } from "../tours";

type Session = Schemas["GameSession"];

const POLL_MS = 5_000;
const GIVE_UP_MS = 120_000;
const NOTIFY_MAX_LENGTH = 1800;
const INVALID_DATES =
  "Dates de session invalides : la fin doit suivre le début et la session ne peut excéder 24 heures.";
const PUBLISHED =
  "Annonce publiée. Le salon Discord et l'annonce sont en cours de création.";

const route = useRoute();
const router = useRouter();
const { session } = useSession();
const slug = computed(() => String(route.params.slug));

const page = useResource(() => apiGet("/games/{slug}/page/", { slug: slug.value }), {
  immediate: false,
});
const events = useResource(() => apiGet("/games/{slug}/events/", { slug: slug.value }), {
  immediate: false,
});

const game = computed(() => page.data.value);
const me = computed(() => session.user);
const isGm = computed(() => !!me.value && game.value?.gm.id === me.value.id);
const canManage = computed(() => isGm.value || !!me.value?.is_admin);
const isPlayer = computed(
  () => !!me.value && !!game.value?.players.some((player) => player.id === me.value?.id),
);
const isViewer = computed(
  () => !!me.value && !!game.value?.viewers.some((viewer) => viewer.id === me.value?.id),
);

watch(slug, () => void page.load(), { immediate: true });

// After an in-app navigation the router focuses the "Annonce" heading shown while
// loading (front/shared/a11y.ts); the game's own heading replaces it, so focus follows.
const loadingHeading = ref<HTMLElement | null>(null);
watch(game, async (data, previous) => {
  if (!data) return;
  document.title = pageTitle(data.name);
  if (previous || document.activeElement !== loadingHeading.value) return;
  await nextTick();
  const heading = document.querySelector<HTMLElement>("main h1");
  if (heading) {
    heading.tabIndex = -1;
    heading.focus();
  }
});
watch(
  [canManage, slug],
  ([manage]) => {
    if (manage) void events.load();
  },
  { immediate: true },
);

// ── Feedback ───────────────────────────────────────────────────────────────

const { busy, run } = useAction();
const success = ref("");
const failure = ref("");
const dialogError = ref("");
const rosterError = ref("");

async function reload(): Promise<void> {
  await page.refresh();
  if (canManage.value) await events.refresh();
}

/**
 * Run an action: on success reload and say so; on failure show the French
 * message, in the open dialog or the players card when it comes from there (`errorIn`).
 *
 * @returns Whether the action succeeded (false too when another one is still running).
 */
async function act(
  task: () => Promise<unknown>,
  done: string,
  fallback: string,
  {
    errorIn = failure,
    overrides = {},
  }: { errorIn?: Ref<string>; overrides?: Record<string, string> } = {},
): Promise<boolean> {
  return run(
    async () => {
      success.value = "";
      failure.value = "";
      dialogError.value = "";
      rosterError.value = "";
      await task();
      await reload();
      success.value = done;
    },
    async (error) => {
      errorIn.value = actionError(error, fallback, overrides);
      // Part of a multi-step action (removing several players) may have applied.
      await reload();
    },
  );
}

const params = computed(() => ({ slug: slug.value }));

// Back on the tab: seats, players and status may have changed. Not while a dialog is open.
useAutoRefresh(
  async () => {
    await reload();
    return true;
  },
  {
    everyMs: POLL_MS,
    periodic: () => false,
    ready: () => page.state.value === "ready" && !busy.value,
    held: () => document.querySelector("dialog[open]") !== null,
  },
);

// ── Discord setup polling ──────────────────────────────────────────────────

const discordGaveUp = ref(false);
let pollTimer: ReturnType<typeof setTimeout> | undefined;
let pollStartedAt = 0;

function schedulePoll(): void {
  clearTimeout(pollTimer);
  if (game.value?.discord_sync !== "pending" || document.hidden) return;
  pollStartedAt ||= Date.now();
  if (Date.now() - pollStartedAt > GIVE_UP_MS) {
    discordGaveUp.value = true;
    return;
  }
  pollTimer = setTimeout(async () => {
    await page.refresh();
    schedulePoll();
  }, POLL_MS);
}
watch(
  () => game.value?.discord_sync,
  (sync) => {
    if (sync === "pending") schedulePoll();
    else {
      clearTimeout(pollTimer);
      pollStartedAt = 0;
      discordGaveUp.value = false;
    }
  },
);
onMounted(() => document.addEventListener("visibilitychange", schedulePoll));
onBeforeUnmount(() => {
  clearTimeout(pollTimer);
  document.removeEventListener("visibilitychange", schedulePoll);
});

// ── Player actions ─────────────────────────────────────────────────────────

function register(): void {
  void act(
    () => apiSend("post", "/games/{slug}/register/", params.value),
    "Vous êtes inscrit·e.",
    "Une erreur est survenue pendant l'inscription.",
    {
      overrides: {
        GM_CANNOT_REGISTER: "Vous ne pouvez pas vous inscrire à votre propre partie.",
        DUPLICATE_REGISTRATION: "Vous êtes déjà inscrit·e à cette partie.",
      },
    },
  );
}

function follow(on: boolean): void {
  void act(
    () => apiSend("post", on ? "/games/{slug}/follow/" : "/games/{slug}/unfollow/", params.value),
    on ? "Vous suivez maintenant cette annonce." : "Vous ne suivez plus cette annonce.",
    "Impossible de suivre cette annonce.",
  );
}

const alertOpen = ref(false);
async function sendAlert(message: string): Promise<void> {
  const ok = await act(
    () => apiSend("post", "/games/{slug}/alert/", params.value, { message }),
    "Signalement effectué.",
    "Une erreur est survenue lors du signalement.",
    { errorIn: dialogError, overrides: { VALIDATION_ERROR: "Décrivez les faits avant d'envoyer." } },
  );
  if (ok) alertOpen.value = false;
}

// ── GM actions ─────────────────────────────────────────────────────────────

const notifyOpen = ref(false);
async function notify(message: string): Promise<void> {
  await run(
    async () => {
      dialogError.value = "";
      success.value = "";
      await apiSend("post", "/games/{slug}/notify/", params.value, { message });
      notifyOpen.value = false;
      success.value = "Joueur·euses notifié·es.";
    },
    (error) => {
      dialogError.value = notifyError(error);
    },
  );
}
function notifyError(error: unknown): string {
  if (error instanceof ApiError && error.code === "MESSAGE_TOO_LONG") {
    return (
      `Le message est trop long de ${String(error.details.overflow ?? "")} caractères une fois ` +
      "les mentions des joueur·euses ajoutées. Raccourcissez-le et réessayez."
    );
  }
  if (error instanceof ApiError && error.details.field === "channel") {
    return "Cette annonce n'a pas de salon Discord associé.";
  }
  return actionError(error, "Une erreur est survenue lors de la notification.", {
    VALIDATION_ERROR: "Le message de notification est vide.",
  });
}

function publish(): void {
  void act(
    () => apiSend("post", "/games/{slug}/publish/", params.value, {}),
    PUBLISHED,
    "Impossible de publier cette annonce.",
  );
}

function setRegistrations(open: boolean): void {
  const name = game.value?.name ?? "";
  void act(
    () => apiSend("post", open ? "/games/{slug}/reopen/" : "/games/{slug}/close/", params.value),
    `Annonce ${name} ${open ? "ouverte" : "fermée"}.`,
    "Une erreur est survenue pendant la modification de statut.",
  );
}

const archiveOpen = ref(false);
async function archive(awardTrophies: boolean): Promise<void> {
  const name = game.value?.name ?? "";
  const ok = await act(
    () => apiSend("post", "/games/{slug}/archive/", params.value, { award_trophies: awardTrophies }),
    `Annonce ${name} archivée.`,
    "Une erreur est survenue pendant la modification de statut.",
    { errorIn: dialogError },
  );
  if (ok) archiveOpen.value = false;
}
async function deleteDraft(): Promise<void> {
  await run(
    async () => {
      dialogError.value = "";
      await apiSend("delete", "/games/{slug}/", params.value);
      archiveOpen.value = false;
      flashOnNextPage({ category: "success", message: "Annonce supprimée avec succès." });
      await router.push("/mes_annonces/");
    },
    (error) => {
      dialogError.value = actionError(error, "Une erreur est survenue pendant la suppression.");
    },
  );
}

// Roster
const ROSTER_ERRORS = {
  GM_CANNOT_REGISTER: "Le·a MJ ne peut pas s'inscrire à sa propre partie.",
};
function removePlayers(ids: string[]): Promise<boolean> {
  return act(
    async () => {
      const failures: unknown[] = [];
      for (const userId of ids) {
        try {
          await apiSend("delete", "/games/{slug}/players/{userId}/", { slug: slug.value, userId });
        } catch (error) {
          // One refusal does not stop the others; someone already gone is no refusal.
          if (!(error instanceof ApiError && error.code === "NOT_REGISTERED")) failures.push(error);
        }
      }
      if (failures.length) throw failures[0];
    },
    "Liste des joueur·euses mise à jour.",
    "Erreur pendant la mise à jour des joueur·euses.",
    { errorIn: rosterError, overrides: ROSTER_ERRORS },
  );
}
function addPlayer(userId: string): Promise<boolean> {
  return act(
    () => apiSend("put", "/games/{slug}/players/{userId}/", { slug: slug.value, userId }),
    "Liste des joueur·euses mise à jour.",
    "Erreur pendant l'inscription.",
    { errorIn: rosterError, overrides: ROSTER_ERRORS },
  );
}

// Sessions
const sessionOpen = ref(false);
const sessionForm = ref<{
  session: Session | null;
  number: number;
  start: string;
  end: string;
}>({ session: null, number: 0, start: "", end: "" });

function openAddSession(): void {
  if (!game.value) return;
  dialogError.value = "";
  sessionForm.value = { session: null, number: 0, ...nextSessionDefaults(game.value) };
  sessionOpen.value = true;
}
function openEditSession(session: Session, number: number): void {
  dialogError.value = "";
  sessionForm.value = {
    session,
    number,
    start: toParisInput(session.start),
    end: toParisInput(session.end),
  };
  sessionOpen.value = true;
}
function sessionLabel(session: Session): string {
  return `${formatSessionDay(session.start)}, ${formatTime(session.start)} — ${formatTime(session.end)}`;
}
async function saveSession(dates: { start: string; end: string }): Promise<void> {
  const edited = sessionForm.value.session;
  const ok = await act(
    () =>
      edited
        ? apiSend(
            "patch",
            "/games/{slug}/sessions/{sessionId}/",
            { slug: slug.value, sessionId: edited.id },
            dates,
          )
        : apiSend("post", "/games/{slug}/sessions/", params.value, dates),
    edited ? "Session modifiée." : "Session ajoutée.",
    "Une erreur est survenue pendant l'enregistrement de la session.",
    { errorIn: dialogError, overrides: { VALIDATION_ERROR: INVALID_DATES } },
  );
  if (ok) sessionOpen.value = false;
}

const removeOpen = ref(false);
const removing = ref<{ session: Session; number: number } | null>(null);
function openRemoveSession(session: Session, number: number): void {
  dialogError.value = "";
  removing.value = { session, number };
  removeOpen.value = true;
}
async function removeSession(): Promise<void> {
  const target = removing.value;
  if (!target) return;
  const ok = await act(
    () =>
      apiSend("delete", "/games/{slug}/sessions/{sessionId}/", {
        slug: slug.value,
        sessionId: target.session.id,
      }),
    "Session supprimée.",
    "Erreur lors de la suppression de la session.",
    { errorIn: dialogError },
  );
  if (ok) removeOpen.value = false;
}

const dialogs = { alert: alertOpen, notify: notifyOpen, archive: archiveOpen };
function show(name: keyof typeof dialogs): void {
  dialogError.value = "";
  dialogs[name].value = true;
}

// ── "One-shot ponctuel": carry the campaign's players over ─────────────────

const branchSource = computed(() =>
  typeof route.query.branch_from === "string" ? route.query.branch_from : null,
);
const branchOpen = ref(false);
const branchPlayers = ref<Schemas["PublicUser"][]>([]);

watch(
  [branchSource, canManage, () => page.state.value],
  async ([source, manage, state]) => {
    if (!source || !manage || state !== "ready" || branchOpen.value) return;
    try {
      const campaign = await apiGet("/games/{slug}/page/", { slug: source });
      branchPlayers.value = campaign.players;
      dialogError.value = "";
      branchOpen.value = true;
    } catch {
      // The campaign is gone: nothing to carry over.
      void dropBranchQuery();
    }
  },
  { immediate: true },
);
function dropBranchQuery(): Promise<unknown> {
  const { branch_from: _dropped, ...query } = route.query;
  return router.replace({ query });
}
watch(branchOpen, (open) => {
  if (!open && branchSource.value) void dropBranchQuery();
});
async function carryOver(ids: string[]): Promise<void> {
  const source = branchSource.value;
  if (!source) return;
  const ok = await act(
    () =>
      apiSend("post", "/games/{slug}/players/carry-over/", params.value, {
        source_slug: source,
        player_ids: ids,
      }),
    "Liste des joueur·euses reportée sur le one-shot.",
    "Une erreur est survenue pendant le report des joueur·euses.",
    { errorIn: dialogError },
  );
  if (ok) branchOpen.value = false;
}
</script>

<template>
  <div>
    <template v-if="!game">
      <h1 ref="loadingHeading" class="text-center font-black text-2xl my-4">Annonce</h1>
      <LoadStatus
        :state="page.state.value"
        loading="Chargement de l'annonce…"
        not-found="Annonce introuvable."
        failed="Impossible de charger cette annonce."
      />
    </template>

    <template v-else>
      <PageTour
        v-if="isGm"
        :key="`manage-${slug}`"
        hint="first_manage"
        title="Votre première annonce à gérer ?"
        text="Une visite des actions de MJ : éditer, gérer les joueur·euses, les sessions, publier, archiver."
        :steps="MANAGE_TOUR"
      />
      <PageTour
        v-else
        :key="`game-${slug}`"
        hint="first_game"
        title="Première annonce ouverte ?"
        text="Une visite de la page d'une annonce : le scénario, les sessions, l'inscription."
        :steps="GAME_TOUR"
      />
      <GameHero :game="game" />

      <div role="status" class="empty:hidden mb-4">
        <div v-if="success" class="alert alert-success">
          <i class="ph ph-check-circle text-lg" aria-hidden="true"></i>
          <span>{{ success }}</span>
        </div>
      </div>
      <div v-if="failure" role="alert" class="alert alert-error mb-4">
        <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
        <span>{{ failure }}</span>
      </div>

      <div class="flex flex-col lg:flex-row gap-4">
        <div class="flex-1 min-w-0 space-y-4">
          <GameAbout :game="game" data-tour="game-about" />
          <div class="flex flex-col lg:flex-row gap-4">
            <GameSessions
              data-tour="game-sessions"
              :class="canManage ? 'flex-1 min-w-0' : 'w-full'"
              :game="game"
              :can-manage="canManage"
              :busy="busy"
              @add="openAddSession"
              @edit="openEditSession"
              @remove="openRemoveSession"
            />
            <GameActivity
              v-if="canManage"
              data-tour="game-activity"
              class="flex-1 min-w-0"
              :events="events.data.value"
              :state="events.state.value"
            />
          </div>
        </div>

        <div class="w-full lg:w-72 xl:w-80 flex-shrink-0 space-y-4">
          <GameRoster
            data-tour="game-roster"
            :game="game"
            :can-manage="canManage"
            :busy="busy"
            :error="rosterError"
            :remove="removePlayers"
            :add="addPlayer"
          />
          <GameActions
            data-tour="game-actions"
            :game="game"
            :logged-in="session.status === 'authenticated'"
            :can-manage="canManage"
            :is-gm="isGm"
            :is-player="isPlayer"
            :is-viewer="isViewer"
            :busy="busy"
            :discord-gave-up="discordGaveUp"
            @register="register"
            @follow="follow(true)"
            @unfollow="follow(false)"
            @alert="show('alert')"
            @notify="show('notify')"
            @add-session="openAddSession"
            @publish="publish"
            @close="setRegistrations(false)"
            @reopen="setRegistrations(true)"
            @archive="show('archive')"
          />
        </div>
      </div>

      <MessageDialog
        v-model:open="alertOpen"
        title="Signalement"
        icon="ph-bell"
        icon-class="text-warning-accent"
        label="Décrivez les faits :"
        placeholder="Décrivez la situation..."
        :hint="
          'Transmis directement aux admins.' +
          (isGm ? '' : ' Le·a MJ saura uniquement qu\'un signalement a été fait.')
        "
        submit-label="Signaler"
        submit-class="btn-warning"
        :busy="busy"
        :error="dialogError"
        @submit="sendAlert"
      />

      <template v-if="canManage">
        <MessageDialog
          v-model:open="notifyOpen"
          title="Notifier les joueur·euses"
          icon="ph-megaphone"
          icon-class="text-primary"
          label="Votre message :"
          placeholder="Écrivez le message à envoyer aux joueur·euses..."
          submit-label="Notifier"
          submit-class="btn-primary"
          :max-length="NOTIFY_MAX_LENGTH"
          :busy="busy"
          :error="dialogError"
          @submit="notify"
        />
        <ArchiveDialog
          v-model:open="archiveOpen"
          :game="game"
          :busy="busy"
          :error="dialogError"
          @archive="archive"
          @delete="deleteDraft"
        />
        <SessionDialog
          v-model:open="sessionOpen"
          :title="
            sessionForm.session ? `Éditer la session ${sessionForm.number}` : 'Ajouter une session'
          "
          :icon="sessionForm.session ? 'ph-pencil-simple' : 'ph-plus-circle'"
          :subtitle="sessionForm.session ? sessionLabel(sessionForm.session) : undefined"
          :submit-label="sessionForm.session ? 'Modifier' : 'Ajouter'"
          :start="sessionForm.start"
          :end="sessionForm.end"
          :busy="busy"
          :error="dialogError"
          @submit="saveSession"
        />
        <ModalDialog
          v-model:open="removeOpen"
          :title="`Supprimer la session ${removing?.number ?? ''}`"
          icon="ph-trash"
          icon-class=""
        >
          <p v-if="removing" class="text-sm text-base-content/70">
            {{ sessionLabel(removing.session) }}
          </p>
          <div class="alert alert-error text-sm mt-3">
            <i class="ph ph-warning" aria-hidden="true"></i>
            <span>Cette action est irréversible.</span>
          </div>
          <p v-if="dialogError" role="alert" class="text-sm text-error-accent mt-3">
            {{ dialogError }}
          </p>
          <div class="modal-action">
            <button type="button" class="btn" @click="removeOpen = false">Annuler</button>
            <button type="button" class="btn btn-error" :disabled="busy" @click="removeSession">
              Supprimer
            </button>
          </div>
        </ModalDialog>
        <BranchRosterDialog
          v-model:open="branchOpen"
          :players="branchPlayers"
          :busy="busy"
          :error="dialogError"
          @confirm="carryOver"
        />
      </template>
    </template>
  </div>
</template>
