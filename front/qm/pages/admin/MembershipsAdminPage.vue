<script setup lang="ts">
/**
 * The memberships (`/admin/memberships/`, `membership.view`): each season's tier
 * (opened, priced, described and closed with `membership.manage`; the bot creates
 * its « Adhérent·es <season> » role), then a season's members by last name, which
 * `membership.manage` corrects or adds by hand (paid outside HelloAsso). Its
 * guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiDownload, apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { formatDate } from "@shared/format";

import { ADMIN_PAGE_SIZE, adminError, useListQuery, type ActionStatus } from "../../admin/lists";
import { canOpen } from "../../admin/sections";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import MembershipMemberDialog from "../../components/admin/MembershipMemberDialog.vue";
import JoinSteps from "../../components/membership/JoinSteps.vue";
import {
  PAYMENT_METHOD_LABELS,
  STATUS_LABELS,
  formatPrice,
  parsePrice,
  priceInput,
  type OwnMembership,
} from "../../membership";
import { MEMBERSHIPS_TOUR } from "../../tours";

type Status = OwnMembership["status"];

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const TIER_ERRORS: Record<string, string> = {
  season: "L'année de la saison est invalide.",
  price_cents: "Le prix doit être positif.",
  label: "Cette saison a déjà cette formule, ou son nom est vide.",
  description: "Le texte est trop long (5 000 caractères au plus).",
  site_text: "Le texte du site est trop long (5 000 caractères au plus).",
  rules_url: "Le lien du règlement doit être une adresse https complète.",
};

const route = useRoute();
const router = useRouter();
const { session } = useSession();
const manager = computed(() => canOpen(session.user as Schemas["User"] | null, "membership.manage"));
const { page } = useListQuery();

const tiers = useResource(() => apiGet("/membership-tiers/"));
const thisYear = new Date().getFullYear();
const season = computed(() => {
  const asked = Number(route.query.saison);
  return Number.isInteger(asked) && asked > 2000 ? asked : thisYear;
});
const status = computed(() => (typeof route.query.statut === "string" ? (route.query.statut as Status) : ""));
const seasons = computed(() => [...new Set([thisYear, ...(tiers.data.value ?? []).map((tier) => tier.season)])].sort((a, b) => b - a));

const memberships = useResource(() =>
  apiGet("/memberships/", {}, {
    season: season.value,
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
    ...(status.value ? { status: status.value } : {}),
  }),
);
watch([season, status, page], () => void memberships.load());

function filter(next: { saison?: number; statut?: string }): void {
  const query = { saison: String(next.saison ?? season.value), ...((next.statut ?? status.value) ? { statut: next.statut ?? status.value } : {}) };
  void router.push({ query });
}

const outcome = ref<ActionStatus | null>(null);
const { busy, run } = useAction();
const newTier = ref<{
  season: number;
  price: string;
  label?: string;
  description?: string | null;
  site_text?: string;
  rules_url?: string | null;
  from?: number;
}>({
  season: thisYear + 1,
  price: "",
});

/** Prefill the creation form from a past campaign: next season, same name, price and text. */
async function duplicate(tier: Schemas["MembershipTier"]): Promise<void> {
  const taken = new Set((tiers.data.value ?? []).filter((other) => other.label === tier.label).map((other) => other.season));
  let next = tier.season + 1;
  while (taken.has(next)) next += 1;
  newTier.value = {
    season: next,
    price: priceInput(tier.price_cents),
    label: tier.label,
    description: tier.description,
    site_text: tier.site_text,
    rules_url: tier.rules_url,
    from: tier.season,
  };
  await nextTick();
  document.getElementById("tier_season")?.focus();
}

function resetNewTier(): void {
  newTier.value = { season: thisYear + 1, price: "" };
}

