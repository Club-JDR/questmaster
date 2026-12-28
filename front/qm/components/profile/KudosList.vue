<script setup lang="ts">
/**
 * A list of kudos, received or sent, in the order asked; by game or member, the
 * kudos of each one come under its heading. Received: the member reports one,
 * a moderator (`moderation.manage`) deletes any. Sent: the giver rewrites or
 * withdraws theirs.
 */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";
import { formatDate } from "@shared/format";

import { type KudosSort, kudosError, memberPath } from "../../members";
import KudosDialog from "./KudosDialog.vue";
import UserAvatar from "@shared/components/UserAvatar.vue";
import { LABEL, LABEL_NOTE } from "@shared/forms";

/** These lists hold kudos only (the letters are listed apart): their giver is always known. */
type Kudos = Schemas["Kudos"] & { giver: Schemas["PublicUser"] };

const props = defineProps<{
  mode: "received" | "sent";
  memberId: string;
  name: string;
  sort: KudosSort;
  own: boolean;
  canModerate: boolean;
  /** Bumped by the page after any kudos write: the list is read again. */
  revision: number;
}>();
const emit = defineEmits<{ changed: [message: string] }>();

const PAGE_SIZE = 20;
const day = (iso: string) => formatDate(iso, "short");

const items = ref<Kudos[]>([]);
const total = ref(0);
const loading = ref(false);
const loadFailed = ref(false);

async function loadPage(page: number): Promise<void> {
  loading.value = true;
  loadFailed.value = false;
  const query = { sort: props.sort, page, per_page: PAGE_SIZE };
  try {
    const result =
      props.mode === "sent"
        ? await apiGet("/users/me/kudos/sent/", {}, query)
        : await apiGet("/users/{userId}/kudos/", { userId: props.memberId }, query);
    const loaded = result.items as Kudos[];
    items.value = page === 1 ? loaded : [...items.value, ...loaded];
    total.value = result.total;
  } catch {
    loadFailed.value = true;
  } finally {
    loading.value = false;
  }
}
watch(
  () => [props.mode, props.memberId, props.sort, props.revision],
  () => void loadPage(1),
  { immediate: true },
);
const more = computed(() => items.value.length < total.value);
function showMore(): void {
  void loadPage(Math.floor(items.value.length / PAGE_SIZE) + 1);
}

/** The other member: who left it (received) or who it is for (sent). */
const other = (kudos: Kudos) => (props.mode === "sent" ? kudos.receiver : kudos.giver);

interface Group {
  key: string;
  title: string;
  link: string | null;
  items: Kudos[];
}
/** By game or member, the loaded kudos under one heading each (the API keeps them together). */
const groups = computed<Group[]>(() => {
  if (props.sort === "date") return [{ key: "all", title: "", link: null, items: items.value }];
  const result: Group[] = [];
  for (const kudos of items.value) {
    const person = other(kudos);
    const group =
      props.sort === "game"
        ? {
            key: `game ${kudos.game?.id ?? "none"}`,
            title: kudos.game?.name ?? "Annonce supprimée",
            link: kudos.game ? `/annonces/${kudos.game.slug}/` : null,
          }
        : { key: `member ${person.id}`, title: person.name, link: memberPath(person.id) };
    const last = result.at(-1);
    if (last?.key === group.key) last.items.push(kudos);
    else result.push({ ...group, items: [kudos] });
  }
  return result;
});

const { busy, run } = useAction();
const failure = ref("");
async function act(task: () => Promise<unknown>, done: string): Promise<boolean> {
  failure.value = "";
  let ok = false;
  await run(
    async () => {
      await task();
      ok = true;
      emit("changed", done);
    },
    (error) => {
      failure.value = kudosError(error, "Impossible d'enregistrer ce changement. Réessayez.");
    },
  );
  return ok;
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
  const sent = await act(
    () => apiSend("post", "/kudos/{kudosId}/report/", { kudosId: kudos.id }, { reason: reason.value.trim() || null }),
    "Signalement envoyé aux admins. Le message ne vous est plus affiché.",
  );
  if (sent) reportOpen.value = false;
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
  const done = props.mode === "sent" ? "Pouce retiré." : "Remerciement supprimé.";
  await act(() => apiSend("delete", "/kudos/{kudosId}/", { kudosId: kudos.id }), done);
  deleteOpen.value = false;
}

const editing = ref<Kudos | null>(null);
const editOpen = ref(false);
function edit(kudos: Kudos): void {
  editing.value = kudos;
  editOpen.value = true;
}

const gameLabel = (kudos: Kudos) => kudos.game?.name ?? "une partie supprimée";
const empty = computed(() => {
  if (props.mode === "sent") return "Vous n'avez pas encore laissé de pouce.";
  return props.own ? "Pas encore de remerciement." : `Pas encore de remerciement pour ${props.name}.`;
});
</script>

