<script setup lang="ts">
/**
 * Write a page or a news article of the public site (`/admin/site/pages/new`,
 * `/admin/site/pages/<id>/edit`, the same under `/admin/site/posts/`,
 * `site.edit`): the Markdown content, its publication (status needs
 * `site.publish`), and its referencing with a Google preview and a live SEO
 * analysis (`seoAnalyzer.js`, in the browser). Saving stays on the form.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { frontConfig } from "@shared/config";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import { adminError, type ActionStatus } from "../../admin/lists";
import { fromFilled, type SitePostFilled, TEMPLATES_PATH } from "../../admin/postTemplates";
import { canOpen } from "../../admin/sections";
import { analyze, META_MAX, scoreOf, SEO_TITLE_MAX } from "../../admin/seoAnalyzer";
import {
  CONTENT_CODE_ERRORS,
  CONTENT_FIELD_ERRORS,
  duplicateChecks,
  pageBody,
  POSTS_PREFIX,
  postBody,
  SEO_BADGES,
  seoCheckQuery,
  seoLevel,
  type SeoDuplicates,
  slugPreview,
  STATUS_LABELS,
  STATUSES,
  toContentForm,
  type ContentKind,
  type SitePage,
  type SitePost,
} from "../../admin/site";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import MediaPicker from "../../components/admin/MediaPicker.vue";
import PageSpeedAudit from "../../components/admin/PageSpeedAudit.vue";
import PostAnnouncement from "../../components/admin/PostAnnouncement.vue";
import PostTemplateStart from "../../components/admin/PostTemplateStart.vue";
import MarkdownEditor from "../../components/forms/MarkdownEditor.vue";
import { flashOnNextPage } from "../../flash";
import { SITE_CONTENT_TOUR } from "../../tours";
import { useUnsavedGuard } from "../../unsaved";
import { LABEL, LABEL_NOTE } from "@shared/forms";


const route = useRoute();
const router = useRouter();
const { session } = useSession();
const canPublish = computed(() => canOpen(session.user as Schemas["User"] | null, "site.publish"));
const config = frontConfig();

const kind = computed<ContentKind>(() => (route.path.startsWith("/admin/site/posts") ? "post" : "page"));
const isPost = computed(() => kind.value === "post");
const list = computed(() => (isPost.value ? "/admin/site/posts/" : "/admin/site/pages/"));
const contentId = computed(() => (route.params.id ? Number(route.params.id) : null));

function loadContent(id: number | null) {
  if (id === null) return null;
  return isPost.value
    ? apiGet("/site/posts/{postId}/", { postId: id })
    : apiGet("/site/pages/{pageId}/", { pageId: id });
}

const page = useResource(async () => {
  const id = contentId.value;
  const [content, parents] = await Promise.all([
    loadContent(id),
    isPost.value ? [] : apiGet("/site/pages/parent-choices/", {}, id === null ? {} : { exclude: id }),
  ]);
  return { content: content as SitePage | SitePost | null, parents };
});
watch([contentId, kind], () => void page.load());

const content = ref<SitePage | SitePost | null>(null);
/** What visitors read is changed by someone who may publish (the API refuses otherwise). */
const locked = computed(() => !canPublish.value && content.value?.status === "published");
const form = ref(toContentForm(null));
const { saved: markSaved } = useUnsavedGuard(() => form.value);
watch(page.data, (loaded) => {
  if (!loaded) return;
  content.value = loaded.content;
  form.value = toContentForm(loaded.content);
  markSaved();
});