async function createTier(): Promise<void> {
  const price_cents = parsePrice(newTier.value.price);
  if (price_cents === null) {
    outcome.value = { ok: false, message: "Indiquez un prix en euros, par exemple 15 ou 15,50." };
    return;
  }
  await run(
    async () => {
      const { season: newSeason, label, description, site_text, rules_url } = newTier.value;
      await apiSend("post", "/membership-tiers/", {}, {
        season: newSeason,
        price_cents,
        ...(label ? { label } : {}),
        ...(description ? { description } : {}),
        ...(site_text ? { site_text } : {}),
        ...(rules_url ? { rules_url } : {}),
      });
      outcome.value = { ok: true, message: `Adhésions ${newSeason} ouvertes. Le rôle Discord est en cours de création.` };
      resetNewTier();
      await tiers.load();
    },
    (failure) => {
      outcome.value = { ok: false, message: adminError(failure, TIER_ERRORS, "La formule n'a pas pu être créée.") };
    },
  );
}

async function toggle(tier: Schemas["MembershipTier"]): Promise<void> {
  await run(
    async () => {
      await apiSend("patch", "/membership-tiers/{tierId}/", { tierId: tier.id }, { is_active: !tier.is_active });
      outcome.value = { ok: true, message: tier.is_active ? `Adhésions ${tier.season} fermées.` : `Adhésions ${tier.season} ouvertes.` };
      await tiers.load();
    },
    (failure) => {
      outcome.value = { ok: false, message: adminError(failure, TIER_ERRORS, "La formule n'a pas pu être modifiée.") };
    },
  );
}

/** The tier whose texts ("what it gives", the public site's) and rules link are being edited. */
const editing = ref<{ id: number; season: number; text: string; siteText: string; rulesUrl: string } | null>(null);
async function edit(tier: Schemas["MembershipTier"]): Promise<void> {
  editing.value = {
    id: tier.id,
    season: tier.season,
    text: tier.description ?? "",
    siteText: tier.site_text,
    rulesUrl: tier.rules_url ?? "",
  };
  await nextTick();
  document.getElementById("tier_description")?.focus();
}

async function saveDescription(): Promise<void> {
  const target = editing.value;
  if (!target) return;
  await run(
    async () => {
      await apiSend("patch", "/membership-tiers/{tierId}/", { tierId: target.id }, {
        description: target.text,
        site_text: target.siteText,
        rules_url: target.rulesUrl.trim(),
      });
      outcome.value = { ok: true, message: `Textes et lien des adhésions ${target.season} enregistrés.` };
      editing.value = null;
      await tiers.load();
    },
    (failure) => {
      outcome.value = { ok: false, message: adminError(failure, TIER_ERRORS, "Le texte n'a pas pu être enregistré.") };
    },
  );
}

/** Download the season's memberships (the status filter applied) as a CSV file. */
async function exportCsv(): Promise<void> {
  await run(
    async () => {
      const query = { season: season.value, ...(status.value ? { status: status.value } : {}) };
      const { blob, filename } = await apiDownload("/memberships/export/", query);
      const url = URL.createObjectURL(blob);
      const link = Object.assign(document.createElement("a"), { href: url, download: filename ?? `adherents-${season.value}.csv` });
      link.click();
      URL.revokeObjectURL(url);
      outcome.value = { ok: true, message: `Export des adhésions ${season.value} téléchargé.` };
    },
    (failure) => {
      outcome.value = { ok: false, message: adminError(failure, {}, "L'export n'a pas pu être téléchargé.") };
    },
  );
}

/** The tier shown as members see it on « Adhérer » (the donation cap comes from their overview). */
const previewed = ref<Schemas["MembershipTier"] | null>(null);
const previewOpen = ref(false);
const donationMaxCents = ref<number | null>(null);
async function preview(tier: Schemas["MembershipTier"]): Promise<void> {
  await run(
    async () => {
      donationMaxCents.value ??= (await apiGet("/memberships/me/", {})).donation_max_cents;
      previewed.value = tier;
      previewOpen.value = true;
    },
    (failure) => {
      outcome.value = { ok: false, message: adminError(failure, {}, "L'aperçu n'a pas pu être chargé.") };
    },
  );
}

