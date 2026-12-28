<script setup lang="ts">
/**
 * The gratitude letters delivered to a member, under one band per campaign, in
 * its colour (« Lettres de gratitude 2027 »). Private like the kudos: read by
 * the member (an anonymous writer unnamed; a letter reported to them) or a
 * moderator (writers named, to delete one). Nothing is shown without letters.
 */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";

import { eventColors } from "../../eventColors";
import { type Letter, letterError } from "../../gratitude";
import { memberPath } from "../../members";
import UserAvatar from "@shared/components/UserAvatar.vue";
import { LABEL, LABEL_NOTE } from "@shared/forms";

/** A sender who did not sign: the silhouette, never a photo. */
const ANONYMOUS = { name: "Anonyme", avatar: null };

const props = defineProps<{
  memberId: string;
  name: string;
  own: boolean;
  canModerate: boolean;
  /** Bumped by the page after any write: the letters are read again. */
  revision: number;
}>();
const emit = defineEmits<{ changed: [message: string] }>();

const letters = ref<Letter[]>([]);
const loadFailed = ref(false);

async function load(): Promise<void> {
  loadFailed.value = false;
  try {
    letters.value = await apiGet("/users/{userId}/gratitude/", { userId: props.memberId });
  } catch {
    loadFailed.value = true;
  }
}
watch(() => [props.memberId, props.revision], () => void load(), { immediate: true });

interface Group {
  campaign: Letter["campaign"];
  letters: Letter[];
}
/** The API keeps a campaign's letters together, the latest campaign first. */
const groups = computed<Group[]>(() => {
  const result: Group[] = [];
  for (const letter of letters.value) {
    const last = result.at(-1);
    if (last?.campaign.id === letter.campaign.id) last.letters.push(letter);
    else result.push({ campaign: letter.campaign, letters: [letter] });
  }
  return result;
});

const writer = (letter: Letter) => letter.giver?.name ?? "Anonyme";

const { busy, run } = useAction();
const failure = ref("");
async function act(task: () => Promise<unknown>, done: string): Promise<boolean> {
  failure.value = "";
  return run(
    async () => {
      await task();
      emit("changed", done);
    },
    (error) => {
      failure.value = letterError(error, "Impossible d'enregistrer ce changement. Réessayez.");
    },
  );
}

const reporting = ref<Letter | null>(null);
const reportOpen = ref(false);
const reason = ref("");
function askReport(letter: Letter): void {
  reporting.value = letter;
  reason.value = "";
  reportOpen.value = true;
}
async function sendReport(): Promise<void> {
  const letter = reporting.value;
  if (!letter) return;
  const sent = await act(
    () => apiSend("post", "/kudos/{kudosId}/report/", { kudosId: letter.id }, { reason: reason.value.trim() || null }),
    "Signalement envoyé aux admins. La lettre ne vous est plus affichée.",
  );
  if (sent) reportOpen.value = false;
}

const deleting = ref<Letter | null>(null);
const deleteOpen = ref(false);
function askDelete(letter: Letter): void {
  deleting.value = letter;
  deleteOpen.value = true;
}
async function confirmDelete(): Promise<void> {
  const letter = deleting.value;
  if (!letter) return;
  await act(() => apiSend("delete", "/kudos/{kudosId}/", { kudosId: letter.id }), "Lettre supprimée.");
  deleteOpen.value = false;
}
</script>

