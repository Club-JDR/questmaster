<script setup lang="ts">
/**
 * The players card: count, avatars (four per row, each with a badge of its tier
 * on the game's system and a tooltip of its sessions there on QM), free seats,
 * the game's audience, the tiers' legend, then its spectators. Its GM and
 * the admins mark players with "×" then confirm their removal, and add members
 * (`RosterTools.vue`): only the marked players are ever removed. They open and
 * close the registrations with a switch. The `edit` slot replaces the audience
 * while the announcement is edited.
 */
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import {
  charactersLabel,
  emptySlots,
  EXPERIENCE_TIERS,
  experienceTier,
  playerStatsLines,
  xpLabel,
  type ExperienceTier,
  type GamePage,
} from "../../gameDetails";
import { memberPath } from "../../members";
import RosterTools from "./RosterTools.vue";
import ExperienceTierIcon from "./ExperienceTierIcon.vue";
import PlayerStatsTip from "./PlayerStatsTip.vue";
import UserAvatar from "@shared/components/UserAvatar.vue";

const props = defineProps<{
  game: GamePage;
  canManage: boolean;
  busy: boolean;
  /** Nothing can be changed here for now (the announcement is being edited). */
  locked: boolean;
  /** The last roster change's failure. */
  error: string;
  /** Removes players; whether it worked for all of them. */
  remove: (ids: string[]) => Promise<boolean>;
  /** Adds a member; whether it worked. */
  add: (id: string) => Promise<boolean>;
}>();

const emit = defineEmits<{ registrations: [open: boolean] }>();

function switchRegistrations(event: Event): void {
  const box = event.target as HTMLInputElement;
  const open = box.checked;
  // Shows the game's status: what is asked for only once it is done.
  box.checked = props.game.status === "open";
  if (!props.busy) emit("registrations", open);
}

const free = computed(() => emptySlots(props.game));

const TIERS = Object.keys(EXPERIENCE_TIERS) as ExperienceTier[];

function tierOf(id: string): ExperienceTier {
  return experienceTier(props.game.system_stats.players[id]?.sessions ?? 0);
}
const extra = computed(() => props.game.players.length - props.game.party_size);

function align(index: number): "start" | "end" | undefined {
  const column = index % 4;
  if (column === 0) return "start";
  if (column === 3) return "end";
  return undefined;
}

// ── The GM's changes ───────────────────────────────────────────────────────

const canEdit = computed(
  () => props.canManage && (props.game.status === "open" || props.game.status === "closed"),
);
const marks = ref<string[]>([]);
const marked = computed(() => props.game.players.filter((player) => marks.value.includes(player.id)));
watch(
  () => props.game.players,
  (players) => {
    marks.value = marks.value.filter((id) => players.some((player) => player.id === id));
  },
);

const adding = ref(false);
const addButton = ref<HTMLButtonElement | null>(null);
const list = ref<HTMLElement | null>(null);
const tools = ref<InstanceType<typeof RosterTools> | null>(null);

watch(adding, (open) => {
  if (open) void tools.value?.focusField();
  else addButton.value?.focus();
});

function toggle(id: string): void {
  marks.value = marks.value.includes(id)
    ? marks.value.filter((each) => each !== id)
    : [...marks.value, id];
}

/** Focus a player's "×", or the add button when there is none. */
async function focusPlayer(id: string | undefined): Promise<void> {
  await nextTick();
  const button = id && list.value?.querySelector<HTMLElement>(`[data-mark="${id}"]`);
  (button || addButton.value)?.focus();
}

async function cancel(): Promise<void> {
  const first = marked.value[0]?.id;
  marks.value = [];
  await focusPlayer(first);
}

async function confirm(): Promise<void> {
  const ids = marked.value.map((player) => player.id);
  if (!ids.length || props.busy) return;
  const first = props.game.players.findIndex((player) => player.id === ids[0]);
  if (await props.remove(ids)) {
    marks.value = [];
    await focusPlayer(props.game.players[Math.min(first, props.game.players.length - 1)]?.id);
  } else {
    void tools.value?.focusConfirm();
  }
}
</script>