<template>
  <div :aria-busy="loading">
    <p v-if="loadFailed" role="alert" class="text-sm text-error-accent mt-2">
      Impossible de charger les remerciements. Réessayez.
    </p>
    <EmptyState v-else-if="!items.length && !loading" icon="ph-hand-heart" :text="empty" />

    <div v-for="group in groups" :key="group.key" class="mt-3">
      <h3 v-if="group.title" class="font-bold mb-2">
        <RouterLink v-if="group.link" :to="group.link" class="link link-hover">{{ group.title }}</RouterLink>
        <span v-else>{{ group.title }}</span>
      </h3>
      <ul class="space-y-3">
        <li
          v-for="kudos in group.items"
          :key="kudos.id"
          class="rounded-box bg-base-200 p-3 sm:p-4 flex gap-3 items-start"
        >
          <RouterLink :to="memberPath(other(kudos).id)" class="shrink-0 rounded-full" :aria-label="`Profil de ${other(kudos).name}`">
            <UserAvatar :user="other(kudos)" size="lg" />
          </RouterLink>
          <div class="flex-1 min-w-0 space-y-1">
            <p class="text-sm">
              <template v-if="sort !== 'member'">
                <span v-if="mode === 'sent'" class="text-base-content/70">Pour </span>
                <RouterLink :to="memberPath(other(kudos).id)" class="link link-hover font-bold">{{
                  other(kudos).name
                }}</RouterLink>
              </template>
              <template v-if="sort !== 'game'">
                <span class="text-base-content/70">{{ sort === "member" ? "" : " · " }}</span>
                <RouterLink v-if="kudos.game" :to="`/annonces/${kudos.game.slug}/`" class="link link-hover">{{
                  kudos.game.name
                }}</RouterLink>
                <span v-else class="text-base-content/70">Annonce supprimée</span>
              </template>
              <span class="text-base-content/70"> · {{ day(kudos.created_at) }}</span>
              <span v-if="kudos.reported && !own" class="badge badge-sm badge-outline ml-1">Signalé</span>
            </p>
            <p v-if="kudos.reported && own" class="text-sm text-base-content/70">
              Message signalé aux admins : il ne vous est plus affiché.
            </p>
            <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
            <div
              v-else-if="kudos.message_html"
              class="prose prose-sm max-w-none break-words"
              v-html="kudos.message_html"
            ></div>
            <!-- eslint-enable vue/no-v-html -->
            <p v-else class="text-sm text-base-content/70">Un pouce, sans message.</p>
          </div>
          <div class="flex flex-wrap gap-1 shrink-0 justify-end">
            <template v-if="mode === 'sent'">
              <button
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`Modifier le pouce laissé à ${kudos.receiver.name} pour ${gameLabel(kudos)}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="edit(kudos)"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier
              </button>
              <button
                type="button"
                class="btn btn-sm btn-ghost text-error-accent"
                :aria-label="`Retirer le pouce laissé à ${kudos.receiver.name} pour ${gameLabel(kudos)}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askDelete(kudos)"
              >
                <i class="ph ph-trash" aria-hidden="true"></i>
              </button>
            </template>
            <template v-else>
              <button
                v-if="own && kudos.message && !kudos.reported"
                type="button"
                class="btn btn-sm btn-ghost"
                :aria-label="`Signaler le message de ${kudos.giver.name}`"
                aria-haspopup="dialog"
                :disabled="busy"
                @click="askReport(kudos)"
              >
                <i class="ph ph-flag" aria-hidden="true"></i>
              </button>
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
            </template>
          </div>
        </li>
      </ul>
    </div>

    <p v-if="failure" role="alert" class="text-sm text-error-accent mt-2">{{ failure }}</p>
    <p v-if="more" class="text-center mt-3">
      <button type="button" class="btn btn-sm" :disabled="loading" @click="showMore">Voir plus</button>
    </p>

    <ModalDialog v-model:open="reportOpen" title="Signaler ce remerciement" icon="ph-flag" icon-class="text-error-accent">
      <form class="py-3 space-y-3" @submit.prevent="sendReport">
        <p class="text-sm">
          Le message de {{ reporting?.giver.name }} est envoyé aux admins et ne vous est plus affiché.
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

    <ModalDialog
      v-model:open="deleteOpen"
      :title="mode === 'sent' ? 'Retirer ce pouce ?' : 'Supprimer ce remerciement ?'"
      icon="ph-trash"
      icon-class="text-error-accent"
    >
      <p class="py-3 text-sm">
        <template v-if="mode === 'sent'">
          Le pouce laissé à {{ deleting?.receiver.name }} pour {{ deleting && gameLabel(deleting) }} sera retiré.
        </template>
        <template v-else>
          Le remerciement de {{ deleting?.giver.name }} sera supprimé. Cette action est définitive.
        </template>
      </p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="deleteOpen = false">Annuler</button>
        <button type="button" class="btn btn-error" :disabled="busy" @click="confirmDelete">
          {{ mode === "sent" ? "Retirer" : "Supprimer" }}
        </button>
      </div>
    </ModalDialog>

    <KudosDialog
      v-if="editing"
      v-model:open="editOpen"
      :member-id="editing.receiver.id"
      :name="editing.receiver.name"
      :games="[]"
      :editing="editing"
      @saved="(message) => emit('changed', message)"
    />
  </div>
</template>