<template>
  <section
    v-if="letters.length || loadFailed"
    id="lettres"
    class="card bg-base-100 mt-4"
    aria-labelledby="profile-letters"
  >
    <div class="card-body p-4 sm:p-6">
      <h2 id="profile-letters" class="card-title text-xl font-black">
        <i class="ph ph-envelope-open text-primary" aria-hidden="true"></i> Lettres reçues
      </h2>
      <p class="text-sm text-base-content/70">
        <template v-if="own">Vos lettres sont privées, comme vos remerciements.</template>
        <template v-else>Lettres privées de {{ name }}, affichées pour la modération.</template>
      </p>
      <p v-if="loadFailed" role="alert" class="text-sm text-error-accent">
        Impossible de charger les lettres. Réessayez.
      </p>

      <section
        v-for="group in groups"
        :key="group.campaign.id"
        class="mt-3 rounded-box overflow-hidden border border-base-300"
        :aria-labelledby="`letters-${group.campaign.id}`"
      >
        <h3
          :id="`letters-${group.campaign.id}`"
          class="px-4 py-2 font-bold"
          :style="eventColors(group.campaign.color)"
        >
          <span v-if="group.campaign.emoji" class="mr-1" aria-hidden="true">{{ group.campaign.emoji }}</span>{{ group.campaign.name }}
          <span class="font-normal">· {{ group.letters.length }} lettre{{ group.letters.length > 1 ? "s" : "" }}</span>
        </h3>
        <ul class="p-3 space-y-3">
          <li
            v-for="letter in group.letters"
            :key="letter.id"
            class="rounded-box bg-base-200 p-3 sm:p-4 flex gap-3 items-start"
          >
            <RouterLink
              v-if="letter.giver"
              :to="memberPath(letter.giver.id)"
              class="shrink-0 rounded-full"
              :aria-label="`Profil de ${letter.giver.name}`"
            >
              <UserAvatar :user="letter.giver" size="lg" />
            </RouterLink>
            <UserAvatar v-else :user="ANONYMOUS" size="lg" />
            <div class="flex-1 min-w-0 space-y-1">
              <p class="text-sm flex flex-wrap items-center gap-x-2 gap-y-1">
                <RouterLink v-if="letter.giver" :to="memberPath(letter.giver.id)" class="link link-hover font-bold">{{
                  letter.giver.name
                }}</RouterLink>
                <span v-else class="font-bold">Une personne anonyme</span>
                <span v-if="letter.anonymous && letter.giver" class="badge badge-sm badge-outline">Anonyme pour {{ name }}</span>
                <span v-if="letter.reported && !own" class="badge badge-sm badge-outline">Signalée</span>
              </p>
              <p v-if="letter.reported && own" class="text-sm text-base-content/70">
                Lettre signalée aux admins : elle ne vous est plus affichée.
              </p>
              <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
              <div v-else class="prose prose-sm max-w-none break-words" v-html="letter.message_html"></div>
            </div>
            <div class="flex flex-wrap gap-1 shrink-0 justify-end">
              <button
                v-if="own && !letter.reported"
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`Signaler la lettre de ${writer(letter)}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askReport(letter)"
              >
                <i class="ph ph-flag" aria-hidden="true"></i>
              </button>
              <button
                v-if="canModerate"
                type="button"
                class="btn btn-sm btn-ghost text-error-accent"
                :aria-label="`Supprimer la lettre de ${writer(letter)}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askDelete(letter)"
              >
                <i class="ph ph-trash" aria-hidden="true"></i>
              </button>
            </div>
          </li>
        </ul>
      </section>
      <p v-if="failure" role="alert" class="text-sm text-error-accent mt-2">{{ failure }}</p>
    </div>

    <ModalDialog v-model:open="reportOpen" title="Signaler cette lettre" icon="ph-flag" icon-class="text-error-accent">
      <form class="py-3 space-y-3" @submit.prevent="sendReport">
        <p class="text-sm">
          La lettre est envoyée aux admins, avec le nom de son auteur·ice, et ne vous est plus affichée.
        </p>
        <label class="form-control w-full">
          <span :class="LABEL">Pourquoi ? <span :class="LABEL_NOTE">(facultatif)</span></span>
          <textarea v-model="reason" class="textarea textarea-bordered w-full" rows="3" maxlength="1000"></textarea>
        </label>
        <div class="modal-action">
          <button type="button" class="btn btn-ghost" @click="reportOpen = false">Annuler</button>
          <button type="submit" class="btn btn-error" :disabled="busy">Signaler</button>
        </div>
      </form>
    </ModalDialog>

    <ModalDialog v-model:open="deleteOpen" title="Supprimer cette lettre ?" icon="ph-trash" icon-class="text-error-accent">
      <p class="py-3 text-sm">
        La lettre de {{ deleting && writer(deleting) }} sera supprimée. Cette action est définitive.
      </p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="deleteOpen = false">Annuler</button>
        <button type="button" class="btn btn-error" :disabled="busy" @click="confirmDelete">Supprimer</button>
      </div>
    </ModalDialog>
  </section>
</template>
