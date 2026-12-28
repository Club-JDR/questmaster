<script setup lang="ts">
/**
 * The public site's pages (`/admin/site/pages/`, `site.edit`), parents
 * followed by their sub-pages, searched (text, status, menu, SEO score) and
 * paginated by the API. Deleting
 * needs `site.publish`, and a page with sub-pages cannot be deleted.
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
import { boundsParams, compactQuery, flagParam, pickedOf, useAdminSearch, yesNoField } from "../../admin/search";
import { canOpen } from "../../admin/sections";
import { SEO_FIELD, SEO_QUICK, STATUS_FIELD, STATUS_LABELS, type SitePage } from "../../admin/site";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import SeoBadge from "../../components/admin/SeoBadge.vue";
import { SITE_PAGES_TOUR } from "../../tours";

const { session } = useSession();
const canPublish = computed(() => canOpen(session.user as Schemas["User"] | null, "site.publish"));

// ── Search: title or slug, `statut:`, `menu:` and `seo:` ──
const SCHEMA: SearchSchema = {
  text: "le titre et le slug",
  fields: [STATUS_FIELD, yesNoField("menu", "Affichée dans le menu du site", ["navigation"]), SEO_FIELD],
};
const QUICK = [
  { label: "Brouillons", query: "statut:brouillon" },
  { label: "Dans le menu", query: "menu:oui" },
  ...SEO_QUICK,
];
const { page, parsed } = useAdminSearch(() => SCHEMA);
const query = computed(() => ({
  page: page.value,
  per_page: ADMIN_PAGE_SIZE,
  search: parsed.value.text || undefined,
  status: pickedOf(parsed.value, "statut"),
  in_menu: flagParam(parsed.value, "menu"),
  ...boundsParams(parsed.value, "seo", ["min_seo", "max_seo"]),
}));
const pages = useResource(() => apiGet("/site/pages/", {}, compactQuery(query.value)));
watch(() => JSON.stringify(query.value), () => void pages.load());

const outcome = ref<ActionStatus | null>(null);
const deletion = useDeletion(
  (row: SitePage) => apiSend("delete", "/site/pages/{pageId}/", { pageId: row.id }),
  pages.refresh,
  { done: "Page supprimée." },
);
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});

function updated(row: SitePage): string {
  return row.updated_at ? toParisInput(fromNaiveUtc(row.updated_at)).replace("T", " ") : "—";
}
</script>

<template>
  <PageTour :steps="SITE_PAGES_TOUR" :ready="!!pages.data.value" />
  <AdminPageHeader title="Pages du site" icon="ph-file-text">
    <RouterLink data-tour="site-pages-redirects" to="/admin/site/redirects/" class="btn btn-ghost btn-sm gap-1">
      <i class="ph ph-arrow-bend-up-right" aria-hidden="true"></i> Redirections
    </RouterLink>
    <RouterLink data-tour="site-pages-new" to="/admin/site/pages/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle page
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar data-tour="site-pages-search" placeholder="Titre, slug… ou statut:brouillon menu:oui seo:<50" :schema="SCHEMA" :quick="QUICK" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="pages.state.value" :retry="pages.load" :skeleton="pages.data.value ? undefined : 'table'" loading="Chargement des pages…" failed="Impossible de charger les pages." />
  <template v-if="pages.data.value">
    <div data-tour="site-pages-list" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Titre</th>
            <th scope="col">Adresse</th>
            <th scope="col">Statut</th>
            <th scope="col">Menu</th>
            <th scope="col">SEO</th>
            <th scope="col">Modifiée</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in pages.data.value.items" :key="row.id">
            <td>
              <template v-if="row.parent_id"
                ><span class="text-base-content/70 ml-4" aria-hidden="true">└ </span
                ><span class="sr-only">Sous-page : </span></template
              ><RouterLink :to="`/admin/site/pages/${row.id}/edit`" class="link link-hover font-semibold">{{
                row.title
              }}</RouterLink>
            </td>
            <td class="text-xs">{{ row.path }}</td>
            <td>
              <span class="badge badge-sm" :class="row.status === 'published' ? 'badge-success' : 'badge-ghost'">{{
                STATUS_LABELS[row.status]
              }}</span>
            </td>
            <td class="text-xs">
              <template v-if="row.show_in_menu">{{ row.position }} · {{ row.menu_label || row.title }}</template>
              <template v-else>—</template>
            </td>
            <td><SeoBadge :score="row.seo_score" :checked-at="row.seo_checked_at" /></td>
            <td class="text-xs whitespace-nowrap">
              {{ updated(row) }}<template v-if="row.updated_by"><br />{{ row.updated_by.name }}</template>
            </td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/site/pages/${row.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${row.title}`"
                :title="`Éditer ${row.title}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton
                v-if="canPublish && !row.has_children"
                :name="row.title"
                :busy="deletion.busy.value"
                @confirm="deletion.run(row)"
              />
            </td>
          </tr>
          <tr v-if="!pages.data.value.items.length">
            <td colspan="7"><EmptyState text="Aucune page." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="pages.data.value.page"
      :pages="pages.data.value.pages"
      :total="pages.data.value.total"
      label="Pages de la liste des pages"
    />
  </template>
</template>
