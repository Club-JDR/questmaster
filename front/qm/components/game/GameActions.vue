<script setup lang="ts">
/**
 * The game page's actions: sign up (after a 10-second read of the
 * announcement, as on the Jinja page), follow as a spectator, the Discord
 * channel and the report button for the people taking part, then the GM's
 * panel. Edit, clone and "One-shot ponctuel" are still Jinja forms (links).
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { LOGIN_URL } from "@shared/composables/useSession";

import type { GamePage } from "../../gameDetails";

const props = defineProps<{
  game: GamePage;
  loggedIn: boolean;
  canManage: boolean;
  isGm: boolean;
  isPlayer: boolean;
  isViewer: boolean;
  busy: boolean;
  /** The Discord setup is still pending after the page stopped waiting for it. */
  discordGaveUp: boolean;
}>();

const emit = defineEmits<{
  register: [];
  follow: [];
  unfollow: [];
  alert: [];
  notify: [];
  manage: [];
  addSession: [];
  publish: [];
  close: [];
  reopen: [];
  archive: [];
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
const showPublish = computed(
  () =>
    running.value &&
    !props.game.msg_id &&
    sync.value === "done" &&
    props.game.players.length < props.game.party_size,
);
const branchable = computed(() => props.game.type === "campaign" && running.value);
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
</script>

<template>
  <div class="space-y-2 sticky top-24">
    <template v-if="showSignup">
      <a v-if="!loggedIn" :href="LOGIN_URL" class="btn btn-success btn-block gap-2" data-tour="game-signup">
        <i class="ph ph-sign-in" aria-hidden="true"></i> Connectez-vous pour vous inscrire
      </a>
      <template v-else>
        <button
          id="signup-btn"
          data-tour="game-signup"
          type="button"
          class="btn btn-success btn-block gap-2"
          :disabled="busy || countdown > 0"
          aria-describedby="signup-hint"
          @click="emit('register')"
        >
          <i class="ph ph-check-circle" aria-hidden="true"></i> S'inscrire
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
          <span>La création du salon Discord a échoué. Un·e administrateur·rice doit la relancer.</span>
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
        class="btn btn-warning gap-2"
        aria-label="Signaler"
        :disabled="busy"
        @click="emit('alert')"
      >
        <i class="ph ph-bell" aria-hidden="true"></i>
        <span class="hidden sm:inline" aria-hidden="true">Signaler</span>
      </button>
    </div>

    <section v-if="canManage" id="actionsPanel" data-tour="manage-panel" aria-labelledby="gm-actions-heading" class="space-y-2">
      <h2 id="gm-actions-heading" class="divider text-xs text-base-content/70">Actions MJ</h2>

      <div v-if="status !== 'archived'" class="flex gap-2">
        <RouterLink id="editButton" data-tour="manage-edit" :to="`${base}/editer/`" class="btn btn-primary btn-sm flex-1 gap-1">
          <i class="ph ph-note-pencil" aria-hidden="true"></i> Éditer
        </RouterLink>
        <button
          v-if="status !== 'draft'"
          id="manageButton"
          data-tour="manage-players"
          type="button"
          class="btn btn-primary btn-sm flex-1 gap-1"
          :disabled="busy"
          @click="emit('manage')"
        >
          <i class="ph ph-users" aria-hidden="true"></i> Gérer
        </button>
      </div>

      <button
        v-if="running && game.channel"
        id="notifyButton"
        data-tour="manage-notify"
        type="button"
        class="btn btn-primary btn-sm btn-block gap-1"
        :disabled="busy"
        @click="emit('notify')"
      >
        <i class="ph ph-megaphone" aria-hidden="true"></i> Notifier les joueur·euses
      </button>

      <button
        v-if="status !== 'draft'"
        id="addSessionButton"
        data-tour="manage-add-session"
        type="button"
        class="btn btn-primary btn-sm btn-block gap-1"
        :disabled="busy"
        @click="emit('addSession')"
      >
        <i class="ph ph-plus-circle" aria-hidden="true"></i> Ajouter une session
      </button>

      <template v-if="status !== 'archived'">
        <button
          v-if="showPublish"
          id="publishButton"
          data-tour="manage-publish"
          type="button"
          class="btn btn-primary btn-sm btn-block gap-1"
          :disabled="busy"
          @click="emit('publish')"
        >
          <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Publier
        </button>
        <button
          v-if="status === 'open'"
          id="statusButton"
          data-tour="manage-status"
          type="button"
          class="btn btn-primary btn-sm btn-block gap-1"
          :disabled="busy"
          @click="emit('close')"
        >
          <i class="ph ph-lock" aria-hidden="true"></i> Fermer les inscriptions
        </button>
        <button
          v-else-if="status === 'closed'"
          id="statusButton"
          data-tour="manage-status"
          type="button"
          class="btn btn-primary btn-sm btn-block gap-1"
          :disabled="busy"
          @click="emit('reopen')"
        >
          <i class="ph ph-lock-open" aria-hidden="true"></i> Ouvrir les inscriptions
        </button>
        <button
          id="archiveButton"
          data-tour="manage-archive"
          type="button"
          class="btn btn-sm btn-block btn-error gap-1"
          :disabled="busy"
          @click="emit('archive')"
        >
          <template v-if="status === 'draft'">
            <i class="ph ph-trash" aria-hidden="true"></i> Supprimer le brouillon
          </template>
          <template v-else><i class="ph ph-archive" aria-hidden="true"></i> Archiver</template>
        </button>
      </template>

      <template v-if="branchable">
        <RouterLink id="branchButton" data-tour="manage-clone" :to="`${base}/brancher/`" class="btn btn-sm btn-block gap-1" aria-describedby="branch-hint">
          <i class="ph ph-flow-arrow" aria-hidden="true"></i> One-shot ponctuel
        </RouterLink>
        <p id="branch-hint" class="text-xs text-base-content/70 text-center">
          Pour remplacer une session annulée, en reprenant tout ou partie du groupe actuel.
        </p>
      </template>
      <RouterLink v-else id="cloneButton" data-tour="manage-clone" :to="`${base}/cloner/`" class="btn btn-sm btn-block gap-1">
        <i class="ph ph-copy" aria-hidden="true"></i> Cloner
      </RouterLink>
    </section>
  </div>
</template>
