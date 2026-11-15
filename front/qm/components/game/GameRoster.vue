<script setup lang="ts">
/**
 * The players card: count, avatars (four per row, each with its experience on
 * the system), free seats, the game's audience, then its spectators.
 */
import { computed } from "vue";

import {
  charactersLabel,
  emptySlots,
  systemStatsLines,
  xpLabel,
  type GamePage,
} from "../../gameDetails";
import SystemStatsTip from "./SystemStatsTip.vue";

const props = defineProps<{ game: GamePage; canManage: boolean }>();

const free = computed(() => emptySlots(props.game));
const extra = computed(() => props.game.players.length - props.game.party_size);

function align(index: number): "start" | "end" | undefined {
  const column = index % 4;
  if (column === 0) return "start";
  if (column === 3) return "end";
  return undefined;
}
</script>

<template>
  <!-- Not overflow-hidden: the avatar tooltips must overlap the card's edges. -->
  <section id="playerListCard" class="card bg-base-100 shadow-md" aria-labelledby="roster-heading">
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
            </template>
          </span>
        </h2>
      </div>

      <div class="p-4">
        <ul class="grid grid-cols-4 gap-2">
          <li
            v-for="(player, index) in game.players"
            :key="player.id"
            class="player-avatar-wrapper flex flex-col items-center"
          >
            <div class="tooltip">
              <div class="avatar" tabindex="0">
                <div class="w-10 rounded-full ring ring-primary ring-offset-base-100 ring-offset-2">
                  <img :src="player.avatar" alt="" />
                </div>
              </div>
              <SystemStatsTip
                :system-name="game.system.name"
                :lines="systemStatsLines(game.system_stats.players[player.id])"
                :title="player.name"
                :align="align(index)"
              />
            </div>
            <div class="text-[0.6rem] mt-0.5 truncate w-full text-center leading-tight">
              {{ player.name }}
            </div>
          </li>
          <li v-for="slot in free" :key="`free-${slot}`" class="flex flex-col items-center">
            <i class="ph ph-user stat-icon text-[1.3rem]" aria-hidden="true"></i>
            <div class="text-[0.6rem] mt-0.5 leading-tight text-base-content/70">Libre</div>
          </li>
        </ul>

        <div v-if="extra > 0 && canManage" role="alert" class="alert alert-warning mt-3 py-2 text-sm">
          <i class="ph ph-warning" aria-hidden="true"></i>
          <span>{{ extra }} joueur·euse{{ extra > 1 ? "s" : "" }} en trop</span>
        </div>
      </div>

      <div
        class="bg-base-200 rounded-b-box px-4 py-3 text-center text-xs text-base-content/70 space-y-0.5"
      >
        <div>{{ xpLabel(game.xp) }}</div>
        <div>{{ charactersLabel(game.characters) }}</div>
        <div v-if="game.open_to_viewers" class="flex items-center justify-center gap-1">
          <i class="ph ph-eye" aria-hidden="true"></i> Ouverte aux spectateur·ices
        </div>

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
              <div class="avatar indicator" tabindex="0" :aria-label="viewer.name">
                <span class="indicator-item indicator-bottom badge badge-secondary badge-xs p-1">
                  <i class="ph ph-eye text-[0.6rem]" aria-hidden="true"></i>
                </span>
                <div class="w-8 rounded-full ring ring-secondary ring-offset-base-100 ring-offset-2">
                  <img :src="viewer.avatar" alt="" />
                </div>
              </div>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.player-avatar-wrapper:hover .avatar {
  transform: scale(1.1);
  transition: transform 0.15s ease;
}
</style>
