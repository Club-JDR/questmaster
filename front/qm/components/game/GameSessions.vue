<script setup lang="ts">
/**
 * The game's sessions, the coming ones first, the past ones folded, numbered
 * from the first. Its GM and the admins add ("+"), edit and cancel them in the
 * card, one at a time. A running campaign whose GM may have forgotten the next
 * session gets a reminder.
 */
import { computed, nextTick, ref } from "vue";

import type { Schemas } from "@shared/api/client";

import { nextSessionDefaults, sessionNudge, type GamePage } from "../../gameDetails";
import {
  previewSession,
  sessionMinutes,
  sessionValues,
  valuesFromSession,
  type SessionBody,
  type SessionValues,
} from "../../sessionForm";
import SessionForm from "./SessionForm.vue";
import SessionRow from "./SessionRow.vue";

type Session = Schemas["GameSession"];

const props = defineProps<{
  game: GamePage;
  canManage: boolean;
  busy: boolean;
  /** Nothing can be changed here for now (the announcement is being edited). */
  locked: boolean;
  /** The last session change's failure. */
  error: string;
  /** Each tells whether it worked. */
  add: (body: SessionBody) => Promise<boolean>;
  edit: (id: number, body: SessionBody) => Promise<boolean>;
  remove: (id: number) => Promise<boolean>;
}>();

const rows = computed(() =>
  props.game.sessions.map((session, index) => ({
    session,
    number: index + 1,
    calendar: {
      title: `${props.game.name} par ${props.game.gm.name} #${index + 1}`,
      description: `${props.game.type} - ${props.game.gm.name}`,
      start: session.start,
      end: session.end,
      url: `${window.location.origin}/annonces/${props.game.slug}/`,
    },
  })),
);
function isPast(session: Session): boolean {
  return Date.parse(session.end) < Date.now();
}
const coming = computed(() => rows.value.filter((row) => !isPast(row.session)));
const past = computed(() => rows.value.filter((row) => isPast(row.session)).reverse());
const unfolded = ref(false);
// With no coming session, the past ones are what there is to read.
const showPast = computed(() => unfolded.value || !coming.value.length);
const shown = computed(() => [...coming.value, ...(showPast.value ? past.value : [])]);

const nudge = computed(() => (props.canManage ? sessionNudge(props.game) : null));
const canAdd = computed(() => props.canManage && props.game.status !== "draft");

// ── The GM's changes, one at a time ────────────────────────────────────────

type Change = { kind: "add" } | { kind: "edit" | "remove"; id: number };
const change = ref<Change | null>(null);
/** Whether the failure comes from the open change. */
const failed = ref(false);
const initial = ref<SessionValues>(sessionValues(""));
const addButton = ref<HTMLButtonElement | null>(null);
const addForm = ref<InstanceType<typeof SessionForm> | null>(null);
const defaultMinutes = computed(() => (props.game.session_length ?? 0) * 60);
const rowRefs = new Map<number, InstanceType<typeof SessionRow>>();

const adding = computed(() => change.value?.kind === "add" && !props.locked);
const scrolls = computed(() => showPast.value && !change.value);
function on(kind: "edit" | "remove", id: number): boolean {
  return change.value?.kind === kind && change.value.id === id && !props.locked;
}
function setRow(id: number, row: unknown): void {
  if (row) rowRefs.set(id, row as InstanceType<typeof SessionRow>);
  else rowRefs.delete(id);
}
function others(session: Session): Session[] {
  return props.game.sessions.filter((other) => other.id !== session.id);
}
function start(next: Change): void {
  if (props.busy) return;
  failed.value = false;
  change.value = next;
}

/** The next session's likely start; no date when another session is already there. */
function nextValues(): SessionValues {
  const values = sessionValues(nextSessionDefaults(props.game).start);
  const free = previewSession(values, defaultMinutes.value, props.game.sessions, false).ok;
  return free ? values : { ...values, date: "" };
}
function startAdd(): void {
  if (adding.value) {
    addForm.value?.focus();
    return;
  }
  initial.value = nextValues();
  start({ kind: "add" });
}
function startEdit(session: Session): void {
  initial.value = valuesFromSession(session);
  start({ kind: "edit", id: session.id });
}

async function close(): Promise<void> {
  const closed = change.value;
  change.value = null;
  await nextTick();
  const row = closed?.kind === "edit" ? rowRefs.get(closed.id) : undefined;
  if (row) row.focusEdit();
  else addButton.value?.focus();
}

