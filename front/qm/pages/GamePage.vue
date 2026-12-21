<script setup lang="ts">
/**
 * A game's page (`/annonces/<slug>/`): the announcement, its sessions and
 * players, and every action on it — sign up, follow, report; for its GM and
 * the admins: roster, sessions, notification, publish/close/reopen, archive,
 * the edition in place (`?edition=1`; a draft has its form, `GameFormPage.vue`),
 * and the roster step after "One-shot ponctuel" (`?branch_from=<slug>`).
 * Public; a draft is its GM's and the admins'.
 *
 * Each action calls the API, reloads the page's data and says what happened
 * in a live region; a dialog shows its own errors. Signing up and following show at
 * once on the lists; what is said, and what only players get, waits for the answer.
 * A published game follows its changes as they happen (`useLiveUpdates`): others'
 * sign-ups are announced, politely, once.
 */
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, watch, type Ref } from "vue";
import { onBeforeRouteUpdate, RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet, apiSend, ApiError, type Schemas } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useAction } from "@shared/composables/useAction";
import { useLiveUpdates } from "@shared/composables/useLiveUpdates";
import { useOptimistic } from "@shared/composables/useOptimistic";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { formatDate } from "@shared/format";

import AutoRefreshSwitch from "../components/AutoRefreshSwitch.vue";
import StaleToast from "../components/StaleToast.vue";
import AlertDialog from "../components/game/AlertDialog.vue";
import ArchiveDialog from "../components/game/ArchiveDialog.vue";
import BranchRosterDialog from "../components/game/BranchRosterDialog.vue";
import EditBar from "../components/game/EditBar.vue";
import GameAbout from "../components/game/GameAbout.vue";
import GameActions from "../components/game/GameActions.vue";
import GameActivity from "../components/game/GameActivity.vue";
import GameHero from "../components/game/GameHero.vue";
import GameRoster from "../components/game/GameRoster.vue";
import GameSessions from "../components/game/GameSessions.vue";
import MessageDialog from "../components/game/MessageDialog.vue";
import PauseDialog from "../components/game/PauseDialog.vue";
import RulesAcceptDialog from "../components/RulesAcceptDialog.vue";
import { flashOnNextPage } from "../flash";
import {
  actionError,
  canPublish,
  seemsFinished,
  withPlayer,
  withViewer,
  withoutViewer,
  type GamePage,
} from "../gameDetails";
import { useGameEditor } from "../gameEditor";
import { mustAccept, type RulesDocument } from "../rules";
import { gameKey, loadGame } from "../gamePage";
import { INVALID_DATES, type SessionBody } from "../sessionForm";
import { GAME_TOUR, MANAGE_TOUR } from "../tours";

// The edition's fields, loaded when it starts.
const GameBasicsFields = defineAsyncComponent(() => import("../components/forms/GameBasicsFields.vue"));
const GameScheduleFields = defineAsyncComponent(() => import("../components/forms/GameScheduleFields.vue"));
const GamePartyFields = defineAsyncComponent(() => import("../components/forms/GamePartyFields.vue"));
const GameTextFields = defineAsyncComponent(() => import("../components/forms/GameTextFields.vue"));
const GameToneFields = defineAsyncComponent(() => import("../components/forms/GameToneFields.vue"));
const ImageUrlField = defineAsyncComponent(() => import("../components/forms/ImageUrlField.vue"));

const POLL_MS = 5_000;
const GIVE_UP_MS = 120_000;
const PIN_MS = 8_000;
const NOTIFY_MAX_LENGTH = 1800;
const ALERT_MAX_LENGTH = 3500;
const PUBLISHED =
  "Annonce publiée. Le salon Discord et l'annonce sont en cours de création.";

const route = useRoute();
const router = useRouter();
const { session } = useSession();
const slug = computed(() => String(route.params.slug));

const page = useResource(() => loadGame(slug.value), {
  immediate: false,
  key: () => gameKey(slug.value),
});
const events = useResource(() => apiGet("/games/{slug}/events/", { slug: slug.value }), {
  immediate: false,
});

