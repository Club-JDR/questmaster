<script setup lang="ts">
/**
 * A media of the library (`/admin/media/<id>/edit`, `media.upload`): its
 * address and Markdown snippet, its size and uses, its text alternative, and
 * its deletion while nothing uses it.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { fromNaiveUtc, toParisInput } from "@shared/format";

import { type ActionStatus } from "../../admin/lists";
import { mediaError } from "../../admin/media";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { flashOnNextPage } from "../../flash";
import { useUnsavedGuard } from "../../unsaved";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/media/";

const route = useRoute();
const router = useRouter();
const mediaId = computed(() => Number(route.params.id));
const media = useResource(() => apiGet("/media/{mediaId}/", { mediaId: mediaId.value }));

const form = ref({ altText: "", decorative: false });
const { saved: markSaved } = useUnsavedGuard(() => form.value);
watch(media.data, (loaded) => {
  if (!loaded) return;
  form.value = { altText: loaded.alt_text ?? "", decorative: loaded.is_decorative };
  markSaved();
});

const isImage = computed(() => media.data.value?.kind === "image");
const added = computed(() => {
  const created = media.data.value?.created_at;
  return created ? toParisInput(fromNaiveUtc(created)).replace("T", " ") : "—";
});

const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);
async function save(): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      const saved = await apiSend(
        "patch",
        "/media/{mediaId}/",
        { mediaId: mediaId.value },
        { alt_text: form.value.altText.trim(), is_decorative: isImage.value && form.value.decorative },
      );
      if (media.data.value) media.data.value = { ...media.data.value, ...saved };
      outcome.value = { ok: true, message: "Description enregistrée." };
    },
    (error) => {
      outcome.value = { ok: false, message: mediaError(error) };
    },
  );
}

const confirmOpen = ref(false);
async function remove(): Promise<void> {
  confirmOpen.value = false;
  await run(
    async () => {
      outcome.value = null;
      await apiSend("delete", "/media/{mediaId}/", { mediaId: mediaId.value });
      markSaved();
      flashOnNextPage({ category: "success", message: "Média supprimé." });
      await router.push(LIST);
    },
    async (error) => {
      outcome.value = { ok: false, message: mediaError(error) };
      await media.refresh();
    },
  );
}
</script>

<template>
  <AdminPageHeader
    :title="media.data.value?.original_name ?? 'Média'"
    :icon="media.data.value && !isImage ? 'ph-file-pdf' : 'ph-image'"
  />
  <RouterLink :to="LIST" class="btn btn-ghost btn-sm gap-1 mb-4">
    <i class="ph ph-arrow-left" aria-hidden="true"></i> Médiathèque
  </RouterLink>
  <LoadStatus :state="media.state.value" :retry="media.load" not-found="Média introuvable." failed="Impossible de charger le média.">
    <!-- The file and its details, beside the description and removal cards. -->
    <template v-if="!media.data.value" #skeleton>
      <div class="grid gap-4 lg:grid-cols-2">
        <div class="card bg-base-100">
          <div class="card-body">
            <div class="skeleton w-full aspect-video"></div>
            <div class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm mt-3">
              <template v-for="index in 6" :key="index">
                <span class="skeleton inline-block align-middle h-4 w-20"></span>
                <span class="skeleton inline-block align-middle h-4 w-2/3"></span>
              </template>
            </div>
          </div>
        </div>
        <div class="flex flex-col gap-4">
          <div class="card bg-base-100">
            <div class="card-body space-y-3">
              <div class="card-title text-lg"><span class="skeleton inline-block align-middle h-5 w-28"></span></div>
              <SkeletonField />
              <SkeletonField shape="toggle" />
              <div class="flex justify-end"><div class="skeleton h-10 w-28"></div></div>
            </div>
          </div>
          <div class="card bg-base-100">
            <div class="card-body">
              <div class="card-title text-lg"><span class="skeleton inline-block align-middle h-5 w-28"></span></div>
              <p class="text-sm">
                <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
                <span class="skeleton inline-block align-middle h-4 w-1/2"></span>
              </p>
              <div class="skeleton h-8 w-44 mt-2"></div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </LoadStatus>
  <template v-if="media.data.value">
    <AdminActionStatus :status="outcome" />
    <div class="grid gap-4 lg:grid-cols-2">
      <div class="card bg-base-100">
        <div class="card-body">
          <img
            v-if="isImage"
            :src="media.data.value.url"
            :srcset="media.data.value.srcset ?? undefined"
            sizes="(min-width: 1024px) 50vw, 100vw"
            :alt="media.data.value.alt_text ?? ''"
            :width="media.data.value.width ?? undefined"
            :height="media.data.value.height ?? undefined"
            class="w-full h-auto rounded"
          />
          <a v-else :href="media.data.value.url" class="btn gap-1 w-fit" target="_blank" rel="noopener">
            <i class="ph ph-file-pdf" aria-hidden="true"></i> Ouvrir le PDF <span class="sr-only">(nouvel onglet)</span>
          </a>
          <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm mt-3">
            <dt class="font-semibold">Adresse</dt>
            <dd class="break-all"><code>{{ media.data.value.url }}</code></dd>
            <template v-if="isImage">
              <dt class="font-semibold">Markdown</dt>
              <dd class="break-all"><code>![{{ media.data.value.alt_text ?? "" }}]({{ media.data.value.url }})</code></dd>
              <dt class="font-semibold">Dimensions</dt>
              <dd>{{ media.data.value.width }} × {{ media.data.value.height }} px (WebP)</dd>
            </template>
            <dt class="font-semibold">Poids</dt>
            <dd>{{ (media.data.value.size / 1024).toFixed(1) }} Ko</dd>
            <dt class="font-semibold">Ajouté</dt>
            <dd>{{ added }}<template v-if="media.data.value.uploaded_by"> par {{ media.data.value.uploaded_by.name }}</template></dd>
            <dt class="font-semibold">Utilisations</dt>
            <dd>{{ media.data.value.references }} (pages, actualités, systèmes, VTT)</dd>
          </dl>
        </div>
      </div>

      <div class="flex flex-col gap-4">
        <div class="card bg-base-100">
          <form id="description-form" class="card-body space-y-3" @submit.prevent="save">
            <h2 class="card-title text-lg">Description</h2>
            <div class="flex flex-col gap-1">
              <label for="alt_text" :class="LABEL">{{ isImage ? "Texte alternatif" : "Description" }}</label>
              <input id="alt_text" v-model="form.altText" type="text" class="input input-bordered w-full" autocomplete="off" />
            </div>
            <label v-if="isImage" class="flex items-center gap-2 cursor-pointer">
              <input v-model="form.decorative" type="checkbox" class="checkbox checkbox-sm" />
              <span class="text-sm">Image décorative (n'apporte aucune information)</span>
            </label>
            <div class="flex justify-end">
              <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
            </div>
          </form>
        </div>
        <div class="card bg-base-100">
          <div class="card-body">
            <h2 class="card-title text-lg">Supprimer</h2>
            <p v-if="media.data.value.references" class="text-sm">
              Ce média est utilisé {{ media.data.value.references }} fois : retirez-le des contenus concernés avant de le
              supprimer.
            </p>
            <template v-else>
              <p class="text-sm">
                Les images insérées dans le texte d'une page ne sont pas comptées : vérifiez qu'aucun contenu ne l'affiche
                encore.
              </p>
              <button
                type="button"
                class="btn btn-outline btn-sm gap-1 mt-2 w-fit text-error-accent"
                :disabled="busy"
                @click="confirmOpen = true"
              >
                <i class="ph ph-trash" aria-hidden="true"></i> Supprimer le fichier
              </button>
            </template>
          </div>
        </div>
      </div>
    </div>
    <ModalDialog v-model:open="confirmOpen" title="Supprimer le fichier" icon="ph-trash" icon-class="text-error">
      <p class="py-4 text-left whitespace-normal">Supprimer définitivement ce fichier ?</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="confirmOpen = false">Annuler</button>
        <button type="button" class="btn btn-error" @click="remove">Supprimer</button>
      </div>
    </ModalDialog>
  </template>
</template>
