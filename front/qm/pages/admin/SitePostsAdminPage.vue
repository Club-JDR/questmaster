<script setup lang="ts">
/**
 * The public site's news articles (`/admin/site/posts/`, `site.edit`), most
 * recently published first (drafts last), searched (text, status, author,
 * SEO score) and paginated by the API.
 * Deleting needs `site.publish`.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { fromNaiveUtc, toParisInput } from "@shared/format";
import type { SearchSchema } from "@shared/search/query";

import { ADMIN_PAGE_SIZE, useDeletion, type ActionStatus } from "../../admin/lists";
import { boundsParams, compactQuery, pickedOf, useAdminSearch, valueParam } from "../../admin/search";
import { canOpen } from "../../admin/sections";
import { SEO_FIELD, SEO_QUICK, STATUS_FIELD, STATUS_LABELS, type SitePost } from "../../admin/site";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import SeoBadge from "../../components/admin/SeoBadge.vue";
import { SITE_POSTS_TOUR } from "../../tours";

const { session } = useSession();
const canPublish = computed(() => canOpen(session.user as Schemas["User"] | null, "site.publish"));

// ── Search: title or slug, `statut:`, `auteur:` and `seo:` ──
const SCHEMA: SearchSchema = {
  text: "le titre et le slug",
  fields: [
    STATUS_FIELD,
    { key: "auteur", aliases: ["autrice", "par", "author"], description: "L'auteur·rice (une partie du nom suffit)", kind: "text" },
    SEO_FIELD,
  ],
};
const QUICK = [{ label: "Brouillons", query: "statut:brouillon" }, ...SEO_QUICK];
const { page, parsed } = useAdminSearch(() => SCHEMA);
const query = computed(() => ({
  page: page.value,
  per_page: ADMIN_PAGE_SIZE,
  search: parsed.value.text || undefined,
  status: pickedOf(parsed.value, "statut"),
  author: valueParam(parsed.value, "auteur"),
  ...boundsParams(parsed.value, "seo", ["min_seo", "max_seo"]),
}));
const posts = useResource(() => apiGet("/site/posts/", {}, compactQuery(query.value)));
watch(() => JSON.stringify(query.value), () => void posts.load());

const outcome = ref<ActionStatus | null>(null);
const deletion = useDeletion(
  (row: SitePost) => apiSend("delete", "/site/posts/{postId}/", { postId: row.id }),
  posts.refresh,
  { done: "Actualité supprimée." },
);
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});
</script>

<template>
  <PageTour :steps="SITE_POSTS_TOUR" :ready="!!posts.data.value" />
  <AdminPageHeader title="Actualités du site" icon="ph-newspaper">
    <RouterLink data-tour="site-posts-redirects" to="/admin/site/redirects/" class="btn btn-ghost btn-sm gap-1">
      <i class="ph ph-arrow-bend-up-right" aria-hidden="true"></i> Redirections
    </RouterLink>
    <RouterLink data-tour="site-posts-templates" to="/admin/site/templates/" class="btn btn-ghost btn-sm gap-1">
      <i class="ph ph-stack" aria-hidden="true"></i> Modèles
    </RouterLink>
    <RouterLink data-tour="site-posts-new" to="/admin/site/posts/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle actualité
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar data-tour="site-posts-search" placeholder="Titre, slug… ou auteur:… seo:<50" :schema="SCHEMA" :quick="QUICK" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="posts.state.value" :retry="posts.load" :skeleton="posts.data.value ? undefined : 'table'" loading="Chargement des actualités…" failed="Impossible de charger les actualités." />
  <template v-if="posts.data.value">
    <div data-tour="site-posts-list" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Titre</th>
            <th scope="col">Statut</th>
            <th scope="col">Publication</th>
            <th scope="col">Auteur·rice</th>
            <th scope="col">SEO</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in posts.data.value.items" :key="row.id">
            <td>
              <RouterLink :to="`/admin/site/posts/${row.id}/edit`" class="link link-hover font-semibold">{{
                row.title
              }}</RouterLink>
              <div class="text-xs text-base-content/70">{{ row.path }}</div>
            </td>
            <td>
              <span class="badge badge-sm" :class="row.status === 'published' ? 'badge-success' : 'badge-ghost'">{{
                STATUS_LABELS[row.status]
              }}</span>
            </td>
            <td class="text-xs whitespace-nowrap">
              {{ row.published_at ? toParisInput(fromNaiveUtc(row.published_at)).replace("T", " ") : "—" }}
            </td>
            <td class="text-xs">{{ row.author?.name ?? "—" }}</td>
            <td><SeoBadge :score="row.seo_score" :checked-at="row.seo_checked_at" /></td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/site/posts/${row.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${row.title}`"
                :title="`Éditer ${row.title}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton v-if="canPublish" :name="row.title" :busy="deletion.busy.value" @confirm="deletion.run(row)" />
            </td>
          </tr>
          <tr v-if="!posts.data.value.items.length">
            <td colspan="6"><EmptyState text="Aucune actualité." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="posts.data.value.page"
      :pages="posts.data.value.pages"
      :total="posts.data.value.total"
      label="Pages des actualités"
    />
  </template>
</template>