const shown = useOptimistic(page.data);
const game = shown.data;
const me = computed(() => session.user);
const isGm = computed(() => !!me.value && game.value?.gm.id === me.value.id);
const canManage = computed(() => isGm.value || !!me.value?.is_admin);
// As the API knows it: the Discord channel and the report come with a confirmed sign-up.
const isPlayer = computed(
  () => !!me.value && !!page.data.value?.players.some((player) => player.id === me.value?.id),
);
const isViewer = computed(
  () => !!me.value && !!game.value?.viewers.some((viewer) => viewer.id === me.value?.id),
);

watch(
  slug,
  () => {
    shown.drop();
    void page.load();
  },
  { immediate: true },
);

// After an in-app navigation the router focuses the "Annonce" heading shown while
// loading (front/shared/a11y.ts); the game's own heading replaces it, so focus follows.
const loadingHeading = ref<HTMLElement | null>(null);
async function onGame(data: GamePage | null, previous?: GamePage | null): Promise<void> {
  if (!data) return;
  document.title = pageTitle(data.name);
  if (previous || document.activeElement !== loadingHeading.value) return;
  await nextTick();
  const heading = document.querySelector<HTMLElement>("main h1");
  if (heading) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
}
watch(game, onGame, { immediate: true });
// A change of query (the edition) puts the route's title back.
watch(
  () => route.fullPath,
  () => {
    if (game.value?.slug === slug.value) document.title = pageTitle(game.value.name);
  },
);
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
const sessionError = ref("");

// A success is pinned for a while, then stays at its place above the game.
const pinned = ref(false);
let pinTimer: ReturnType<typeof setTimeout> | undefined;
function holdPin(): void {
  clearTimeout(pinTimer);
}
function pinForAWhile(): void {
  clearTimeout(pinTimer);
  pinTimer = setTimeout(() => (pinned.value = false), PIN_MS);
}
watch(success, (message) => {
  pinned.value = message !== "";
  if (message) pinForAWhile();
  else holdPin();
});
onBeforeUnmount(holdPin);

async function reload(): Promise<void> {
  await page.refresh();
  if (canManage.value) await events.refresh();
}

/**
 * Run an action: on success reload and say so; on failure show the French
 * message, in the open dialog or the card when it comes from there (`errorIn`).
 * `optimistic` shows its result meanwhile.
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
    optimistic,
  }: {
    errorIn?: Ref<string>;
    overrides?: Record<string, string>;
    optimistic?: (game: GamePage) => GamePage;
  } = {},
): Promise<boolean> {
  return run(
    async () => {
      success.value = "";
      failure.value = "";
      dialogError.value = "";
      rosterError.value = "";
      sessionError.value = "";
      if (optimistic) shown.begin(optimistic);
      await task();
      shown.confirm();
      await reload();
      success.value = done;
    },
    async (error) => {
      shown.drop();
      errorIn.value = actionError(error, fallback, overrides);
      // Part of a multi-step action (removing several players) may have applied.
      await reload();
    },
  );
}

const params = computed(() => ({ slug: slug.value }));

// ── Live updates ───────────────────────────────────────────────────────────

/** Who signed up while the visitor was looking, for screen readers. */
const arrivals = ref("");

function announceArrivals(before: Set<string> | null, shownSlug: string): void {
  const data = page.data.value;
  if (!before || data?.slug !== shownSlug) return;
  const names = data.players
    .filter((player) => !before.has(player.id) && player.id !== me.value?.id)
    .map((player) => player.name);
  if (!names.length) return;
  arrivals.value =
    names.length === 1
      ? `${names[0]} s'est inscrit·e à la partie.`
      : `Nouvelles inscriptions : ${names.join(", ")}.`;
}

// Seats, players, status and the Discord channel change as others act. Live for a
// published game; otherwise when going back to the tab, and every few seconds while
// the Discord channel is created. Not while a dialog is open or the announcement edited.
const {
  enabled: refreshEnabled,
  state: refreshState,
  live,
} = useLiveUpdates(
  async () => {
    const shownSlug = slug.value;
    const before = page.data.value ? new Set(page.data.value.players.map((player) => player.id)) : null;
    await reload();
    announceArrivals(before, shownSlug);
    return page.state.value !== "failed";
  },
  {
    topic: () => {
      const data = page.data.value;
      return data?.slug === slug.value && data.status !== "draft" ? { game: data.id } : null;
    },
    everyMs: POLL_MS,
    periodic: (isLive) => !isLive && game.value?.discord_sync === "pending",
    ready: () => page.state.value === "ready" && !busy.value,
    held: () => editor.state.value !== "closed" || document.querySelector("dialog[open]") !== null,
  },
);

