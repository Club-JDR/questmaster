<script setup lang="ts">
/**
 * The game page's actions: sign up (after a 10-second read of the
 * announcement), follow as a spectator, the Discord
 * channel and the report button for the people taking part, then the GM's
 * actions, unfolded by one button.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import type { OptimisticState } from "@shared/composables/useOptimistic";
import { loginUrl } from "@shared/composables/useSession";
import { formatTime } from "@shared/format";

import type { GamePage } from "../../gameDetails";

const route = useRoute();

const props = defineProps<{
  game: GamePage;
  loggedIn: boolean;
  canManage: boolean;
  isGm: boolean;
  isPlayer: boolean;
  isViewer: boolean;
  /** The sign-up being sent, or accepted but not on the page yet. */
  signup: OptimisticState;
  busy: boolean;
  /** The GM's actions wait (the announcement is being edited). */
  locked: boolean;
  /** The Discord setup is still pending after the page stopped waiting for it. */
  discordGaveUp: boolean;
}>();

const emit = defineEmits<{
  register: [];
  follow: [];
  unfollow: [];
  alert: [];
  notify: [];
  pause: [];
  resume: [];
  archive: [];
  retrySetup: [];
}>();

const READ_SECONDS = 10;

const status = computed(() => props.game.status);
const showSignup = computed(() => !props.isGm && !props.isPlayer && status.value === "open");
const showFollow = computed(
  () => props.game.open_to_viewers && props.loggedIn && !props.isGm && !props.isPlayer,
);
const participant = computed(() => props.canManage || props.isPlayer);
const running = computed(() => status.value !== "archived" && status.value !== "draft");
const sync = computed(() => props.game.discord_sync);
const branchable = computed(() => props.game.type === "campaign" && running.value);
const pausable = computed(() => props.game.type === "campaign" && running.value);
const base = computed(() => `/annonces/${props.game.slug}`);

// The sign-up button waits a few seconds: "read the announcement first".
const countdown = ref(0);
let timer: ReturnType<typeof setInterval> | undefined;
function startCountdown(): void {
  clearInterval(timer);
  countdown.value = READ_SECONDS;
  timer = setInterval(() => {
    countdown.value -= 1;
    if (countdown.value <= 0) clearInterval(timer);
  }, 1000);
}
watch(
  () => showSignup.value && props.loggedIn,
  (counting) => {
    if (counting) startCountdown();
  },
  { immediate: true },
);
onBeforeUnmount(() => clearInterval(timer));

// The failed Discord setup: when its GM may have it tried again.
const retry = computed(() => props.game.discord_retry);
const retryAt = ref<string | null>(null);
let retryTimer: ReturnType<typeof setTimeout> | undefined;
watch(
  retry,
  (next) => {
    clearTimeout(retryTimer);
    const wait = next ? Date.parse(next.available_at) - Date.now() : 0;
    retryAt.value = next && wait > 0 ? formatTime(next.available_at) : null;
    if (wait > 0) retryTimer = setTimeout(() => (retryAt.value = null), wait);
  },
  { immediate: true },
);
onBeforeUnmount(() => clearTimeout(retryTimer));

// The GM's actions.
const unfolded = ref(false);
const managing = computed(() => unfolded.value && !props.locked);
const manageButton = ref<HTMLButtonElement | null>(null);
const ITEM = "btn btn-ghost btn-sm btn-block justify-start gap-2";

function fold(): void {
  unfolded.value = false;
  manageButton.value?.focus();
}
</script>

