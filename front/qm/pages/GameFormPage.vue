<script setup lang="ts">
/**
 * The game form (`/annonce/`, `/annonces/<slug>/editer/`, `.../cloner/`,
 * `.../brancher/`), its mode from the route (`meta.gameForm`):
 *
 * - new: the GM's saved defaults (`/users/me/game-form-defaults/`);
 * - edit: the game's values, publishing offered for a draft (an open or closed
 *   game is edited on its own page instead: `GamePage.vue`, `?edition=1`);
 * - clone: a new game starting from another's values;
 * - branch ("One-shot ponctuel"): a new one-shot with the campaign's system,
 *   VTT and headcount, created then opened silently, landing on the game page
 *   with `?branch_from=` for the roster step.
 *
 * Saving creates or updates the game, then publishes it when asked; a past
 * start date is confirmed first (the API refuses it otherwise). The game page
 * says what happened (`flashOnNextPage`). What is typed and not saved is kept in
 * the browser (`gameDraft.ts`) and offered on the next visit.
 */
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet, apiSend, ApiError, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { formatShortDateTime } from "@shared/format";

import GameFormFields from "../components/forms/GameFormFields.vue";
import ImageUrlField from "../components/forms/ImageUrlField.vue";
import RulesAcceptDialog from "../components/RulesAcceptDialog.vue";
import { flashOnNextPage } from "../flash";
import { draftKey, useGameDraft } from "../gameDraft";
import { mustAccept } from "../rules";
import { POST_TOUR } from "../tours";
import {
  FORM_TITLES,
  isPastDate,
  offeredEvents,
  saveError,
  savedMessage,
  toPayload,
  valuesFromDefaults,
  valuesFromGame,
  type GameDetail,
  type GameFormAction,
  type GameFormMode,
  type GameFormValues,
} from "../gameForm";
import { useUnsavedGuard } from "../unsaved";

type SpecialEvent = Schemas["SpecialEvent"];

interface Ready {
  kind: "ready";
  values: GameFormValues;
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  events: SpecialEvent[];
  /** The game edited or cloned. */
  game: GameDetail | null;
  /** The campaign a one-shot is branched off. */
  source: { slug: string; name: string } | null;
}
interface Refused {
  kind: "refused";
  message: string;
  /** The game page to go back to. */
  back: string | null;
}

/** Edited on its own page. */
interface Moved {
  kind: "moved";
  to: string;
}

const NOT_A_GM = "Vous devez être MJ pour poster une annonce.";
const POSTING_BLOCKED =
  "Vous n'êtes pas autorisé·e à poster des annonces. Contactez un·e administrateur·rice.";
const NOT_THE_GM = "Seul·e le·a MJ de cette annonce ou un·e administrateur·rice peut la modifier.";
const NOT_BRANCHABLE = "Seule une campagne publiée peut être branchée en one-shot.";

const route = useRoute();
const router = useRouter();
const { session, ready } = useSession();

const mode = computed<GameFormMode>(() => route.meta.gameForm ?? "new");
const slug = computed(() => (route.params.slug ? String(route.params.slug) : ""));
const heading = computed(() => FORM_TITLES[mode.value]);
const gamePath = (gameSlug: string) => `/annonces/${gameSlug}/`;

function refused(message: string, back: string | null = null): Refused {
  return { kind: "refused", message, back };
}

type Start = Pick<Ready, "values" | "game" | "source">;

/** The refusal an API error stands for when branching, or null for an unexpected one. */
function branchRefusal(error: unknown): Refused | null {
  if (!(error instanceof ApiError)) return null;
  if (error.code === "GAME_NOT_BRANCHABLE") return refused(NOT_BRANCHABLE, gamePath(slug.value));
  return error.status === 403 ? refused(NOT_THE_GM, gamePath(slug.value)) : null;
}

async function loadBranch(): Promise<Start | Refused> {
  try {
    const branch = await apiGet("/games/{slug}/branch-defaults/", { slug: slug.value });
    return { values: valuesFromDefaults(branch.defaults), game: null, source: branch.source };
  } catch (error) {
    const refusal = branchRefusal(error);
    if (refusal) return refusal;
    throw error;
  }
}

async function loadGame(): Promise<Start | Refused | Moved> {
  const game = await apiGet("/games/{slug}/", { slug: slug.value });
  const user = session.user;
  const mayEdit = !!user && (game.gm_id === user.id || user.is_admin);
  if (!mayEdit) return refused(NOT_THE_GM, gamePath(game.slug));
  const live = game.status === "open" || game.status === "closed";
  if (mode.value === "edit" && live) return { kind: "moved", to: `${gamePath(game.slug)}?edition=1` };
  return { values: valuesFromGame(game), game, source: null };
}