// ── Edition in place ───────────────────────────────────────────────────────

const editor = useGameEditor(slug);
const { values: editValues, options: editOptions, dirty: editDirty, movableSession, moveFirstSession } = editor;
const editing = computed(() => editor.state.value === "open");
/** Asking what to do with the unsaved changes. */
const leaving = ref(false);
const descriptionInvalid = ref(false);
const texts = ref<{ focusDescription: () => void } | null>(null);
const editSwitch = ref<HTMLInputElement | null>(null);

const editable = computed(
  () => canManage.value && (game.value?.status === "open" || game.value?.status === "closed"),
);
const editionAsked = computed(() => route.query.edition === "1");

async function askEdition(on: boolean): Promise<void> {
  const { edition: _dropped, ...query } = route.query;
  if (on) await router.push({ query: { ...query, edition: "1" } });
  else await router.replace({ query });
}

/** Back to reading, what was typed forgotten. */
async function stopEditing(): Promise<void> {
  leaving.value = false;
  descriptionInvalid.value = false;
  editor.close();
  await askEdition(false);
  await nextTick();
  editSwitch.value?.focus();
}

watch(
  [editionAsked, editable, slug],
  async ([asked, allowed, now], [, , before]) => {
    if (before !== undefined && now !== before) editor.close();
    if (!asked || !allowed) {
      if (editor.state.value === "loading" || (!asked && !editDirty.value)) editor.close();
      return;
    }
    if (editor.state.value !== "closed") return;
    success.value = "";
    failure.value = "";
    try {
      await editor.open();
    } catch (error) {
      failure.value = actionError(error, "Impossible de charger les champs de l'annonce.");
      await stopEditing();
    }
  },
  { immediate: true },
);

// The browser's Back leaves the edition: not without asking.
onBeforeRouteUpdate((to, from) => {
  if (to.path !== from.path || to.query.edition === "1" || !editing.value || !editDirty.value) return true;
  leaving.value = true;
  return false;
});

function switchEdition(event: Event): void {
  const box = event.target as HTMLInputElement;
  const on = box.checked;
  // Shows the mode: the one asked for only once the page is in it.
  box.checked = editing.value;
  if (on) void askEdition(true);
  else if (editDirty.value) leaving.value = true;
  else void stopEditing();
}

watch(
  () => editValues.value?.description,
  (description) => {
    if (description?.trim()) descriptionInvalid.value = false;
  },
);

async function saveEdition(): Promise<void> {
  if (editor.busy.value) return;
  leaving.value = false;
  if (!editValues.value?.description.trim()) {
    descriptionInvalid.value = true;
    texts.value?.focusDescription();
    return;
  }
  const fields = document.querySelectorAll<HTMLInputElement | HTMLSelectElement>(
    "[data-game-edit] input, [data-game-edit] select",
  );
  const invalid = [...fields].find((field) => !field.checkValidity());
  if (invalid) {
    invalid.reportValidity();
    return;
  }
  const changed = editDirty.value;
  const saved = await editor.save();
  if (!saved) return;
  await stopEditing();
  if (!changed) return;
  // Renamed: its address follows.
  if (saved !== slug.value) await router.replace(`/annonces/${saved}/`);
  await reload();
  success.value = "Annonce modifiée.";
  await nextTick();
  editSwitch.value?.focus();
}

// ── Discord setup ──────────────────────────────────────────────────────────

// Followed by the live updates (or the poll without them); past a while, the page
// stops promising it.
const discordGaveUp = ref(false);
let giveUpTimer: ReturnType<typeof setTimeout> | undefined;

function stopWaiting(): void {
  clearTimeout(giveUpTimer);
  giveUpTimer = undefined;
  discordGaveUp.value = false;
}
watch(
  () => [game.value?.discord_sync, game.value?.slug] as const,
  ([sync, shownSlug], before) => {
    // Said once, to those the channel is for.
    if (before?.[0] === "pending" && before[1] === shownSlug && (canManage.value || isPlayer.value)) {
      if (sync === "done") success.value = "Le salon Discord est prêt.";
      else if (sync === "failed") {
        success.value = "";
        failure.value = "Le salon Discord n'a pas pu être créé.";
      }
    }
    if (sync !== "pending" || before?.[1] !== shownSlug) stopWaiting();
    if (sync === "pending" && !giveUpTimer) {
      giveUpTimer = setTimeout(() => (discordGaveUp.value = true), GIVE_UP_MS);
    }
  },
  { immediate: true },
);
onBeforeUnmount(stopWaiting);

