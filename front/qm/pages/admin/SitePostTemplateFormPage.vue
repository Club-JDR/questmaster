<script setup lang="ts">
/**
 * Create or edit a news article's template (`/admin/site/templates/new`,
 * `/admin/site/templates/<id>/edit`, `site.edit`). `?article=<id>` starts a new one from an
 * article, as saved.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import {
  BLOCKS,
  fromPost,
  NAME_MAX,
  placeholderRefusal,
  TEMPLATE_ERRORS,
  TEMPLATES_PATH,
  templateBody,
  TITLE_MAX,
  toTemplateForm,
  WORDS,
  type PostTemplateForm,
} from "../../admin/postTemplates";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import MediaPicker from "../../components/admin/MediaPicker.vue";
import MarkdownEditor from "../../components/forms/MarkdownEditor.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "font-normal text-xs text-base-content/70";

const route = useRoute();
const articleId = computed(() => Number(route.query.article) || null);

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (templateId) => apiGet("/site/post-templates/{id}/", { id: templateId }),
  toForm: toTemplateForm,
  proposed: async (): Promise<Partial<PostTemplateForm>> =>
    articleId.value === null ? {} : fromPost(await apiGet("/site/posts/{postId}/", { postId: articleId.value })),
  save: (templateId, values: PostTemplateForm) =>
    templateId === null
      ? apiSend("post", "/site/post-templates/", {}, templateBody(values))
      : apiSend("put", "/site/post-templates/{id}/", { id: templateId }, templateBody(values)),
  list: TEMPLATES_PATH,
  messages: { created: "Modèle créé.", updated: "Modèle mis à jour." },
  errors: TEMPLATE_ERRORS,
  worded: placeholderRefusal,
});
</script>

<template>
  <AdminPageHeader :title="id === null ? `Nouveau modèle d'actualité` : `Modèle d'actualité`" icon="ph-stack" />
  <LoadStatus
    :state="row.state.value"
    :retry="row.load"
    :not-found="id === null ? 'Actualité introuvable.' : 'Modèle introuvable.'"
    failed="Impossible de charger le modèle."
  >
    <!-- Name, title, excerpt, content, cover, then the SEO fields. -->
    <template v-if="row.state.value !== 'ready'" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'textarea', 'textarea', 'picker', 'input', 'input', 'textarea']" wide />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div class="flex flex-col gap-1">
        <label for="name" :class="LABEL">Nom du modèle</label>
        <input id="name" v-model="form.name" type="text" class="input w-full max-w-xl" required :maxlength="NAME_MAX" autocomplete="off" />
      </div>
      <section class="rounded-box border border-base-300 p-3 text-sm" aria-labelledby="placeholders-heading">
        <h2 id="placeholders-heading" class="font-semibold">Repères remplacés à la création de l'actualité</h2>
        <p class="mt-1">Dans tous les textes :</p>
        <ul class="list-disc pl-5">
          <li v-for="word in WORDS" :key="word.text"><code>{{ word.text }}</code> : {{ word.meaning }}</li>
        </ul>
        <p class="mt-1">Dans le contenu seulement, d'après les parties publiées (aucun membre n'est nommé) :</p>
        <ul class="list-disc pl-5">
          <li v-for="block in BLOCKS" :key="block.text"><code>{{ block.text }}</code> : {{ block.meaning }}</li>
        </ul>
      </section>
      <div class="flex flex-col gap-1">
        <label for="title" :class="LABEL">Titre</label>
        <input id="title" v-model="form.title" type="text" class="input w-full" required :maxlength="TITLE_MAX" autocomplete="off" />
      </div>
      <div class="flex flex-col gap-1">
        <label for="excerpt" :class="LABEL">Chapeau</label>
        <textarea id="excerpt" v-model="form.excerpt" rows="2" class="textarea w-full"></textarea>
      </div>
      <div class="flex flex-col gap-1">
        <span id="body_md_label" :class="LABEL">Contenu <span :class="HINT">(Markdown ; commencez les sous-titres à ##)</span></span>
        <MarkdownEditor v-model="form.bodyMd" label-id="body_md_label" min-height="300px" />
      </div>
      <div class="max-w-xl">
        <MediaPicker id="cover_media_id" v-model="form.coverMediaId" label="Image de couverture" />
      </div>
      <fieldset class="space-y-3">
        <legend class="font-semibold">Référencement</legend>
        <div class="flex flex-col gap-1">
          <label for="focus_keyphrase" :class="LABEL">Expression clé principale</label>
          <input id="focus_keyphrase" v-model="form.focusKeyphrase" type="text" class="input w-full" autocomplete="off" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="seo_title" :class="LABEL">Titre SEO <span :class="HINT">(par défaut : le titre)</span></label>
          <input id="seo_title" v-model="form.seoTitle" type="text" class="input w-full" autocomplete="off" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="meta_description" :class="LABEL">Méta-description <span :class="HINT">(par défaut : le chapeau)</span></label>
          <textarea id="meta_description" v-model="form.metaDescription" rows="3" class="textarea w-full"></textarea>
        </div>
        <div class="max-w-xl">
          <MediaPicker
            id="og_image_media_id"
            v-model="form.ogImageMediaId"
            label="Image de partage"
            help="réseaux sociaux ; par défaut : la couverture"
          />
        </div>
      </fieldset>
      <label class="flex items-center gap-2 cursor-pointer">
        <input id="announce" v-model="form.announce" type="checkbox" class="checkbox checkbox-sm" />
        Cocher « Annoncer sur Discord » dans l'actualité créée
      </label>
      <div>
        <label class="flex items-center gap-2 cursor-pointer">
          <input id="monthly" v-model="form.monthly" type="checkbox" class="checkbox checkbox-sm" aria-describedby="monthly-help" />
          Modèle des actualités du mois
        </label>
        <p id="monthly-help" class="text-sm text-base-content/70">
          Le 1er de chaque mois, il donne un brouillon sur le mois précédent et une tâche de relecture aux admins. Un
          seul modèle à la fois : celui-ci prend la place de l'ancien.
        </p>
      </div>
      <AdminFormFooter :error="error" :busy="busy" :cancel="TEMPLATES_PATH" />
    </form>
  </div>
</template>