const announcedAt = computed(() => (content.value && isPost.value ? (content.value as SitePost).announced_at : null));
/** A template replaces what the form holds but the address, the status and the date. */
function fillWith(filled: SitePostFilled): void {
  form.value = { ...form.value, ...fromFilled(filled) };
}
const asPage = computed(() => (content.value && !isPost.value ? (content.value as SitePage) : null));
const title = computed(() => content.value?.title ?? (isPost.value ? "Nouvelle actualité" : "Nouvelle page"));
const pathPrefix = computed(() => {
  if (isPost.value) return POSTS_PREFIX;
  const parent = page.data.value?.parents.find((choice) => choice.id === form.value.parentId);
  return parent ? `/${parent.slug}/` : "/";
});
const siteHost = computed(() => config.siteUrl.replace(/^https?:\/\//, ""));

// ── Live SEO ──
const effectiveSlug = computed(() => form.value.slug.trim() || slugPreview(form.value.title));
const analysis = computed(() =>
  analyze({
    kind: kind.value,
    title: form.value.title.trim(),
    seoTitle: form.value.seoTitle.trim(),
    metaDescription: form.value.metaDescription.trim(),
    excerpt: form.value.excerpt.trim(),
    slug: effectiveSlug.value,
    keyphrase: form.value.focusKeyphrase.trim(),
    body: form.value.bodyMd,
    hasShareImage: form.value.ogImageMediaId !== null || form.value.coverMediaId !== null,
    siteUrl: config.siteUrl,
  }),
);
// ── What other contents already use, a moment after the typing stops (only the latest answer counts) ──
const SEO_CHECK_DELAY_MS = 500;
const duplicates = ref<SeoDuplicates | null>(null);
const checkQuery = computed(() =>
  form.value.title.trim() ? JSON.stringify(seoCheckQuery(kind.value, contentId.value, form.value)) : "",
);
let checkTimer: ReturnType<typeof setTimeout> | undefined;
let asked = 0;
watch(
  checkQuery,
  (query) => {
    clearTimeout(checkTimer);
    const call = ++asked;
    if (!query) {
      duplicates.value = null;
      return;
    }
    checkTimer = setTimeout(async () => {
      try {
        const answer = await apiGet("/site/seo-check/", {}, JSON.parse(query));
        if (call === asked) duplicates.value = answer;
      } catch {
        // The analysis still shows; only the comparison with the other contents is missing.
        if (call === asked) duplicates.value = null;
      }
    }, SEO_CHECK_DELAY_MS);
  },
  { immediate: true },
);
onBeforeUnmount(() => clearTimeout(checkTimer));
const results = computed(() => [
  ...(duplicates.value ? duplicateChecks(duplicates.value) : []),
  ...analysis.value.results,
]);
const score = computed(() => scoreOf(results.value));

const level = computed(() => SEO_BADGES[seoLevel(score.value)]);
const checks = computed(() => {
  const order = { bad: 0, ok: 1, good: 2 };
  return [...results.value].sort((a, b) => order[a.status] - order[b.status]);
});
const CHECK_STYLE = {
  good: { icon: "ph-check-circle", color: "text-success-accent", said: "Bon" },
  ok: { icon: "ph-warning-circle", color: "text-warning-accent", said: "À améliorer" },
  bad: { icon: "ph-x-circle", color: "text-error-accent", said: "Problème" },
} as const;

const serp = computed(() => ({
  url: siteHost.value + pathPrefix.value + (effectiveSlug.value ? `${effectiveSlug.value}/` : ""),
  title: `${form.value.seoTitle.trim() || form.value.title.trim() || "Titre de la page"} · Club JDR`,
  description:
    form.value.metaDescription.trim() ||
    form.value.excerpt.trim() ||
    "Ajoutez une méta-description pour maîtriser ce texte.",
}));

function counter(text: string, fallback: string, max: number): { text: string; over: boolean } {
  const length = (text.trim() || fallback.trim()).length;
  const over = length > max;
  return { text: `${length} / ${max} caractères${over ? " : trop long, le texte sera coupé" : ""}`, over };
}
const seoTitleCount = computed(() => counter(form.value.seoTitle, form.value.title, SEO_TITLE_MAX));
const metaCount = computed(() => counter(form.value.metaDescription, form.value.excerpt, META_MAX));

// ── Save ──
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);
const statusKept = ref(false);

function refusal(error: unknown): string {
  if (error instanceof ApiError && CONTENT_CODE_ERRORS[error.code]) return CONTENT_CODE_ERRORS[error.code]!;
  return adminError(error, CONTENT_FIELD_ERRORS, "Les informations saisies sont invalides.");
}

async function submit(): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      statusKept.value = false;
      const requested = form.value.status;
      const seoScore = score.value;
      const id = contentId.value;
      let saved: SitePage | SitePost;
      if (isPost.value) {
        const body = postBody(form.value, seoScore);
        saved =
          id === null
            ? await apiSend("post", "/site/posts/", {}, body)
            : await apiSend("put", "/site/posts/{postId}/", { postId: id }, body);
      } else {
        const body = pageBody(form.value, seoScore);
        saved =
          id === null
            ? await apiSend("post", "/site/pages/", {}, body)
            : await apiSend("put", "/site/pages/{pageId}/", { pageId: id }, body);
      }
      const kept = saved.status !== requested;
      markSaved();
      if (id === null) {
        flashOnNextPage({ category: "success", message: isPost.value ? "Actualité créée." : "Page créée." });
        if (kept)
          flashOnNextPage({
            category: "warning",
            message: "Seul·e un·e éditeur·rice autorisé·e peut changer le statut de publication.",
          });
        await router.push(`${list.value}${saved.id}/edit`);
        return;
      }
      content.value = saved;
      form.value = toContentForm(saved);
      markSaved();
      statusKept.value = kept;
      outcome.value = { ok: true, message: isPost.value ? "Actualité enregistrée." : "Page enregistrée." };
    },
    (error) => {
      outcome.value = { ok: false, message: refusal(error) };
    },
  );
}
</script>