// ── Player actions ─────────────────────────────────────────────────────────

/** The member as the page's lists show people. */
function asPerson(user: NonNullable<typeof me.value>): Schemas["PublicUser"] {
  return { id: user.id, name: user.name, avatar: user.avatar };
}

// The rules to accept first: the general ones to register, the GMs' to publish one's game.
const rulesDocument = ref<RulesDocument>("general");
const rulesOpen = ref(false);
let afterRules: (() => void) | null = null;
function withRules(document: RulesDocument, action: () => void): void {
  if (!mustAccept(me.value, document)) return action();
  rulesDocument.value = document;
  afterRules = action;
  rulesOpen.value = true;
}
function rulesAccepted(): void {
  const action = afterRules;
  afterRules = null;
  action?.();
}

const registering = ref(false);
function register(): void {
  withRules("general", () => void signUp());
}
async function signUp(): Promise<void> {
  const user = me.value;
  if (!user || busy.value) return;
  registering.value = true;
  await act(
    () => apiSend("post", "/games/{slug}/register/", params.value),
    "Vous êtes inscrit·e.",
    "Une erreur est survenue pendant l'inscription.",
    {
      overrides: {
        GM_CANNOT_REGISTER: "Vous ne pouvez pas vous inscrire à votre propre partie.",
        DUPLICATE_REGISTRATION: "Vous êtes déjà inscrit·e à cette partie.",
      },
      optimistic: (data) => withPlayer(data, asPerson(user)),
    },
  );
}
// Not at the answer: the reload after an accepted sign-up may have failed.
watch(shown.state, (state) => {
  if (state === "idle") registering.value = false;
});

function follow(on: boolean): void {
  const user = me.value;
  if (!user) return;
  void act(
    () => apiSend("post", on ? "/games/{slug}/follow/" : "/games/{slug}/unfollow/", params.value),
    on ? "Vous suivez maintenant cette annonce." : "Vous ne suivez plus cette annonce.",
    "Impossible de suivre cette annonce.",
    {
      optimistic: (data) =>
        on ? withViewer(data, asPerson(user)) : withoutViewer(data, user.id),
    },
  );
}

const alertOpen = ref(false);
const reporterRole = computed(() => {
  if (isGm.value) return "gm";
  return isPlayer.value ? "player" : "admin";
});
async function sendAlert(body: Schemas["GameAlert"]): Promise<void> {
  const ok = await act(
    () => apiSend("post", "/games/{slug}/alert/", params.value, body),
    "Signalement effectué.",
    "Une erreur est survenue lors du signalement.",
    {
      errorIn: dialogError,
      overrides: {
        VALIDATION_ERROR: "Le signalement est incomplet : vérifiez la personne, la session et le message.",
        VIEWING_AS: "Un signalement ne se fait pas au nom d'un membre en l'incarnant.",
      },
    },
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
    const overflow = typeof error.details.overflow === "number" ? `${error.details.overflow} ` : "";
    return (
      `Le message est trop long de ${overflow}caractères une fois ` +
      "les mentions des joueur·euses ajoutées. Raccourcissez-le et réessayez."
    );
  }
  if (error instanceof ApiError && error.details.field === "channel") {
    return "Cette annonce n'a pas de salon Discord associé.";
  }
  return actionError(error, "Une erreur est survenue lors de la notification.", {
    VALIDATION_ERROR: "Le message de notification est vide.",
    VIEWING_AS: "Les joueur·euses ne se notifient pas au nom d'un·e MJ en l'incarnant.",
  });
}

/** A lifecycle action refused in a view-as session: the game's log would credit the GM. */
const LIFECYCLE_ERRORS = { VIEWING_AS: "Quittez l'incarnation pour changer le statut de cette annonce." };

