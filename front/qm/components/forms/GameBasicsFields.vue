<script setup lang="ts">
/** Name, type, system and VTT. Outside a draft the event is locked, as the service would ignore it (a one-shot may still become a campaign). */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import SearchableSelect from "@shared/components/SearchableSelect.vue";
import { hexColor, textColorOn } from "@shared/format";

import type { GameFormValues } from "../../gameForm";

const props = defineProps<{
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** Special events offered as a type (the active ones, and the game's own). */
  events: Schemas["SpecialEvent"][];
  /** Editing a published game: event locked, and renaming told. */
  published: boolean;
}>();
const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";

const systemOptions = computed(() => props.systems.map((system) => ({ value: String(system.id), label: system.name })));
const isEventGame = computed(() => values.value.kind.startsWith("event-"));
const typeLocked = computed(() => props.published && isEventGame.value);

function eventStyle(color: number | null | undefined): Record<string, string> {
  const background = hexColor(color) ?? "#6b7280";
  return { backgroundColor: background, color: textColorOn(background), borderColor: background };
}
</script>

<template>
  <div>
    <div class="flex flex-col gap-1">
      <label for="game_name" :class="LABEL">Nom de l'annonce</label>
      <input
        id="game_name"
        v-model="values.name"
        type="text"
        name="name"
        class="input input-bordered w-full"
        placeholder="Nom de l'annonce"
        autocomplete="off"
        maxlength="255"
        required
      />
      <p v-if="published" class="text-xs text-base-content/70">
        Changer le nom change l'adresse de l'annonce, son salon et son rôle Discord ; les anciens liens ne fonctionneront plus.
      </p>
    </div>

    <fieldset>
      <legend :class="LABEL">Type de session</legend>
      <div class="join flex-wrap">
        <label class="join-item btn btn-sm has-[:checked]:color-oneshot">
          <input v-model="values.kind" type="radio" name="type" value="oneshot" class="sr-only" :disabled="typeLocked" />
          <i class="ph ph-scroll" aria-hidden="true"></i> One Shot
        </label>
        <label class="join-item btn btn-sm has-[:checked]:color-campaign">
          <input v-model="values.kind" type="radio" name="type" value="campaign" class="sr-only" :disabled="typeLocked" />
          <i class="ph ph-books" aria-hidden="true"></i> Campagne
        </label>
        <label
          v-for="event in events"
          :key="event.id"
          class="join-item btn btn-sm has-[:checked]:opacity-100 has-[:not(:checked)]:opacity-60"
          :style="eventStyle(event.color)"
        >
          <input
            v-model="values.kind"
            type="radio"
            name="type"
            :value="`event-${event.id}`"
            class="sr-only"
            :disabled="published"
          />
          {{ `${event.emoji ?? ""} ${event.name}`.trim() }}
        </label>
      </div>
    </fieldset>

    <div class="flex flex-col gap-1">
      <label for="game_system" :class="LABEL">Système</label>
      <SearchableSelect
        v-model="values.system"
        input-id="game_system"
        :options="systemOptions"
        required
        placeholder="Rechercher un système…"
        no-match="Aucun système à ce nom"
        invalid-message="Choisissez un système dans la liste."
      />
    </div>

    <div class="flex flex-col gap-1">
      <label for="game_vtt" :class="LABEL">
        VTT <span class="font-normal text-xs text-base-content/70">(optionnel)</span>
      </label>
      <select id="game_vtt" v-model="values.vtt" name="vtt" class="select select-bordered w-full">
        <option value=""></option>
        <option v-for="vtt in vtts" :key="vtt.id" :value="String(vtt.id)">{{ vtt.name }}</option>
      </select>
    </div>
  </div>
</template>