<template>
  <div class="space-y-2 sticky top-24">
    <template v-if="showSignup">
      <a v-if="!loggedIn" :href="loginUrl(route.fullPath)" class="btn btn-success btn-block gap-2" data-tour="game-signup">
        <i class="ph ph-sign-in" aria-hidden="true"></i> Connectez-vous pour vous inscrire
      </a>
      <template v-else>
        <button
          id="signup-btn"
          data-tour="game-signup"
          type="button"
          class="btn btn-success btn-block gap-2"
          :disabled="busy || countdown > 0 || signup !== 'idle'"
          aria-describedby="signup-hint"
          @click="emit('register')"
        >
          <i class="ph ph-check-circle" aria-hidden="true"></i>
            {{ signup === "idle" ? "S'inscrire" : signup === "sending" ? "Inscription…" : "Inscrit·e" }}
          <span v-if="countdown > 0" aria-hidden="true">({{ countdown }})</span>
        </button>
        <p id="signup-hint" class="text-xs text-base-content/70 text-center">
          Une inscription vaut engagement : lisez l'annonce et vérifiez vos disponibilités.
        </p>
      </template>
    </template>

    <button
      v-if="showFollow"
      type="button"
      class="btn btn-block gap-2"
      :class="isViewer ? 'btn-outline' : 'btn-secondary'"
      :disabled="busy"
      @click="isViewer ? emit('unfollow') : emit('follow')"
    >
      <i class="ph" :class="isViewer ? 'ph-eye-slash' : 'ph-eye'" aria-hidden="true"></i>
      {{ isViewer ? "Ne plus suivre" : "Suivre en tant que spectateur·ice" }}
    </button>

    <div v-if="participant && running" class="flex gap-2">
      <div class="flex flex-1" aria-live="polite">
        <div
          v-if="sync === 'pending' && !discordGaveUp"
          class="flex flex-1 items-center gap-2 rounded-box border border-base-300 px-3 py-2 text-sm"
        >
          <span class="loading loading-spinner loading-sm" aria-hidden="true"></span>
          <span>Salon Discord en cours de création…</span>
        </div>
        <p v-else-if="sync === 'pending'" class="flex flex-1 items-center text-sm">
          La création du salon Discord est toujours en cours, rafraîchissez la page dans un moment.
        </p>
        <div v-else-if="sync === 'failed'" class="alert alert-warning flex-1 text-sm">
          <i class="ph ph-warning" aria-hidden="true"></i>
          <div>
            <p>
              La création du salon Discord a échoué.
              <template v-if="!retry">Prévenez le·a MJ ou un·e administrateur·rice.</template>
              <template v-else-if="retry.remaining === 0">Contactez un·e administrateur·rice.</template>
              <template v-else-if="retryAt">Nouvel essai possible à {{ retryAt }}.</template>
            </p>
            <template v-if="retry && retry.remaining > 0">
              <button
                id="retrySetupButton"
                type="button"
                class="btn btn-sm btn-neutral mt-1"
                :disabled="busy || retryAt !== null"
                @click="emit('retrySetup')"
              >
                <i class="ph ph-arrow-clockwise" aria-hidden="true"></i> Réessayer
              </button>
              <p class="text-xs mt-1">
                {{ retry.remaining === 1 ? "1 essai restant" : `${retry.remaining} essais restants` }}
              </p>
            </template>
          </div>
        </div>
        <a v-else-if="game.channel_url" id="channel-btn" data-tour="game-channel" :href="game.channel_url" class="btn btn-primary flex-1 gap-2">
          <i class="ph ph-discord-logo" aria-hidden="true"></i> Discuter
        </a>
        <p v-else class="flex flex-1 items-center text-sm text-base-content/70">
          Pas de salon Discord pour cette annonce.
        </p>
      </div>
      <button
        id="alert-btn"
        type="button"
        class="btn btn-error gap-2"
        aria-label="Signaler"
        :disabled="busy"
        @click="emit('alert')"
      >
        <i class="ph ph-bell" aria-hidden="true"></i>
        <span class="hidden sm:inline" aria-hidden="true">Signaler</span>
      </button>
    </div>

    <section v-if="canManage" id="actionsPanel" data-tour="manage-panel" aria-label="Actions MJ">
      <button
        id="manageButton"
        ref="manageButton"
        type="button"
        class="btn btn-primary btn-block justify-between"
        aria-controls="manage-actions"
        :aria-expanded="managing"
        :disabled="locked"
        @click="unfolded = !unfolded"
      >
        <span class="flex items-center gap-2">
          <i class="ph ph-sliders-horizontal" aria-hidden="true"></i> Gérer l'annonce
        </span>
        <i class="ph" :class="managing ? 'ph-caret-up' : 'ph-caret-down'" aria-hidden="true"></i>
      </button>
      <ul
        v-show="managing"
        id="manage-actions"
        class="rounded-box bg-base-100 mt-2 p-2 space-y-1"
        @keydown.esc="fold"
      >
        <li v-if="running && game.channel">
          <button id="notifyButton" type="button" :class="ITEM" :disabled="busy" @click="emit('notify')">
            <i class="ph ph-megaphone" aria-hidden="true"></i> Notifier les joueur·euses
          </button>
        </li>
        <li v-if="game.paused_at">
          <button id="resumeButton" type="button" :class="ITEM" :disabled="busy" @click="emit('resume')">
            <i class="ph ph-play-circle" aria-hidden="true"></i> Reprendre la campagne
          </button>
        </li>
        <li v-else-if="pausable">
          <button id="pauseButton" type="button" :class="ITEM" :disabled="busy" @click="emit('pause')">
            <i class="ph ph-pause-circle" aria-hidden="true"></i> Mettre en pause
          </button>
        </li>
        <li v-if="branchable">
          <RouterLink id="branchButton" :to="`${base}/brancher/`" :class="ITEM" aria-describedby="branch-hint">
            <i class="ph ph-flow-arrow" aria-hidden="true"></i> Proposer un one-shot ponctuel
          </RouterLink>
          <p id="branch-hint" class="text-xs text-base-content/70 px-3">
            Pour remplacer une session annulée, en reprenant tout ou partie du groupe actuel.
          </p>
        </li>
        <li>
          <RouterLink id="cloneButton" :to="`${base}/cloner/`" :class="ITEM">
            <i class="ph ph-copy" aria-hidden="true"></i> Cloner
          </RouterLink>
        </li>
        <li v-if="status !== 'archived'" class="border-t border-base-300 pt-1">
          <button
            id="archiveButton"
            type="button"
            :class="[ITEM, 'text-error-accent']"
            :disabled="busy"
            @click="emit('archive')"
          >
            <template v-if="status === 'draft'">
              <i class="ph ph-trash" aria-hidden="true"></i> Supprimer le brouillon
            </template>
            <template v-else><i class="ph ph-archive" aria-hidden="true"></i> Archiver</template>
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>