async function loadStart(): Promise<Start | Refused | Moved> {
  if (mode.value === "new") {
    return { values: valuesFromDefaults(await apiGet("/users/me/game-form-defaults/")), game: null, source: null };
  }
  return mode.value === "branch" ? loadBranch() : loadGame();
}

async function loadForm(): Promise<Ready | Refused | Moved> {
  await ready;
  const user = session.user;
  if (mode.value !== "edit") {
    // An admin may clone or branch any game without being a GM (`loadStart`).
    const allowed = user?.is_gm || (mode.value !== "new" && user?.is_admin);
    if (!user || !allowed) return refused(NOT_A_GM);
    if (!user.can_post_games) return refused(POSTING_BLOCKED);
  }
  const [start, systems, vtts, events] = await Promise.all([
    loadStart(),
    apiGet("/systems/"),
    apiGet("/vtts/"),
    apiGet("/special-events/"),
  ]);
  if ("kind" in start) return start;
  return { kind: "ready", ...start, systems, vtts, events: offeredEvents(events, start.game) };
}

const form = useResource(loadForm, { immediate: false });
const loaded = computed(() => (form.data.value?.kind === "ready" ? form.data.value : null));
const refusal = computed(() => (form.data.value?.kind === "refused" ? form.data.value : null));

const values = ref<GameFormValues | null>(null);
const { saved: markSaved, dirty } = useUnsavedGuard(() => values.value);
const draft = useGameDraft(values, dirty);
const found = draft.found;
watch(
  () => form.data.value,
  (data) => {
    if (data?.kind === "moved") void router.replace(data.to);
  },
);
watch(loaded, (data) => {
  values.value = data ? structuredClone(data.values) : null;
  markSaved();
  const user = session.user;
  // An admin viewing as a member keeps nothing in that member's name.
  if (data && user) {
    draft.start(user.impersonator ? null : draftKey(user.id, mode.value, slug.value), data.values);
  }
});
/** The game was saved since (from another tab or device, or by an admin). */
const outdated = computed(
  () =>
    mode.value === "edit" &&
    found.value !== null &&
    JSON.stringify(found.value.base) !== JSON.stringify(loaded.value?.values),
);
async function decideDraft(restore: boolean): Promise<void> {
  draft.decide(restore);
  // Its buttons are gone.
  await nextTick();
  document.getElementById("game_name")?.focus();
}
watch([mode, slug], () => void form.load(), { immediate: true });

/** Editing a game already published: event locked, no publishing. */
const published = computed(() => mode.value === "edit" && loaded.value?.game?.status !== "draft");

// ── Saving ──────────────────────────────────────────────────────────────────

const { busy, run } = useAction();
const error = ref<string | null>(null);
const descriptionInvalid = ref(false);
const pastDateOpen = ref(false);
const pendingAction = ref<GameFormAction>("draft");
const fields = ref<InstanceType<typeof GameFormFields> | null>(null);

watch(
  () => values.value?.description,
  (description) => {
    if (description?.trim()) descriptionInvalid.value = false;
  },
);

/** Create or update the game; its slug, or null when it failed. */
async function write(data: GameFormValues): Promise<string | null> {
  const body = toPayload(data);
  try {
    const game =
      mode.value === "edit"
        ? await apiSend("patch", "/games/{slug}/", { slug: slug.value }, body)
        : await apiSend("post", "/games/", {}, body);
    markSaved();
    return game.slug;
  } catch (error_) {
    error.value = saveError(error_);
    return null;
  }
}

async function publish(gameSlug: string, action: GameFormAction, allowPastDate: boolean): Promise<boolean> {
  try {
    await apiSend("post", "/games/{slug}/publish/", { slug: gameSlug }, {
      silent: action === "open-silent",
      allow_past_date: allowPastDate,
    });
    return true;
  } catch (error_) {
    const message = saveError(error_);
    if (mode.value === "edit") {
      error.value = message;
      if (error_ instanceof ApiError && error_.code === "PAST_DATE") pastDateOpen.value = true;
      if (gameSlug !== slug.value) await router.replace(`${gamePath(gameSlug)}editer/`);
    } else {
      // The draft exists now: fix it from its edit form.
      flashOnNextPage({ category: "warning", message });
      await router.push(`${gamePath(gameSlug)}editer/`);
    }
    return false;
  }
}

function landing(gameSlug: string): string {
  const path = gamePath(gameSlug);
  return mode.value === "branch" && loaded.value?.source
    ? `${path}?${new URLSearchParams({ branch_from: loaded.value.source.slug })}`
    : path;
}