<template>
  <PageTour :steps="SITE_CONTENT_TOUR" :ready="!!page.data.value" />
  <AdminPageHeader :title="title" :icon="isPost ? 'ph-newspaper' : 'ph-file-text'" />
  <div data-tour="site-content-links" class="flex flex-wrap gap-2 mb-4">
    <RouterLink :to="list" class="btn btn-ghost btn-sm gap-1">
      <i class="ph ph-arrow-left" aria-hidden="true"></i> {{ isPost ? "Revenir aux actualités" : "Revenir aux pages" }}
    </RouterLink>
    <a v-if="content?.preview_url" :href="content.preview_url" target="_blank" rel="noopener" class="btn btn-sm gap-1">
      <i class="ph ph-eye" aria-hidden="true"></i> Voir l'aperçu sur le site
      <span class="sr-only">(nouvel onglet, lien valable une heure)</span>
    </a>
    <a v-if="content?.public_url" :href="content.public_url" target="_blank" rel="noopener" class="btn btn-sm gap-1">
      <i class="ph ph-arrow-square-out" aria-hidden="true"></i> Voir en ligne <span class="sr-only">(nouvel onglet)</span>
    </a>
    <RouterLink v-if="isPost && content" :to="`${TEMPLATES_PATH}new?article=${content.id}`" class="btn btn-sm gap-1">
      <i class="ph ph-stack" aria-hidden="true"></i> Enregistrer comme modèle
    </RouterLink>
  </div>
  <LoadStatus :state="page.state.value" :retry="page.load" :not-found="isPost ? 'Actualité introuvable.' : 'Page introuvable.'" failed="Impossible de charger le contenu.">
    <!-- The text card (title, address, Markdown body) beside the publication and SEO cards. -->
    <template v-if="!page.data.value" #skeleton>
      <div class="grid gap-4 xl:grid-cols-3">
        <div class="card bg-base-100 xl:col-span-2">
          <div class="card-body space-y-3">
            <SkeletonField />
            <div class="flex flex-col gap-1">
              <SkeletonField />
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-3/4"></span></span>
            </div>
            <div class="flex flex-col gap-1">
              <span class="block text-sm mb-0.5"><span class="skeleton inline-block align-middle h-4 w-32"></span></span>
              <div class="skeleton h-112 w-full"></div>
            </div>
          </div>
        </div>
        <div class="space-y-4">
          <div class="card bg-base-100">
            <div class="card-body space-y-3">
              <div class="card-title text-lg"><span class="skeleton inline-block align-middle h-5 w-28"></span></div>
              <SkeletonField />
              <div class="flex flex-col gap-1">
                <SkeletonField />
                <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-3/4"></span></span>
              </div>
              <SkeletonField shape="toggle" />
              <div class="grid grid-cols-3 gap-2">
                <SkeletonField class="col-span-2" />
                <SkeletonField />
              </div>
              <div class="flex justify-end gap-2">
                <div class="skeleton h-10 w-20"></div>
                <div class="skeleton h-10 w-28"></div>
              </div>
            </div>
          </div>
          <!-- The SEO card: its fields, then the search result's preview. -->
          <div class="card bg-base-100">
            <div class="card-body space-y-3">
              <div class="card-title text-lg"><span class="skeleton inline-block align-middle h-5 w-36"></span></div>
              <SkeletonField />
              <div
                v-for="(shape, index) in ['input', 'textarea', 'picker', 'textarea'] as const"
                :key="index"
                class="flex flex-col gap-1"
              >
                <SkeletonField :shape="shape" />
                <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-3/4"></span></span>
              </div>
              <SkeletonField shape="toggle" />
              <div class="skeleton h-100 w-full"></div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <AdminActionStatus :status="outcome" />
    <div v-if="statusKept" role="status" class="alert alert-warning text-sm mb-4">
      <i class="ph ph-warning" aria-hidden="true"></i>
      <span>Seul·e un·e éditeur·rice autorisé·e peut changer le statut de publication.</span>
    </div>
    <div v-if="locked" role="status" class="alert alert-info text-sm mb-4">
      <i class="ph ph-lock-simple" aria-hidden="true"></i>
      <span
        >Ce contenu est en ligne : seules les personnes ayant le droit « Publier le contenu du site » peuvent le modifier.</span
      >
    </div>
    <PostTemplateStart v-if="isPost && contentId === null" data-tour="site-content-template" @filled="fillWith" />
    <form id="content-form" class="grid gap-4 xl:grid-cols-3" @submit.prevent="submit">
      <div data-tour="site-content-text" class="card bg-base-100 xl:col-span-2">
        <div class="card-body space-y-3">
          <div class="flex flex-col gap-1">
            <label for="title" :class="LABEL"
              >Titre <span :class="LABEL_NOTE">(titre affiché en haut de la {{ isPost ? "actualité" : "page" }})</span></label
            >
            <input id="title" v-model="form.title" type="text" class="input input-bordered w-full" required autocomplete="off" />
          </div>
          <div class="flex flex-col gap-1">
            <label for="slug" :class="LABEL">Slug <span :class="LABEL_NOTE">(fin de l'adresse ; généré depuis le titre si vide)</span></label>
            <div class="input input-bordered w-full flex items-center gap-1">
              <span class="text-base-content/70 text-sm whitespace-nowrap" aria-hidden="true">{{ siteHost }}{{ pathPrefix }}</span>
              <input
                id="slug"
                v-model="form.slug"
                type="text"
                class="grow min-w-0"
                autocomplete="off"
                pattern="[a-z0-9\-]*"
                aria-describedby="slug-help"
              />
            </div>
            <p id="slug-help" class="text-sm text-base-content/70 mt-1">
              Minuscules, chiffres et tirets. Renommer un contenu publié crée une redirection depuis l'ancienne adresse.
            </p>
          </div>
          <div v-if="isPost" class="flex flex-col gap-1">
            <label for="excerpt" :class="LABEL"
              >Chapeau <span :class="LABEL_NOTE">(résumé affiché dans les listes, et description par défaut)</span></label
            >
            <textarea id="excerpt" v-model="form.excerpt" rows="2" class="textarea textarea-bordered w-full"></textarea>
          </div>
          <div class="flex flex-col gap-1">
            <span id="body_md_label" :class="LABEL"
              >Contenu
              <span :class="LABEL_NOTE"
                >(Markdown, HTML simple accepté ; le titre ci-dessus est déjà le titre principal, commencez les sous-titres
                à ##)</span
              ></span
            >
            <MarkdownEditor v-model="form.bodyMd" label-id="body_md_label" min-height="360px" />
          </div>
        </div>
      </div>

      <div class="flex flex-col gap-4">
        <div data-tour="site-content-publication" class="card bg-base-100">
          <div class="card-body space-y-3">
            <h2 class="card-title text-lg">Publication</h2>
            <div class="flex flex-col gap-1">
              <label for="status" :class="LABEL">Statut</label>
              <select
                id="status"
                v-model="form.status"
                class="select select-bordered w-full"
                :disabled="!canPublish"
                :aria-describedby="canPublish ? undefined : 'status-help'"
              >
                <option v-for="status in STATUSES" :key="status" :value="status">{{ STATUS_LABELS[status] }}</option>
              </select>
              <p v-if="!canPublish" id="status-help" class="text-sm text-base-content/70 mt-1">
                La publication est réservée aux personnes ayant le droit « Publier le contenu du site ».
              </p>
            </div>
            <template v-if="isPost">
              <div class="flex flex-col gap-1">
                <label for="published_at" :class="LABEL"
                  >Date de publication <span :class="LABEL_NOTE">(heure de Paris ; une date future programme la publication)</span></label
                >
                <input id="published_at" v-model="form.publishedAt" type="datetime-local" class="input input-bordered w-full" />
              </div>
              <MediaPicker id="cover_media_id" v-model="form.coverMediaId" label="Image de couverture" />
              <PostAnnouncement
                v-model:announce="form.announce"
                v-model:channel-id="form.announceChannelId"
                :announced-at="announcedAt"
              />
            </template>
            <template v-else>
              <div class="flex flex-col gap-1">
                <label for="parent_id" :class="LABEL"
                  >Page parente <span :class="LABEL_NOTE">(son slug précède celui de la page dans l'adresse)</span></label
                >
                <p v-if="asPage?.has_children" id="parent_id" class="text-sm">
                  Aucune : cette page a des sous-pages, elle reste au premier niveau.
                </p>
                <select
                  v-else
                  id="parent_id"
                  v-model="form.parentId"
                  class="select select-bordered w-full"
                  aria-describedby="parent-help"
                >
                  <option :value="null">Aucune (premier niveau)</option>
                  <option v-for="parent in page.data.value.parents" :key="parent.id" :value="parent.id">
                    {{ parent.title }} (/{{ parent.slug }}/)
                  </option>
                </select>
                <p v-if="!asPage?.has_children" id="parent-help" class="text-sm text-base-content/70 mt-1">
                  Un seul niveau : par exemple « Jeux » regroupe /jeux/dnd/, /jeux/cthulhu/… et les affiche en sous-menu.
                </p>
              </div>
              <label class="flex items-center gap-2 cursor-pointer">
                <input v-model="form.showInMenu" type="checkbox" class="checkbox checkbox-sm" />
                <span class="text-sm"
                  >Afficher dans le menu du site
                  <span class="text-base-content/70">(dans le sous-menu de sa page parente)</span></span
                >
              </label>
              <div class="grid grid-cols-3 gap-2">
                <div class="flex flex-col gap-1 col-span-2">
                  <label for="menu_label" :class="LABEL">Libellé du menu <span :class="LABEL_NOTE">(optionnel)</span></label>
                  <input id="menu_label" v-model="form.menuLabel" type="text" class="input input-bordered w-full" autocomplete="off" />
                </div>
                <div class="flex flex-col gap-1">
                  <label for="position" :class="LABEL">Position</label>
                  <input id="position" v-model.number="form.position" type="number" step="1" class="input input-bordered w-full" />
                </div>
              </div>
            </template>
            <div class="flex justify-end gap-2 pt-2">
              <RouterLink :to="list" class="btn btn-ghost">Annuler</RouterLink>
              <button data-tour="site-content-save" type="submit" class="btn btn-primary" :disabled="busy || locked">Enregistrer</button>
            </div>
          </div>
        </div>

        <div data-tour="site-content-seo" class="card bg-base-100">
          <div class="card-body space-y-3">
            <h2 class="card-title text-lg">Référencement</h2>
            <div class="flex flex-col gap-1">
              <label for="focus_keyphrase" :class="LABEL">Expression clé principale</label>
              <input
                id="focus_keyphrase"
                v-model="form.focusKeyphrase"
                type="text"
                class="input input-bordered w-full"
                autocomplete="off"
                placeholder="ex. jeu de rôle Paris"
              />
            </div>
            <div class="flex flex-col gap-1">
              <label for="seo_title" :class="LABEL">Titre SEO <span :class="LABEL_NOTE">(par défaut : le titre)</span></label>
              <input
                id="seo_title"
                v-model="form.seoTitle"
                type="text"
                class="input input-bordered w-full"
                autocomplete="off"
                aria-describedby="seo_title_count"
              />
              <p id="seo_title_count" class="text-sm mt-1" :class="seoTitleCount.over ? 'text-error-accent' : 'text-base-content/70'">
                {{ seoTitleCount.text }}
              </p>
            </div>
            <div class="flex flex-col gap-1">
              <label for="meta_description" :class="LABEL"
                >Méta-description <span :class="LABEL_NOTE">(par défaut : {{ isPost ? "le chapeau" : "aucune" }})</span></label
              >
              <textarea
                id="meta_description"
                v-model="form.metaDescription"
                rows="3"
                class="textarea textarea-bordered w-full"
                aria-describedby="meta_description_count"
              ></textarea>
              <p id="meta_description_count" class="text-sm mt-1" :class="metaCount.over ? 'text-error-accent' : 'text-base-content/70'">
                {{ metaCount.text }}
              </p>
            </div>
            <MediaPicker
              id="og_image_media_id"
              v-model="form.ogImageMediaId"
              label="Image de partage"
              :help="isPost ? 'réseaux sociaux ; par défaut : la couverture' : 'réseaux sociaux'"
            />
            <label class="flex items-center gap-2 cursor-pointer">
              <input v-model="form.noindex" type="checkbox" class="checkbox checkbox-sm" />
              <span class="text-sm">Demander aux moteurs de recherche de ne pas indexer</span>
            </label>

            <section data-tour="site-content-serp" aria-labelledby="serp-heading" class="rounded-box border border-base-300 p-3 bg-white text-[#202124]">
              <h3 id="serp-heading" class="text-xs font-semibold text-[#4d5156] mb-1">Aperçu dans Google</h3>
              <p class="text-xs text-[#4d5156] truncate">{{ serp.url }}</p>
              <p class="text-lg leading-snug text-[#1a0dab] line-clamp-1">{{ serp.title }}</p>
              <p class="text-sm text-[#4d5156] line-clamp-2">{{ serp.description }}</p>
            </section>

            <section data-tour="site-content-analysis" aria-labelledby="seo-analysis-heading">
              <h3 id="seo-analysis-heading" class="font-semibold mb-1">Analyse SEO en direct</h3>
              <p aria-live="polite" class="badge gap-1" :class="level.badge">
                <i class="ph" :class="level.icon" aria-hidden="true"></i> Score SEO : {{ score }}/100 ({{
                  level.said
                }})
              </p>
              <ul class="mt-2 space-y-1 text-sm">
                <li v-for="(check, index) in checks" :key="index" class="flex gap-2 items-start">
                  <i class="ph mt-0.5" :class="[CHECK_STYLE[check.status].icon, CHECK_STYLE[check.status].color]" aria-hidden="true"></i>
                  <span><span class="sr-only">{{ CHECK_STYLE[check.status].said }} : </span>{{ check.message }}</span>
                </li>
              </ul>
              <p class="text-xs text-base-content/70 mt-2">
                Indicatif : calculé dans votre navigateur, sans service externe, et comparé aux autres pages et
                actualités du site.
              </p>
            </section>

            <PageSpeedAudit v-if="content?.public_url" :key="content.public_url" :url="content.public_url" />
          </div>
        </div>
      </div>
    </form>
  </template>
</template>
