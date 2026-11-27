<script setup lang="ts">
/**
 * A profile's kudos: how many, the latest ones, then all of them on demand.
 * The member hides one (the thumb still counts) or reports it to the admins;
 * a moderator (`moderation.manage`) may delete any.
 */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";

import { kudosError, memberPath } from "../../members";

type Kudos = Schemas["Kudos"];

const props = defineProps<{
  memberId: string;
  name: string;
  summary: Schemas["MemberProfile"]["kudos"];
  own: boolean;
  canModerate: boolean;
}>();
const emit = defineEmits<{ changed: [message: string] }>();

const PAGE_SIZE = 20;
const DAY = new Intl.DateTimeFormat("fr-FR", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Europe/Paris",
});
const day = (iso: string) => DAY.format(new Date(iso));

/** Every kudos, once asked for ("Voir tous"); else the profile's latest. */
const all = ref<Kudos[] | null>(null);
const total = ref(0);
const loadingMore = ref(false);
const loadFailed = ref(false);
const shown = computed(() => all.value ?? props.summary.latest);
const more = computed(() => (all.value ? all.value.length < total.value : props.summary.count > props.summary.latest.length));
// A write reloads the profile: the full list is read again from its first page.
watch(
  () => props.summary,
  () => {
    if (all.value) void loadPage(1);
  },
);

async function loadPage(page: number): Promise<void> {
  loadingMore.value = true;
  loadFailed.value = false;
  try {
    const result = await apiGet("/users/{userId}/kudos/", { userId: props.memberId }, { page, per_page: PAGE_SIZE });
    all.value = page === 1 ? result.items : [...(all.value ?? []), ...result.items];
    total.value = result.total;
  } catch {
    loadFailed.value = true;
  } finally {
    loadingMore.value = false;
  }
}

function showMore(): void {
  void loadPage(all.value ? Math.floor(all.value.length / PAGE_SIZE) + 1 : 1);
}

const { busy, run } = useAction();
const failure = ref("");

async function act(task: () => Promise<unknown>, done: string): Promise<void> {
  failure.value = "";
  await run(
    async () => {
      await task();
      emit("changed", done);
    },
    (error) => {
      failure.value = kudosError(error, "Impossible d'enregistrer ce changement. Réessayez.");
    },
  );
}

function toggleHidden(kudos: Kudos): void {
  void act(
    () => apiSend("post", kudos.hidden ? "/kudos/{kudosId}/show/" : "/kudos/{kudosId}/hide/", { kudosId: kudos.id }),
    kudos.hidden ? "Message de nouveau visible sur votre profil." : "Message masqué de votre profil.",
  );
}

const reporting = ref<Kudos | null>(null);
const reportOpen = ref(false);
const reason = ref("");
function askReport(kudos: Kudos): void {
  reporting.value = kudos;
  reason.value = "";
  reportOpen.value = true;
}
async function sendReport(): Promise<void> {
  const kudos = reporting.value;
  if (!kudos) return;
  await act(
    () => apiSend("post", "/kudos/{kudosId}/report/", { kudosId: kudos.id }, { reason: reason.value.trim() || null }),
    "Signalement envoyé aux admins. Le message est masqué de votre profil.",
  );
  if (!failure.value) reportOpen.value = false;
}

const deleting = ref<Kudos | null>(null);
const deleteOpen = ref(false);
function askDelete(kudos: Kudos): void {
  deleting.value = kudos;
  deleteOpen.value = true;
}
async function confirmDelete(): Promise<void> {
  const kudos = deleting.value;
  if (!kudos) return;
  await act(() => apiSend("delete", "/kudos/{kudosId}/", { kudosId: kudos.id }), "Remerciement supprimé.");
  deleteOpen.value = false;
}

const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;
</script>