async function save(action: GameFormAction, allowPastDate = false): Promise<void> {
  const data = values.value;
  if (!data || busy.value) return;
  if (!data.description.trim()) {
    descriptionInvalid.value = true;
    fields.value?.focusDescription();
    return;
  }
  const publishing = action !== "draft" && !published.value;
  if (publishing && !allowPastDate && isPastDate(data.date)) {
    pendingAction.value = action;
    pastDateOpen.value = true;
    return;
  }
  // One's own announcement: the GMs' rules first (an admin's publish for a GM is worded by the API).
  const ownGame = !loaded.value?.game || loaded.value.game.gm_id === session.user?.id;
  if (publishing && ownGame && mustAccept(session.user, "gm")) {
    afterRules = () => void save(action, allowPastDate);
    rulesOpen.value = true;
    return;
  }
  await run(
    async () => {
      error.value = null;
      const gameSlug = await write(data);
      if (!gameSlug) return;
      if (publishing && !(await publish(gameSlug, action, allowPastDate))) return;
      flashOnNextPage({ category: "success", message: savedMessage(mode.value, action, data.name.trim()) });
      await router.push(landing(gameSlug));
    },
    (failure) => {
      // `write` and `publish` word the API's refusals themselves: anything else.
      error.value = saveError(failure);
    },
  );
}

function onSubmit(event: Event): void {
  const submitter = (event as SubmitEvent).submitter as HTMLButtonElement | null;
  void save((submitter?.value as GameFormAction | undefined) || "draft");
}

const rulesOpen = ref(false);
let afterRules: (() => void) | null = null;
function rulesAccepted(): void {
  const action = afterRules;
  afterRules = null;
  action?.();
}

function confirmPastDate(): void {
  pastDateOpen.value = false;
  void save(pendingAction.value, true);
}

async function changeDate(): Promise<void> {
  pastDateOpen.value = false;
  await nextTick();
  const input = document.getElementById("game_date") as HTMLInputElement | null;
  input?.focus();
  try {
    input?.showPicker?.();
  } catch {
    // showPicker needs a user activation in some browsers: focus is enough.
  }
}
</script>