async function saveNew(body: SessionBody): Promise<void> {
  const ok = await props.add(body);
  failed.value = !ok;
  if (!ok) return;
  // Ready for the next one.
  initial.value = nextValues();
  await nextTick();
  addForm.value?.focus();
}
async function saveEdit(id: number, body: SessionBody): Promise<void> {
  const ok = await props.edit(id, body);
  failed.value = !ok;
  if (ok) await close();
}
async function confirmRemove(id: number): Promise<void> {
  const ok = await props.remove(id);
  failed.value = !ok;
  if (ok) await close();
}
</script>

<template>
  <section class="card bg-base-100 shadow-md" aria-labelledby="sessions-heading">
    <div class="card-body p-4">
      <div class="flex items-center justify-between gap-2">
        <h2
          id="sessions-heading"
          class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
        >
          <i class="ph ph-calendar-dots" aria-hidden="true"></i> Sessions
        </h2>
        <button
          v-if="canAdd"
          id="addSessionButton"
          ref="addButton"
          data-tour="manage-add-session"
          type="button"
          class="btn btn-sm btn-circle btn-primary"
          aria-label="Ajouter une session"
          :aria-expanded="adding"
          :disabled="locked"
          @click="adding ? close() : startAdd()"
        >
          <i class="ph ph-plus" aria-hidden="true"></i>
        </button>
      </div>

      <SessionForm
        v-if="adding"
        ref="addForm"
        label="Ajouter une session"
        :initial="initial"
        :default-minutes="defaultMinutes"
        default-label="durée de la partie"
        :others="game.sessions"
        submit-label="Ajouter"
        close-label="Fermer"
        :announced="!!game.channel"
            :busy="busy"
        :error="failed ? error : ''"
        @save="saveNew"
        @close="close"
      />

      <!-- Focusable when it scrolls: a keyboard user can scroll it (WCAG 2.1.1). -->
      <ol
        v-if="rows.length"
        id="sessions-list"
        class="space-y-2"
        :class="{ 'max-h-[24rem] overflow-y-auto': scrolls }"
        :tabindex="scrolls ? 0 : undefined"
        aria-labelledby="sessions-heading"
      >
        <li v-for="row in shown" :key="row.session.id">
          <SessionForm
            v-if="on('edit', row.session.id)"
            :label="`Éditer la session ${row.number}`"
            :initial="initial"
            :default-minutes="sessionMinutes(row.session)"
            default-label="durée actuelle"
            send-default
            :others="others(row.session)"
            submit-label="Modifier"
            close-label="Annuler"
            :announced="!!game.channel"
            :busy="busy"
            :error="failed ? error : ''"
            @save="saveEdit(row.session.id, $event)"
            @close="close"
          />
          <SessionRow
            v-else
            :ref="(element) => setRow(row.session.id, element)"
            :session="row.session"
            :number="row.number"
            :calendar="row.calendar"
            :can-manage="canManage"
            :asking="on('remove', row.session.id)"
            :announced="!!game.channel"
            :busy="busy"
            :locked="locked"
            :error="failed ? error : ''"
            @edit="startEdit(row.session)"
            @ask="start({ kind: 'remove', id: row.session.id })"
            @keep="change = null"
            @remove="confirmRemove(row.session.id)"
          />
        </li>
      </ol>
      <div v-else class="text-center py-10">
        <i class="ph ph-calendar-x text-2xl stat-icon" aria-hidden="true"></i>
        <p class="mt-2 text-base-content/70">Aucune session planifiée</p>
      </div>

      <button
        v-if="coming.length && past.length"
        type="button"
        class="btn btn-ghost btn-sm self-start gap-1"
        aria-controls="sessions-list"
        :aria-expanded="unfolded"
        @click="unfolded = !unfolded"
      >
        <i class="ph" :class="unfolded ? 'ph-caret-up' : 'ph-caret-down'" aria-hidden="true"></i>
        {{ past.length }} session{{ past.length > 1 ? "s" : "" }} passée{{ past.length > 1 ? "s" : "" }}
      </button>

      <div v-if="nudge" class="alert alert-warning text-sm mt-2">
        <i class="ph ph-calendar-plus" aria-hidden="true"></i>
        <span>{{ nudge }}</span>
        <button type="button" class="btn btn-sm btn-warning gap-1" :disabled="locked" @click="startAdd">
          <i class="ph ph-plus" aria-hidden="true"></i> Ajouter
        </button>
      </div>
    </div>
  </section>
</template>