function publish(): void {
  const send = () =>
    void act(
      () => apiSend("post", "/games/{slug}/publish/", params.value, {}),
      PUBLISHED,
      "Impossible de publier cette annonce.",
      { overrides: LIFECYCLE_ERRORS },
    );
  // An admin publishing someone's game cannot accept for them: the API words it.
  if (isGm.value) withRules("gm", send);
  else send();
}

function retrySetup(): void {
  void act(
    () => apiSend("post", "/games/{slug}/discord-setup/retry/", params.value),
    "Nouvel essai lancé.",
    "Impossible de relancer la création du salon Discord.",
    { overrides: { ...LIFECYCLE_ERRORS, RATE_LIMITED: "Trop d'essais en peu de temps. Réessayez plus tard." } },
  );
}

function setRegistrations(open: boolean): void {
  const name = game.value?.name ?? "";
  void act(
    () => apiSend("post", open ? "/games/{slug}/reopen/" : "/games/{slug}/close/", params.value),
    `Annonce ${name} ${open ? "ouverte" : "fermée"}.`,
    "Une erreur est survenue pendant la modification de statut.",
    { overrides: LIFECYCLE_ERRORS },
  );
}

const pauseOpen = ref(false);
async function pause(until: string | null): Promise<void> {
  const ok = await act(
    () => apiSend("post", "/games/{slug}/pause/", params.value, { until }),
    until ? `Campagne en pause jusqu'au ${formatDate(until, "numeric")}.` : "Campagne en pause.",
    "Impossible de mettre cette campagne en pause.",
    { errorIn: dialogError, overrides: LIFECYCLE_ERRORS },
  );
  if (ok) pauseOpen.value = false;
}
function resume(): void {
  void act(
    () => apiSend("post", "/games/{slug}/resume/", params.value),
    "La campagne a repris.",
    "Impossible de reprendre cette campagne.",
    { overrides: LIFECYCLE_ERRORS },
  );
}