/** The membership being corrected, or null to add one (dialog open either way). */
const member = ref<Schemas["AdminMembership"] | null>(null);
const memberOpen = ref(false);
const tierSeasons = computed(() => [...new Set((tiers.data.value ?? []).map((tier) => tier.season))]);
function openMember(membership: Schemas["AdminMembership"] | null): void {
  member.value = membership;
  memberOpen.value = true;
}

async function memberSaved(message: string): Promise<void> {
  outcome.value = { ok: true, message };
  await memberships.load();
}

function shortDate(iso: string | null): string {
  return iso ? formatDate(iso, "numeric") : "—";
}
</script>

<template>
  <PageTour :steps="MEMBERSHIPS_TOUR" :ready="!!tiers.data.value && !!memberships.data.value" />
  <AdminPageHeader title="Adhésions" icon="ph-hand-heart" />
  <AdminActionStatus :status="outcome" />

  <section class="card bg-base-100 mb-6" aria-labelledby="tiers-heading">
    <div class="card-body space-y-3">
      <h2 id="tiers-heading" class="font-semibold text-base">Formules par saison</h2>
      <LoadStatus :state="tiers.state.value" :retry="tiers.load" :skeleton="tiers.data.value ? undefined : 'table'" failed="Impossible de charger les formules." />
      <div v-if="tiers.data.value" data-tour="membership-tiers" class="overflow-x-auto">
        <table class="table">
          <thead>
            <tr>
              <th scope="col">Saison</th>
              <th scope="col">Formule</th>
              <th scope="col">Prix</th>
              <th scope="col">Rôle Discord</th>
              <th scope="col">État</th>
              <th scope="col" class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="tier in tiers.data.value" :key="tier.id">
              <td>{{ tier.season }}</td>
              <td>{{ tier.label }}</td>
              <td>{{ formatPrice(tier.price_cents) }}</td>
              <td>{{ tier.has_discord_role ? `Adhérent·es ${tier.season}` : "En cours de création" }}</td>
              <td>
                <span class="badge badge-sm" :class="tier.is_active ? 'badge-success' : 'badge-ghost'">
                  {{ tier.is_active ? "Ouverte" : "Fermée" }}
                </span>
              </td>
              <td class="text-right whitespace-nowrap">
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Aperçu des adhésions ${tier.season}`"
                  :title="`Aperçu des adhésions ${tier.season}`"
                  :disabled="busy"
                  @click="preview(tier)"
                >
                  <i class="ph ph-eye" aria-hidden="true"></i>
                </button>
                <template v-if="manager">
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Modifier les textes et le lien des adhésions ${tier.season}`"
                  :title="`Modifier les textes et le lien des adhésions ${tier.season}`"
                  :disabled="busy"
                  @click="edit(tier)"
                >
                  <i class="ph ph-pencil-simple" aria-hidden="true"></i>
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Dupliquer les adhésions ${tier.season}`"
                  :title="`Dupliquer les adhésions ${tier.season}`"
                  :disabled="busy"
                  @click="duplicate(tier)"
                >
                  <i class="ph ph-copy" aria-hidden="true"></i>
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`${tier.is_active ? 'Fermer' : 'Ouvrir'} les adhésions ${tier.season}`"
                  :title="`${tier.is_active ? 'Fermer' : 'Ouvrir'} les adhésions ${tier.season}`"
                  :disabled="busy"
                  @click="toggle(tier)"
                >
                  <i class="ph" :class="tier.is_active ? 'ph-lock' : 'ph-lock-open'" aria-hidden="true"></i>
                </button>
                </template>
              </td>
            </tr>
            <tr v-if="!tiers.data.value.length">
              <td colspan="6" class="text-center text-base-content/70 py-6">Aucune formule.</td>
            </tr>
          </tbody>
        </table>
      </div>
      <form v-if="manager && editing" class="space-y-2" @submit.prevent="saveDescription">
        <label for="tier_description" :class="LABEL">Ce que donne l'adhésion {{ editing.season }}</label>
        <textarea
          id="tier_description"
          v-model="editing.text"
          rows="8"
          maxlength="5000"
          class="textarea textarea-bordered w-full font-mono text-sm"
          aria-describedby="tier_description_help"
        ></textarea>
        <p id="tier_description_help" class="text-xs text-base-content/70">
          Markdown (listes, gras, liens) : la première étape de la page « Adhérer » le montre, avant le prix et
          la date de fin. Par exemple le vote à l'assemblée générale, les offres des partenaires.
        </p>
        <label for="tier_site_text" :class="LABEL">Texte du site vitrine (bloc « Adhérez au Club JDR » de l'accueil)</label>
        <textarea
          id="tier_site_text"
          v-model="editing.siteText"
          rows="8"
          maxlength="5000"
          class="textarea textarea-bordered w-full font-mono text-sm"
          aria-describedby="tier_site_text_help"
        ></textarea>
        <p id="tier_site_text_help" class="text-xs text-base-content/70">
          Markdown, affiché sous le titre tant que la saison est ouverte. <code>{saison}</code> et <code>{prix}</code>
          y sont remplacés par l'année et le prix. Vide : le texte par défaut revient.
        </p>
        <label for="tier_rules_url" :class="LABEL">Lien du règlement intérieur (post Discord)</label>
        <input
          id="tier_rules_url"
          v-model="editing.rulesUrl"
          type="url"
          pattern="https://.+"
          maxlength="500"
          class="input input-bordered w-full"
          placeholder="https://discord.com/channels/…"
          aria-describedby="tier_rules_url_help"
        />
        <p id="tier_rules_url_help" class="text-xs text-base-content/70">
          Le membre coche qu'il l'accepte avant de payer. Vide : la case reste, sans lien.
        </p>
        <div class="flex justify-end gap-2">
          <button type="button" class="btn btn-ghost" @click="editing = null">Annuler</button>
          <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
        </div>
      </form>
      <form v-if="manager" data-tour="membership-open" class="flex flex-wrap items-end gap-3" @submit.prevent="createTier">
        <div class="flex flex-col gap-1">
          <label for="tier_season" :class="LABEL">Saison</label>
          <input id="tier_season" v-model.number="newTier.season" type="number" min="2000" max="2100" class="input input-bordered w-28 font-mono" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="tier_price" :class="LABEL">Prix (€)</label>
          <input id="tier_price" v-model="newTier.price" type="text" inputmode="decimal" class="input input-bordered w-28 font-mono" required />
        </div>
        <button type="submit" class="btn btn-primary gap-1" :disabled="busy">
          <i class="ph ph-plus" aria-hidden="true"></i> Ouvrir la saison
        </button>
        <p v-if="newTier.from" class="basis-full text-sm text-base-content/70">
          Copie des adhésions {{ newTier.from }} : nom « {{ newTier.label }} »{{ newTier.description ? ", texte" : "" }}{{ newTier.site_text ? ", texte du site" : "" }}{{ newTier.rules_url ? ", lien du règlement" : "" }},
          à modifier ensuite avec le crayon.
          <button type="button" class="link" @click="resetNewTier">Ne pas copier</button>
        </p>
      </form>
    </div>
  </section>

  <ModalDialog
    v-if="previewed && donationMaxCents !== null"
    v-model:open="previewOpen"
    :title="`Aperçu des adhésions ${previewed.season}`"
    icon="ph-eye"
    wide
  >
    <p class="text-sm text-base-content/70 mb-3">
      La page « Adhérer » telle qu'un membre la voit{{ previewed.is_active ? "" : " une fois la saison ouverte" }}.
      Le paiement n'est pas lancé.
    </p>
    <JoinSteps
      :key="previewed.id"
      :season="previewed.season"
      :tier="previewed"
      :donation-max-cents="donationMaxCents"
      :previous="null"
      preview
    />
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="previewOpen = false">Fermer l'aperçu</button>
    </div>
  </ModalDialog>

  <section aria-labelledby="members-heading">
    <h2 id="members-heading" class="font-semibold text-base mb-2">Adhérent·es</h2>
    <div class="flex flex-wrap gap-3 mb-3">
      <div data-tour="membership-filters" class="flex flex-wrap gap-3">
      <div class="flex flex-col gap-1">
        <label for="filter_season" :class="LABEL">Saison</label>
        <select id="filter_season" class="select select-bordered" :value="season" @change="filter({ saison: Number(($event.target as HTMLSelectElement).value) })">
          <option v-for="year in seasons" :key="year" :value="year">{{ year }}</option>
        </select>
      </div>
      <div class="flex flex-col gap-1">
        <label for="filter_status" :class="LABEL">Statut</label>
        <select id="filter_status" class="select select-bordered" :value="status" @change="filter({ statut: ($event.target as HTMLSelectElement).value })">
          <option value="">Tous</option>
          <option v-for="(label, key) in STATUS_LABELS" :key="key" :value="key">{{ label }}</option>
        </select>
      </div>
      </div>
      <button v-if="manager" type="button" data-tour="membership-add" class="btn btn-outline gap-1 self-end ml-auto" :disabled="!tierSeasons.length" @click="openMember(null)">
        <i class="ph ph-user-plus" aria-hidden="true"></i> Ajouter un·e adhérent·e
      </button>
      <button type="button" data-tour="membership-export" class="btn btn-outline gap-1 self-end" :class="{ 'ml-auto': !manager }" :disabled="busy" @click="exportCsv">
        <i class="ph ph-download-simple" aria-hidden="true"></i> Exporter en CSV
      </button>
    </div>
    <LoadStatus :state="memberships.state.value" :retry="memberships.load" :skeleton="memberships.data.value ? undefined : 'table'" failed="Impossible de charger les adhésions." />
    <template v-if="memberships.data.value">
      <div data-tour="membership-members" class="card bg-base-100 overflow-x-auto">
        <table class="table table-zebra">
          <thead>
            <tr>
              <th scope="col">Nom</th>
              <th scope="col">Prénom</th>
              <th scope="col">E-mail</th>
              <th scope="col">Discord</th>
              <th scope="col">Statut</th>
              <th scope="col">Payée le</th>
              <th scope="col">Paiement</th>
              <th v-if="manager" scope="col" class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="membership in memberships.data.value.items" :key="membership.id">
              <td>{{ membership.last_name }}</td>
              <td>{{ membership.first_name }}</td>
              <td>{{ membership.email }}</td>
              <td>{{ membership.user?.name ?? "—" }}</td>
              <td>{{ STATUS_LABELS[membership.status] }}</td>
              <td>{{ shortDate(membership.activated_at) }}</td>
              <td>{{ membership.payment_method ? PAYMENT_METHOD_LABELS[membership.payment_method] : "—" }}</td>
              <td v-if="manager" class="text-right">
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Modifier l'adhésion de ${membership.first_name} ${membership.last_name}`"
                  :title="`Modifier l'adhésion de ${membership.first_name} ${membership.last_name}`"
                  @click="openMember(membership)"
                >
                  <i class="ph ph-pencil-simple" aria-hidden="true"></i>
                </button>
              </td>
            </tr>
            <tr v-if="!memberships.data.value.items.length">
              <td :colspan="manager ? 8 : 7" class="text-center text-base-content/70 py-6">Aucune adhésion.</td>
            </tr>
          </tbody>
        </table>
      </div>
      <AdminPager
        :page="memberships.data.value.page"
        :pages="memberships.data.value.pages"
        :total="memberships.data.value.total"
        label="Pages des adhésions"
      />
    </template>
  </section>

  <MembershipMemberDialog
    v-if="manager"
    v-model:open="memberOpen"
    :membership="member"
    :seasons="tierSeasons"
    :season="season"
    @saved="memberSaved"
  />
</template>