<template>
  <div>
    <PageTour
      v-if="mode === 'new' && session.user?.is_gm && session.user.can_post_games"
      hint="first_post"
      title="Première annonce à poster ?"
      text="Une visite du formulaire : ce qu'il faut renseigner, et ce que fait chaque bouton."
      :steps="POST_TOUR"
      :ready="!!(loaded && values)"
    />
    <h1 class="text-center font-black text-2xl my-4">
      <i class="ph" :class="heading.icon" aria-hidden="true"></i>
      <template v-if="mode === 'branch' && loaded?.source">
        One-shot ponctuel pour « {{ loaded.source.name }} »
      </template>
      <template v-else>{{ heading.title }}</template>
    </h1>

    <LoadStatus :state="form.state.value" :retry="form.load" loading="Chargement du formulaire…" not-found="Annonce introuvable." failed="Impossible de charger le formulaire.">
      <!-- GameFormFields (three cards of fields, the texts, the tone) beside the image and the buttons. -->
      <template v-if="!form.data.value" #skeleton>
        <div class="flex flex-col lg:flex-row gap-4">
          <div class="flex-1 min-w-0 space-y-4">
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-x-4 gap-y-3">
              <div v-for="card in 3" :key="card" class="card bg-base-100 shadow-md p-4 space-y-3">
                <SkeletonField v-for="index in 4" :key="index" />
              </div>
            </div>
            <div class="card bg-base-100">
              <div class="card-body p-4 space-y-3">
                <SkeletonField shape="editor" />
                <SkeletonField shape="editor" />
              </div>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div v-for="card in 3" :key="card" class="skeleton h-40"></div>
            </div>
          </div>
          <div class="w-full lg:w-64 xl:w-72 shrink-0 space-y-4">
            <div class="card bg-base-100">
              <div class="card-body p-4 space-y-2">
                <span class="block text-sm mb-0.5"><span class="skeleton inline-block align-middle h-4 w-16"></span></span>
                <div class="skeleton h-36 w-full"></div>
                <div class="skeleton h-8 w-full"></div>
                <p class="text-xs">
                  <span class="skeleton inline-block align-middle h-3 w-full"></span><br />
                  <span class="skeleton inline-block align-middle h-3 w-full"></span><br />
                  <span class="skeleton inline-block align-middle h-3 w-full"></span><br />
                  <span class="skeleton inline-block align-middle h-3 w-1/2"></span>
                </p>
              </div>
            </div>
            <div class="space-y-2">
              <div v-for="index in 3" :key="index" class="skeleton h-10 w-full"></div>
            </div>
          </div>
        </div>
      </template>
    </LoadStatus>

    <div v-if="refusal" role="alert" class="alert alert-warning max-w-2xl mx-auto">
      <i class="ph ph-warning text-lg" aria-hidden="true"></i>
      <span>{{ refusal.message }}</span>
      <RouterLink v-if="refusal.back" :to="refusal.back" class="btn btn-sm">Retour à l'annonce</RouterLink>
    </div>

    <div
      v-if="loaded && found"
      role="region"
      aria-label="Saisie non enregistrée"
      class="alert alert-info mb-4"
    >
      <i class="ph ph-clock-counter-clockwise text-lg" aria-hidden="true"></i>
      <div>
        <p>
          Une saisie non enregistrée du
          {{ formatShortDateTime(new Date(found.savedAt).toISOString()) }} a été retrouvée
          <template v-if="found.values.name.trim()">(« {{ found.values.name.trim() }} »)</template>.
          Tant que vous n'avez pas choisi, ce que vous tapez n'est pas gardé.
        </p>
        <p v-if="outdated" class="font-bold">
          L'annonce a été modifiée depuis : reprendre cette saisie puis enregistrer remplacera ces modifications.
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <button id="restoreDraft" type="button" class="btn btn-sm btn-neutral" @click="decideDraft(true)">
          Reprendre
        </button>
        <button id="dropDraft" type="button" class="btn btn-sm" @click="decideDraft(false)">Supprimer</button>
      </div>
    </div>

    <form v-if="loaded && values" @submit.prevent="onSubmit">
      <div class="flex flex-col lg:flex-row gap-4">
        <GameFormFields
          ref="fields"
          v-model="values"
          :systems="loaded.systems"
          :vtts="loaded.vtts"
          :events="loaded.events"
          :published="published"
          :description-invalid="descriptionInvalid"
        />

        <div class="w-full lg:w-64 xl:w-72 flex-shrink-0 space-y-4">
          <div class="card bg-base-100" data-tour="post-image">
            <div class="card-body p-4">
              <ImageUrlField v-model="values.img" />
            </div>
          </div>

          <div class="space-y-2 sticky top-24" :aria-busy="busy" data-tour="post-actions">
            <div v-if="error" role="alert" class="alert alert-error text-sm">
              <i class="ph ph-x-circle" aria-hidden="true"></i>
              <span>{{ error }}</span>
            </div>

            <button
              v-if="mode === 'branch'"
              type="submit"
              value="open-silent"
              class="btn btn-success btn-block gap-2"
              :disabled="busy"
            >
              <i class="ph ph-flow-arrow" aria-hidden="true"></i> Créer le one-shot
            </button>
            <template v-else>
              <button type="submit" value="draft" class="btn btn-outline btn-block gap-2" :disabled="busy">
                <i class="ph ph-floppy-disk" aria-hidden="true"></i>
                {{ mode === "edit" ? "Enregistrer les modifications" : "Brouillon" }}
              </button>
              <button
                type="submit"
                value="open-silent"
                class="btn btn-primary btn-block gap-2"
                :disabled="busy || published"
              >
                <i class="ph ph-play-circle" aria-hidden="true"></i> Ouvrir (sans publier)
              </button>
              <button type="submit" value="open" class="btn btn-success btn-block gap-2" :disabled="busy || published">
                <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Publier sur Discord
              </button>
              <RouterLink
                v-if="mode === 'edit'"
                :to="gamePath(slug)"
                class="btn btn-ghost btn-block btn-sm gap-1 mt-1"
              >
                <i class="ph ph-arrow-left" aria-hidden="true"></i> Retour à l'annonce
              </RouterLink>
            </template>
          </div>
        </div>
      </div>
    </form>

    <ModalDialog v-model:open="pastDateOpen" title="Date dans le passé" icon="ph-calendar-x" icon-class="text-warning-accent">
      <div role="alert" class="alert alert-warning text-sm mt-4">
        <i class="ph ph-warning" aria-hidden="true"></i>
        <span>La date de la partie est dans le passé. Sa première session sera créée dans le passé.</span>
      </div>
      <p class="text-sm text-base-content/70 mt-3">
        Vous pouvez modifier la date, ou publier quand même si c'est volontaire.
      </p>
      <div class="modal-action">
        <button type="button" class="btn" @click="changeDate">
          <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier la date
        </button>
        <button type="button" class="btn btn-warning" @click="confirmPastDate">
          <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Publier quand même
        </button>
      </div>
    </ModalDialog>
    <RulesAcceptDialog v-model:open="rulesOpen" document="gm" @accepted="rulesAccepted" />
  </div>
</template>