<template>
  <section id="remerciements" class="card bg-base-100" aria-labelledby="profile-kudos">
    <div class="card-body p-4 sm:p-6">
      <div class="flex flex-wrap items-baseline gap-3">
        <h2 id="profile-kudos" class="card-title text-xl font-black">
          <i class="ph ph-thumbs-up text-primary" aria-hidden="true"></i> Remerciements
        </h2>
        <p class="text-sm text-base-content/70">
          {{ plural(summary.count, "pouce") }} · {{ summary.with_message }} avec un message
        </p>
      </div>
      <p v-if="own" class="text-sm text-base-content/70">
        Laissés par des membres qui ont joué avec vous. Un message masqué disparaît de votre profil ; le
        pouce reste compté.
      </p>

      <p v-if="!shown.length" class="text-center text-base-content/70 py-6">
        {{ own ? "Pas encore de remerciement." : `Pas encore de remerciement pour ${name}.` }}
      </p>
      <ul v-else class="space-y-3 mt-2">
        <li
          v-for="kudos in shown"
          :key="kudos.id"
          class="rounded-box bg-base-200 p-3 sm:p-4 flex gap-3 items-start"
          :class="{ 'opacity-75': kudos.hidden }"
        >
          <RouterLink :to="memberPath(kudos.giver.id)" class="avatar shrink-0" :aria-label="`Profil de ${kudos.giver.name}`">
            <div class="w-10 rounded-full"><img :src="kudos.giver.avatar" alt="" /></div>
          </RouterLink>
          <div class="flex-1 min-w-0 space-y-1">
            <p class="text-sm">
              <RouterLink :to="memberPath(kudos.giver.id)" class="link link-hover font-bold">{{
                kudos.giver.name
              }}</RouterLink>
              <template v-if="kudos.game">
                <span class="text-base-content/70"> pour </span>
                <RouterLink :to="`/annonces/${kudos.game.slug}/`" class="link link-hover">{{ kudos.game.name }}</RouterLink>
              </template>
              <span class="text-base-content/70"> · {{ day(kudos.created_at) }}</span>
            </p>
            <p v-if="kudos.message && !kudos.hidden" class="whitespace-pre-line break-words">{{ kudos.message }}</p>
            <p v-else-if="!kudos.message" class="text-sm text-base-content/70">Un pouce, sans message.</p>
            <p v-else class="text-sm text-base-content/70">
              {{ kudos.reported ? "Message signalé et masqué de votre profil." : "Message masqué de votre profil." }}
            </p>
          </div>
          <div class="flex flex-wrap gap-1 shrink-0 justify-end">
            <template v-if="own && kudos.message">
              <button
                v-if="!kudos.reported"
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`${kudos.hidden ? 'Afficher' : 'Masquer'} le message de ${kudos.giver.name}`"
                :disabled="busy"
                @click="toggleHidden(kudos)"
              >
                <i class="ph" :class="kudos.hidden ? 'ph-eye' : 'ph-eye-slash'" aria-hidden="true"></i>
                {{ kudos.hidden ? "Afficher" : "Masquer" }}
              </button>
              <button
                v-if="!kudos.reported"
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`Signaler le message de ${kudos.giver.name}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askReport(kudos)"
              >
                <i class="ph ph-flag" aria-hidden="true"></i>
              </button>
            </template>
            <button
              v-if="canModerate"
              type="button"
              class="btn btn-sm btn-ghost text-error-accent"
              :aria-label="`Supprimer le remerciement de ${kudos.giver.name}`"
              aria-haspopup="dialog"
              :disabled="busy"
              @click="askDelete(kudos)"
            >
              <i class="ph ph-trash" aria-hidden="true"></i>
            </button>
          </div>
        </li>
      </ul>
      <p v-if="failure" role="alert" class="text-sm text-error-accent mt-2">{{ failure }}</p>
      <p v-if="loadFailed" role="alert" class="text-sm text-error-accent mt-2">
        Impossible de charger les remerciements. Réessayez.
      </p>
      <p v-if="more" class="text-center mt-3">
        <button type="button" class="btn btn-sm" :disabled="loadingMore" @click="showMore">
          {{ all ? "Voir plus" : `Voir les ${summary.count} remerciements` }}
        </button>
      </p>
    </div>

    <ModalDialog v-model:open="reportOpen" title="Signaler ce remerciement" icon="ph-flag" icon-class="text-error-accent">
      <form class="py-3 space-y-3" @submit.prevent="sendReport">
        <p class="text-sm">
          Le message de {{ reporting?.giver.name }} est envoyé aux admins et masqué de votre profil.
        </p>
        <label class="form-control w-full">
          <span class="label-text mb-1">Pourquoi ? <span class="text-base-content/70">(facultatif)</span></span>
          <textarea v-model="reason" class="textarea textarea-bordered w-full" rows="3" maxlength="1000"></textarea>
        </label>
        <div class="modal-action">
          <button type="button" class="btn" @click="reportOpen = false">Annuler</button>
          <button type="submit" class="btn btn-error" :disabled="busy">Signaler</button>
        </div>
      </form>
    </ModalDialog>

    <ModalDialog v-model:open="deleteOpen" title="Supprimer ce remerciement ?" icon="ph-trash" icon-class="text-error-accent">
      <p class="py-3 text-sm">
        Le remerciement de {{ deleting?.giver.name }} sera supprimé pour tout le monde. Cette action est
        définitive.
      </p>
      <div class="modal-action">
        <button type="button" class="btn" @click="deleteOpen = false">Annuler</button>
        <button type="button" class="btn btn-error" :disabled="busy" @click="confirmDelete">Supprimer</button>
      </div>
    </ModalDialog>
  </section>
</template>