<template>
  <!-- Not overflow-hidden: the avatar tooltips must overlap the card's edges. -->
  <section id="playerListCard" class="card bg-base-100" aria-labelledby="roster-heading">
    <div class="card-body p-0">
      <div class="bg-base-200 rounded-t-box p-4 text-center">
        <h2 id="roster-heading">
          <span class="block text-3xl font-black text-primary">
            {{ game.players.length
            }}<span class="text-base-content/70" aria-hidden="true">/</span
            ><span class="sr-only"> sur </span>{{ game.party_size }}
          </span>
          <span class="block text-sm font-semibold text-base-content/70">
            Joueur·euses
            <template v-if="game.party_selection && game.status !== 'closed'">
              · <span class="text-sm">sur sélection</span>
              <span v-if="game.candidate_limit" class="block text-sm">{{ game.candidate_limit }} candidatures max.</span>
            </template>
          </span>
        </h2>
      </div>

      <div v-if="canEdit" class="px-4 pt-3" data-tour="manage-status">
        <label class="flex items-center justify-between gap-3 cursor-pointer text-sm font-semibold">
          Inscriptions ouvertes
          <input
            id="statusSwitch"
            type="checkbox"
            role="switch"
            class="toggle toggle-success"
            :checked="game.status === 'open'"
            :disabled="locked"
            @change="switchRegistrations"
          />
        </label>
      </div>

      <div class="p-4" :data-tour="canEdit ? 'manage-players' : undefined">
        <ul ref="list" class="grid grid-cols-4 gap-2">
          <li
            v-for="(player, index) in game.players"
            :key="player.id"
            class="player-avatar-wrapper flex flex-col items-center"
          >
            <div class="relative">
              <div class="tooltip flex">
                <RouterLink
                  :to="memberPath(player.id)"
                  class="relative inline-flex rounded-full"
                  :aria-label="`Profil de ${player.name}, ${EXPERIENCE_TIERS[tierOf(player.id)].name}`"
                >
                  <UserAvatar
                    :user="player"
                    size="lg"
                    ring="primary"
                    :class="{ 'opacity-40 grayscale': marks.includes(player.id) }"
                  />
                  <ExperienceTierIcon
                    :tier="tierOf(player.id)"
                    badge
                    class="absolute -left-2 -bottom-1.5"
                    :data-tier="tierOf(player.id)"
                  />
                </RouterLink>
                <PlayerStatsTip
                  :name="player.name"
                  :lines="playerStatsLines(game.system_stats.players[player.id], game.system.name)"
                  :declared="game.declared_experience[player.id]"
                  :align="align(index)"
                />
              </div>
              <button
                v-if="canEdit"
                type="button"
                class="btn btn-xs btn-circle absolute z-[1] -top-2.5 -right-4 border-2"
                :class="
                  marks.includes(player.id)
                    ? 'btn-error'
                    : 'bg-base-100 border-error text-error-accent hover:bg-error hover:text-error-content'
                "
                :data-mark="player.id"
                :aria-label="`Retirer ${player.name}`"
                :aria-pressed="marks.includes(player.id)"
                :disabled="busy || locked"
                @click="toggle(player.id)"
              >
                <i
                  class="ph-bold"
                  :class="marks.includes(player.id) ? 'ph-arrow-counter-clockwise' : 'ph-x'"
                  aria-hidden="true"
                ></i>
              </button>
            </div>
            <div
              class="text-[0.6rem] mt-2 truncate w-full text-center leading-tight"
              :class="{ 'line-through': marks.includes(player.id) }"
            >
              {{ player.name }}
            </div>
          </li>
          <li v-for="slot in free" :key="`free-${slot}`" class="flex flex-col items-center">
            <UserAvatar :user="null" size="lg" ring="primary" />
            <div class="text-[0.6rem] mt-2 leading-tight text-base-content/70">Libre</div>
          </li>
          <li v-if="canEdit" class="flex flex-col items-center">
            <button
              ref="addButton"
              type="button"
              class="btn btn-circle btn-primary size-10 min-h-0 ring-2 ring-primary ring-offset-2 ring-offset-base-100"
              aria-label="Ajouter un·e joueur·euse"
              aria-controls="roster-add"
              :aria-expanded="adding"
              :disabled="locked"
              @click="adding = !adding"
            >
              <i class="ph ph-plus" aria-hidden="true"></i>
            </button>
            <div class="text-[0.6rem] mt-2 leading-tight" aria-hidden="true">Ajouter</div>
          </li>
        </ul>

        <RosterTools
          v-if="canEdit && !locked"
          ref="tools"
          v-model:adding="adding"
          :marked="marked"
          :busy="busy"
          :error="error"
          :add="add"
          @remove="confirm"
          @cancel="cancel"
        />

        <div v-if="extra > 0 && canManage" role="alert" class="alert alert-warning mt-3 text-sm">
          <i class="ph ph-warning" aria-hidden="true"></i>
          <span>{{ extra }} joueur·euse{{ extra > 1 ? "s" : "" }} en trop</span>
        </div>
      </div>

      <div
        class="bg-base-200 rounded-b-box px-4 py-3 text-center text-xs text-base-content/70 space-y-0.5"
      >
        <slot name="edit">
          <div>{{ xpLabel(game.xp) }}</div>
          <div>{{ charactersLabel(game.characters) }}</div>
          <div v-if="game.open_to_viewers" class="flex items-center justify-center gap-1">
            <i class="ph ph-eye" aria-hidden="true"></i> Ouverte aux spectateur·ices
          </div>
        </slot>

        <p
          v-if="game.players.length"
          class="border-t border-base-300 mt-2 pt-2 flex flex-wrap items-center justify-center gap-x-2.5 gap-y-0.5 text-[0.65rem]"
          data-testid="tier-legend"
        >
          <span>Sessions sur QM :</span>
          <span v-for="tier in TIERS" :key="tier" class="inline-flex items-center gap-1">
            <ExperienceTierIcon :tier="tier" />
            <span><span class="sr-only">{{ EXPERIENCE_TIERS[tier].name }} : </span>{{ EXPERIENCE_TIERS[tier].legend }}</span>
          </span>
        </p>

        <div v-if="game.viewers.length" class="border-t border-base-300 mt-2 pt-2">
          <h3 class="font-semibold uppercase tracking-wider flex items-center justify-center gap-1">
            <i class="ph ph-eye" aria-hidden="true"></i> Spectateur·ices ({{
              game.viewers.length
            }})
          </h3>
          <ul class="flex flex-wrap justify-center gap-2 mt-2">
            <li
              v-for="viewer in game.viewers"
              :key="viewer.id"
              class="tooltip z-20"
              :data-tip="viewer.name"
            >
              <RouterLink
                :to="memberPath(viewer.id)"
                class="indicator rounded-full"
                :aria-label="`Profil de ${viewer.name}`"
              >
                <span class="indicator-item indicator-bottom badge badge-secondary badge-xs p-1">
                  <i class="ph ph-eye text-[0.6rem]" aria-hidden="true"></i>
                </span>
                <UserAvatar :user="viewer" ring="secondary" />
              </RouterLink>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
@media (prefers-reduced-motion: no-preference) {
  .player-avatar-wrapper:hover .avatar {
    transform: scale(1.1);
    transition: transform 0.15s ease;
  }
}
</style>
