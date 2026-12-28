<script setup lang="ts">
/**
 * The media library (`/admin/media/`, `media.upload`): images and PDF
 * documents, searched and paginated by the API, and the upload form (images
 * are converted to WebP; an informative image needs its text alternative).
 */
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { ApiError, apiGet, apiUpload } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { ADMIN_PAGE_SIZE, useListQuery, type ActionStatus } from "../../admin/lists";
import { mediaError } from "../../admin/media";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import { flashOnNextPage } from "../../flash";
import { LABEL } from "@shared/forms";


const router = useRouter();
const { search, page } = useListQuery();
const media = useResource(() =>
  apiGet("/media/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE, ...(search.value ? { search: search.value } : {}) }),
);
watch([search, page], () => void media.load());
const maxMb = computed(() => {
  const bytes = (media.data.value as { max_upload_bytes?: number } | null)?.max_upload_bytes;
  return bytes ? Math.floor(bytes / (1024 * 1024)) : null;
});

const fileInput = ref<HTMLInputElement | null>(null);
const altText = ref("");
const decorative = ref(false);
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

async function upload(): Promise<void> {
  const file = fileInput.value?.files?.[0];
  if (!file) {
    outcome.value = { ok: false, message: "Choisissez un fichier à téléverser." };
    return;
  }
  await run(
    async () => {
      outcome.value = null;
      const form = new FormData();
      form.append("file", file);
      form.append("alt_text", altText.value);
      form.append("is_decorative", decorative.value ? "true" : "false");
      const created = await apiUpload(form);
      flashOnNextPage({ category: "success", message: "Fichier ajouté à la médiathèque." });
      await router.push(`/admin/media/${created.id}/edit`);
    },
    (error) => {
      // A body above the server's limit is refused before the API (413).
      outcome.value = {
        ok: false,
        message: error instanceof ApiError && error.status === 413 ? "Le fichier est trop volumineux." : mediaError(error),
      };
    },
  );
}
</script>

<template>
  <AdminPageHeader title="Médiathèque" icon="ph-images" />
  <AdminActionStatus :status="outcome" />
  <div class="card bg-base-100 mb-4">
    <form id="upload-form" class="card-body grid gap-3 md:grid-cols-2" @submit.prevent="upload">
      <h2 class="card-title text-lg md:col-span-2">Ajouter un fichier</h2>
      <div class="flex flex-col gap-1">
        <label for="file" :class="LABEL">Fichier</label>
        <input
          id="file"
          ref="fileInput"
          type="file"
          required
          class="file-input file-input-bordered w-full"
          accept="image/jpeg,image/png,image/webp,image/gif,image/avif,application/pdf"
          aria-describedby="file-help"
        />
        <p id="file-help" class="text-sm text-base-content/70 mt-1">
          Images JPEG, PNG, WebP, GIF ou AVIF (converties en WebP, 1920 px de large au plus), ou documents PDF.
          <template v-if="maxMb">{{ maxMb }} Mo maximum.</template> Pas de SVG.
        </p>
      </div>
      <div class="flex flex-col gap-1">
        <label for="alt_text" :class="LABEL">Texte alternatif</label>
        <input id="alt_text" v-model="altText" type="text" class="input input-bordered w-full" autocomplete="off" aria-describedby="alt-help" />
        <p id="alt-help" class="text-sm text-base-content/70 mt-1">
          Décrivez ce que montre l'image, pour les personnes qui ne la voient pas. Obligatoire pour une image, sauf si
          elle est décorative.
        </p>
        <label class="flex items-center gap-2 cursor-pointer mt-1">
          <input v-model="decorative" type="checkbox" class="checkbox checkbox-sm" />
          <span class="text-sm">Image décorative (n'apporte aucune information)</span>
        </label>
      </div>
      <div class="md:col-span-2 flex justify-end">
        <button type="submit" class="btn btn-primary gap-1" :disabled="busy">
          <i class="ph ph-upload-simple" aria-hidden="true"></i> Téléverser
        </button>
      </div>
    </form>
  </div>
  <AdminSearchBar placeholder="Rechercher par nom ou texte alternatif…" />
  <LoadStatus :state="media.state.value" :retry="media.load" loading="Chargement de la médiathèque…" failed="Impossible de charger la médiathèque.">
    <!-- The library's thumbnails: picture, name, alternative text. -->
    <template v-if="!media.data.value" #skeleton>
      <ul class="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-6">
        <li v-for="index in 8" :key="index" class="card bg-base-100 overflow-hidden">
          <div class="skeleton h-32 w-full rounded-none"></div>
          <span class="block p-2 text-xs">
            <span class="block"><span class="skeleton inline-block align-middle h-3 w-3/4"></span></span>
            <span class="block"><span class="skeleton inline-block align-middle h-3 w-1/2"></span></span>
          </span>
        </li>
      </ul>
    </template>
  </LoadStatus>
  <template v-if="media.data.value">
    <ul v-if="media.data.value.items.length" class="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-6">
      <li v-for="item in media.data.value.items" :key="item.id" class="card bg-base-100 overflow-hidden">
        <RouterLink :to="`/admin/media/${item.id}/edit`" class="block">
          <img
            v-if="item.kind === 'image'"
            :src="item.url"
            :srcset="item.srcset ?? undefined"
            sizes="320px"
            alt=""
            loading="lazy"
            width="320"
            height="200"
            class="w-full h-32 object-cover bg-base-200"
          />
          <span v-else class="flex w-full h-32 items-center justify-center bg-base-200" aria-hidden="true">
            <i class="ph ph-file-pdf text-5xl"></i>
          </span>
          <span class="block p-2 text-xs">
            <span class="block font-semibold truncate">{{ item.original_name }}</span>
            <span class="block text-base-content/70 truncate">{{
              item.alt_text || (item.is_decorative ? "Image décorative" : "Document PDF")
            }}</span>
          </span>
        </RouterLink>
      </li>
    </ul>
    <EmptyState v-else icon="ph-images" text="Aucun média." />
    <AdminPager
      :page="media.data.value.page"
      :pages="media.data.value.pages"
      :total="media.data.value.total"
      label="Pages de la médiathèque"
    />
  </template>
</template>