const archiveOpen = ref(false);
async function archive(awardTrophies: boolean): Promise<void> {
  const name = game.value?.name ?? "";
  const ok = await act(
    () => apiSend("post", "/games/{slug}/archive/", params.value, { award_trophies: awardTrophies }),
    `Annonce ${name} archivée.`,
    "Une erreur est survenue pendant la modification de statut.",
    { errorIn: dialogError, overrides: LIFECYCLE_ERRORS },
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
      await router.push("/");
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
function saveSession(task: () => Promise<unknown>, done: string): Promise<boolean> {
  return act(task, done, "Une erreur est survenue pendant l'enregistrement de la session.", {
    errorIn: sessionError,
    overrides: { VALIDATION_ERROR: INVALID_DATES },
  });
}
function addSession(body: SessionBody): Promise<boolean> {
  return saveSession(
    () => apiSend("post", "/games/{slug}/sessions/", params.value, body),
    "Session ajoutée.",
  );
}
function editSession(sessionId: number, body: SessionBody): Promise<boolean> {
  return saveSession(
    () => apiSend("patch", "/games/{slug}/sessions/{sessionId}/", { slug: slug.value, sessionId }, body),
    "Session modifiée.",
  );
}
function removeSession(sessionId: number): Promise<boolean> {
  return act(
    () => apiSend("delete", "/games/{slug}/sessions/{sessionId}/", { slug: slug.value, sessionId }),
    "Session supprimée.",
    "Erreur lors de la suppression de la session.",
    { errorIn: sessionError },
  );
}

const dialogs = { alert: alertOpen, notify: notifyOpen, pause: pauseOpen, archive: archiveOpen };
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
      <!-- The skeleton draws the hero where the title will be: the heading stays for screen readers.
           An error has its own. -->
      <h1 v-if="page.state.value === 'loading'" ref="loadingHeading" class="sr-only">Annonce</h1>
      <LoadStatus
        :state="page.state.value"
        :skeleton="page.data.value ? undefined : 'game'"
        loading="Chargement de l'annonce…"
        not-found="Annonce introuvable."
        failed="Impossible de charger cette annonce."
        page
        :retry="page.load"
      >
        <template v-if="page.state.value === 'not-found'" #actions>
          <RouterLink to="/annonces/" class="btn btn-primary">
            <i class="ph-bold ph-scroll" aria-hidden="true"></i> Voir les annonces
          </RouterLink>
          <RouterLink to="/" class="btn btn-ghost">
            <i class="ph-bold ph-house" aria-hidden="true"></i> Retour à l'accueil
          </RouterLink>
        </template>
      </LoadStatus>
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
      <GameHero :game="game">
        <template v-if="canManage" #action>
          <RouterLink
            v-if="game.status === 'draft'"
            id="editButton"
            data-tour="manage-edit"
            :to="`/annonces/${game.slug}/editer/`"
            class="btn btn-sm gap-1 -my-1"
          >
            <i class="ph ph-note-pencil" aria-hidden="true"></i> Éditer
          </RouterLink>
          <label
            v-else-if="editable"
            data-theme="nuit"
            data-tour="manage-edit"
            class="inline-flex items-center gap-2 rounded-full bg-base-100 text-base-content px-3 py-1 -my-1 text-sm font-bold cursor-pointer"
          >
            Édition
            <input
              id="editSwitch"
              ref="editSwitch"
              type="checkbox"
              role="switch"
              class="toggle toggle-primary toggle-sm"
              :checked="editing"
              @change="switchEdition"
            />
          </label>
        </template>
      </GameHero>

      <template v-if="editing && editValues">
        <EditBar
          :dirty="editDirty"
          :leaving="leaving"
          :busy="editor.busy.value"
          :error="editor.error.value"
          @save="saveEdition"
          @discard="stopEditing"
          @stay="leaving = false"
        />
        <section data-game-edit class="card bg-base-100 mb-4" aria-labelledby="edit-heading">
          <div class="card-body p-4">
            <h2
              id="edit-heading"
              class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
            >
              Infos pratiques
            </h2>
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <GameBasicsFields v-model="editValues" v-bind="editOptions" class="space-y-3" published />
              <GameScheduleFields
                v-model="editValues"
                v-model:move-session="moveFirstSession"
                :movable-session="movableSession"
                class="space-y-3"
              />
              <ImageUrlField v-model="editValues.img" />
            </div>
          </div>
        </section>
      </template>

      <!-- Pinned: the action may be far down the page. -->
      <div
        role="status"
        class="mb-4"
        :class="{ hidden: !success, 'flash-pinned sticky top-16 sm:top-20 z-40': success && pinned }"
        @mouseenter="holdPin"
        @mouseleave="pinForAWhile"
        @focusin="holdPin"
        @focusout="pinForAWhile"
      >
        <div v-if="success" class="alert alert-success">
          <i class="ph ph-check-circle text-lg" aria-hidden="true"></i>
          <span>{{ success }}</span>
          <button type="button" class="btn btn-sm btn-ghost btn-circle" aria-label="Fermer" @click="success = ''">
            <i class="ph ph-x text-lg" aria-hidden="true"></i>
          </button>
        </div>
      </div>
      <div
        v-if="canManage && !editing && canPublish(game)"
        class="alert alert-info mb-4"
        data-tour="manage-publish"
      >
        <i class="ph ph-megaphone-simple text-lg" aria-hidden="true"></i>
        <span>Pas encore annoncée sur Discord.</span>
        <button
          id="publishButton"
          type="button"
          class="btn btn-sm btn-neutral gap-1"
          :disabled="busy"
          @click="publish"
        >
          <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Publier sur Discord
        </button>
      </div>
      <div v-if="game.paused_at" id="pauseBanner" class="alert alert-info mb-4">
        <i class="ph ph-pause-circle text-lg" aria-hidden="true"></i>
        <!-- The buttons go under the text when there is no room beside it. -->
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span>
            Campagne en pause<template v-if="game.paused_until">
              jusqu'au {{ formatDate(game.paused_until) }}</template
            >.
          </span>
          <div v-if="canManage && !editing" class="flex flex-wrap gap-2">
            <button type="button" class="btn btn-sm btn-ghost" :disabled="busy" @click="show('pause')">
              {{ game.paused_until ? "Changer la date" : "Fixer une date" }}
            </button>
            <button type="button" class="btn btn-sm btn-neutral gap-1" :disabled="busy" @click="resume">
              <i class="ph ph-play" aria-hidden="true"></i> Reprendre
            </button>
          </div>
        </div>
      </div>
      <div v-if="canManage && !editing && seemsFinished(game)" class="alert alert-warning mb-4">
        <i class="ph ph-flag-checkered text-lg" aria-hidden="true"></i>
        <span>Toutes les sessions sont passées : partie terminée ?</span>
        <button
          id="finishedButton"
          type="button"
          class="btn btn-sm btn-neutral gap-1"
          :disabled="busy"
          @click="show('archive')"
        >
          <i class="ph ph-archive" aria-hidden="true"></i> Archiver…
        </button>
      </div>
      <div
        v-if="failure"
        role="alert"
        class="alert alert-error mb-4 flash-pinned sticky top-16 sm:top-20 z-40"
      >
        <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
        <span>{{ failure }}</span>
        <button type="button" class="btn btn-sm btn-ghost btn-circle" aria-label="Fermer" @click="failure = ''">
          <i class="ph ph-x text-lg" aria-hidden="true"></i>
        </button>
      </div>

      <!-- A draft changes only by its GM's hand. -->
      <div v-if="game.status !== 'draft'" class="mb-4">
        <AutoRefreshSwitch
          v-model="refreshEnabled"
          :state="refreshState"
          :every-ms="game.discord_sync === 'pending' ? POLL_MS : undefined"
          :live="live"
        />
      </div>
      <p class="sr-only" aria-live="polite">{{ arrivals }}</p>

      <div class="flex flex-col lg:flex-row gap-4">
        <div class="flex-1 min-w-0 space-y-4">
          <div v-if="editing && editValues" data-game-edit class="space-y-4">
            <GameTextFields
              ref="texts"
              v-model="editValues"
              :description-invalid="descriptionInvalid"
            />
            <GameToneFields v-model="editValues" />
          </div>
          <GameAbout v-else :game="game" data-tour="game-about" />
          <div class="flex flex-col lg:flex-row gap-4">
            <GameSessions
              data-tour="game-sessions"
              :class="canManage ? 'flex-1 min-w-0' : 'w-full'"
              :game="game"
              :can-manage="canManage"
              :busy="busy"
              :locked="editing"
              :error="sessionError"
              :add="addSession"
              :edit="editSession"
              :remove="removeSession"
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
            :locked="editing"
            :error="rosterError"
            :remove="removePlayers"
            :add="addPlayer"
            @registrations="setRegistrations"
          >
            <template v-if="editing && editValues" #edit>
              <GamePartyFields
                v-model="editValues"
                data-game-edit
                class="space-y-3 text-left text-sm text-base-content"
              />
            </template>
          </GameRoster>
          <GameActions
            data-tour="game-actions"
            :game="game"
            :logged-in="session.status === 'authenticated'"
            :can-manage="canManage"
            :is-gm="isGm"
            :is-player="isPlayer"
            :is-viewer="isViewer"
            :signup="registering ? shown.state.value : 'idle'"
            :busy="busy"
            :locked="editing"
            :discord-gave-up="discordGaveUp"
            @register="register"
            @follow="follow(true)"
            @unfollow="follow(false)"
            @alert="show('alert')"
            @notify="show('notify')"
            @pause="show('pause')"
            @resume="resume"
            @archive="show('archive')"
            @retry-setup="retrySetup"
          />
        </div>
      </div>

      <AlertDialog
        v-if="me"
        v-model:open="alertOpen"
        :table="{ gm: game.gm, players: game.players, sessions: game.sessions }"
        :game-name="game.name"
        :me-id="me.id"
        :role="reporterRole"
        :max-length="ALERT_MAX_LENGTH"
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
          limit-note="les mentions des joueur·euses s'ajoutent en plus"
          :busy="busy"
          :error="dialogError"
          @submit="notify"
        />
        <PauseDialog
          v-model:open="pauseOpen"
          :game="game"
          :busy="busy"
          :error="dialogError"
          @submit="pause"
        />
        <ArchiveDialog
          v-model:open="archiveOpen"
          :game="game"
          :busy="busy"
          :error="dialogError"
          @archive="archive"
          @delete="deleteDraft"
        />
        <BranchRosterDialog
          v-model:open="branchOpen"
          :players="branchPlayers"
          :busy="busy"
          :error="dialogError"
          @confirm="carryOver"
        />
      </template>
    </template>
    <RulesAcceptDialog v-model:open="rulesOpen" :document="rulesDocument" @accepted="rulesAccepted" />
    <StaleToast :stale="page.stale.value" />
  </div>
</template>
