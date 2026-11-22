<script setup lang="ts">
/**
 * The game form's fields (`game_form.j2`'s left column): name, type, system
 * and VTT, dates and length, the table, the texts, restriction, classification
 * and ambience. Outside a draft the name and the event are locked, as the
 * service would ignore them (a one-shot may still become a campaign).
 */
import { computed, ref } from "vue";

import type { Schemas } from "@shared/api/client";
import { hexColor, textColorOn } from "@shared/format";

import {
  CHARACTER_OPTIONS,
  CLASSIFICATION_AXES,
  CLASSIFICATION_LEVELS,
  FREQUENCY_OPTIONS,
  LENGTH_OPTIONS,
  RESTRICTION_OPTIONS,
  XP_OPTIONS,
  type GameFormValues,
} from "../../gameForm";
import AmbienceToggles from "./AmbienceToggles.vue";
import MarkdownEditor from "./MarkdownEditor.vue";

const props = defineProps<{
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** Special events offered as a type (the active ones, and the game's own). */
  events: Schemas["SpecialEvent"][];
  /** Editing a published game: name and event locked. */
  published: boolean;
  /** Show the empty-description error. */
  descriptionInvalid: boolean;
}>();
const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const CARD =
  "card bg-base-100 shadow-md lg:row-span-4 lg:grid lg:[grid-template-rows:subgrid] p-4 space-y-3 lg:space-y-0 lg:items-start";

const isEventGame = computed(() => values.value.kind.startsWith("event-"));
const typeLocked = computed(() => props.published && isEventGame.value);

function eventStyle(color: number | null | undefined): Record<string, string> {
  const background = hexColor(color) ?? "#6b7280";
  return { backgroundColor: background, color: textColorOn(background), borderColor: background };
}

function stepParty(delta: number): void {
  values.value.partySize = Math.min(99, Math.max(1, (values.value.partySize || 1) + delta));
}

const description = ref<InstanceType<typeof MarkdownEditor> | null>(null);
const complement = ref<InstanceType<typeof MarkdownEditor> | null>(null);

defineExpose({ focusDescription: () => description.value?.focus() });
</script>

<template>
  <div class="flex-1 min-w-0 space-y-4">
    <!-- Three cards on a shared 4-row subgrid, so their fields line up on large screens. -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-x-4 gap-y-3">
      <div :class="CARD" data-tour="post-basics">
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
            :readonly="published"
            :aria-readonly="published || undefined"
          />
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
          <select id="game_system" v-model="values.system" name="system" class="select select-bordered w-full" required>
            <option value=""></option>
            <option v-for="system in systems" :key="system.id" :value="String(system.id)">{{ system.name }}</option>
          </select>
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

      <div :class="CARD" data-tour="post-schedule">
        <div class="flex flex-col gap-1">
          <label for="game_date" :class="LABEL">Date</label>
          <input id="game_date" v-model="values.date" type="datetime-local" name="date" class="input input-bordered w-full" required />
        </div>

        <fieldset class="flex flex-col gap-1">
          <legend :class="LABEL">Durée</legend>
          <div class="space-y-1">
            <label class="sr-only" for="game_length">Nombre de sessions</label>
            <select id="game_length" v-model="values.length" name="length" class="select select-bordered select-sm w-full" required>
              <option v-for="[value, label] in LENGTH_OPTIONS" :key="value" :value="value">{{ label }}</option>
            </select>
            <div class="flex gap-2 items-center">
              <span class="text-sm text-base-content/70" aria-hidden="true">session(s) de</span>
              <label class="sr-only" for="session_length_input">Durée par session en heures</label>
              <input
                id="session_length_input"
                v-model.number="values.sessionLength"
                type="number"
                step="0.5"
                min="0.5"
                max="24"
                name="session_length"
                class="input input-bordered input-sm w-20"
                required
              />
              <span class="text-sm text-base-content/70" aria-hidden="true">h</span>
            </div>
          </div>
        </fieldset>

        <div class="flex flex-col gap-1">
          <label for="game_frequency" :class="LABEL">
            Fréquence <span class="font-normal text-xs text-base-content/70">(optionnel)</span>
          </label>
          <select id="game_frequency" v-model="values.frequency" name="frequency" class="select select-bordered w-full">
            <option value=""></option>
            <option v-for="[value, label] in FREQUENCY_OPTIONS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>

        <div class="hidden lg:block"></div>
      </div>

      <div :class="CARD" data-tour="post-players">
        <div class="flex flex-col items-center gap-1">
          <div class="flex items-center gap-1">
            <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Retirer un joueur" @click="stepParty(-1)">
              <i class="ph ph-minus" aria-hidden="true"></i>
            </button>
            <label class="sr-only" for="party_size_input">Nombre de joueurs</label>
            <input
              id="party_size_input"
              v-model.number="values.partySize"
              type="number"
              step="1"
              min="1"
              max="99"
              name="party_size"
              class="w-14 text-center text-3xl font-black text-primary bg-transparent border-none [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
              required
            />
            <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Ajouter un joueur" @click="stepParty(1)">
              <i class="ph ph-plus" aria-hidden="true"></i>
            </button>
          </div>
          <div class="text-sm font-semibold text-base-content/70" aria-hidden="true">Joueur·euses</div>
        </div>

        <div class="flex flex-col items-center gap-2">
          <label class="flex items-center justify-center gap-2 cursor-pointer select-none">
            <input id="party_selection" v-model="values.partySelection" type="checkbox" name="party_selection" class="toggle toggle-primary toggle-sm" />
            <span class="text-sm text-base-content/70">Sur sélection</span>
          </label>
          <label class="flex items-center justify-center gap-2 cursor-pointer select-none">
            <input id="open_to_viewers" v-model="values.openToViewers" type="checkbox" name="open_to_viewers" class="toggle toggle-primary toggle-sm" />
            <span class="text-sm text-base-content/70">Ouverte aux spectateur·ices</span>
          </label>
        </div>

        <div class="flex flex-col gap-1">
          <label for="game_xp" :class="LABEL">Expérience</label>
          <select id="game_xp" v-model="values.xp" name="xp" class="select select-bordered select-sm w-full">
            <option v-for="[value, label] in XP_OPTIONS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>

        <div class="flex flex-col gap-1">
          <label for="game_characters" :class="LABEL">Personnages</label>
          <select id="game_characters" v-model="values.characters" name="characters" class="select select-bordered select-sm w-full">
            <option v-for="[value, label] in CHARACTER_OPTIONS" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
      </div>
    </div>

    <div class="card bg-base-100 shadow-md" data-tour="post-description">
      <div class="card-body p-4 space-y-3">
        <div class="flex flex-col gap-1">
          <label id="game_description_label" :class="LABEL" @click="description?.focus()">Description du scénario</label>
          <MarkdownEditor
            ref="description"
            v-model="values.description"
            label-id="game_description_label"
            min-height="200px"
            placeholder="Décrivez votre scénario..."
            required
            :invalid="descriptionInvalid"
          />
        </div>
        <div class="flex flex-col gap-1">
          <label id="game_complement_label" :class="LABEL" @click="complement?.focus()">
            Informations complémentaires <span class="font-normal text-xs text-base-content/70">(optionnel)</span>
          </label>
          <MarkdownEditor
            ref="complement"
            v-model="values.complement"
            label-id="game_complement_label"
            min-height="100px"
            placeholder="Places déjà réservées, niveau des personnages, utilisation d'IA ou non, partie ou support en anglais…"
          />
        </div>
      </div>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <div class="card bg-base-100 shadow-md" data-tour="post-restriction">
        <div class="card-body p-4 space-y-3">
          <fieldset>
            <legend :class="LABEL">Avertissement</legend>
            <div class="join">
              <label v-for="option in RESTRICTION_OPTIONS" :key="option.value" class="join-item btn btn-sm" :class="option.classes">
                <input v-model="values.restriction" type="radio" name="restriction" :value="option.value" class="sr-only" />
                <i class="ph" :class="option.icon" aria-hidden="true"></i> {{ option.label }}
              </label>
            </div>
          </fieldset>
          <div class="flex flex-col gap-1">
            <label for="restriction_tags" :class="LABEL">
              Thèmes <span class="font-normal text-xs text-base-content/70">(séparés par des virgules)</span>
            </label>
            <input
              id="restriction_tags"
              v-model="values.restrictionTags"
              type="text"
              name="restriction_tags"
              class="input input-bordered input-sm w-full"
              placeholder="violence, horreur, ..."
            />
          </div>
        </div>
      </div>

      <div class="card bg-base-100 shadow-md" data-tour="post-classification">
        <div class="card-body p-4">
          <fieldset>
            <legend :class="LABEL">Classification</legend>
            <div class="space-y-3 mt-1">
              <div v-for="[axis, label] in CLASSIFICATION_AXES" :key="axis">
                <div class="flex justify-between text-xs text-base-content/70 mb-0.5">
                  <label :for="`class-${axis}`">{{ label }}</label>
                  <span aria-hidden="true">{{ CLASSIFICATION_LEVELS[values.classification[axis]] }}</span>
                </div>
                <input
                  :id="`class-${axis}`"
                  v-model.number="values.classification[axis]"
                  type="range"
                  class="range range-primary range-xs w-full"
                  :name="`class-${axis}`"
                  min="0"
                  max="2"
                  step="1"
                  :aria-valuetext="CLASSIFICATION_LEVELS[values.classification[axis]]"
                />
              </div>
            </div>
          </fieldset>
        </div>
      </div>

      <div class="card bg-base-100 shadow-md" data-tour="post-ambience">
        <div class="card-body p-4">
          <AmbienceToggles v-model="values.ambience" />
        </div>
      </div>
    </div>
  </div>
</template>
