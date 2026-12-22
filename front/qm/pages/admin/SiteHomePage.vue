<script setup lang="ts">
/**
 * The texts of the public site's home page (`/admin/site/home/`, `site.edit`
 * to read them, `site.publish` to change them: visitors see them at once).
 * An emptied field goes back to its default. « Aperçu » opens the site with
 * what is typed, nothing saved. The membership text belongs to
 * the season's tier (Adhésions); figures, games and news fill themselves.
 */
import { computed, nextTick, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { frontConfig } from "@shared/config";

import { adminError, type ActionStatus } from "../../admin/lists";
import { canOpen } from "../../admin/sections";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { SITE_HOME_TOUR } from "../../tours";
import { useUnsavedGuard } from "../../unsaved";

type Home = Schemas["SiteHome"];
type Field = keyof Home;
interface FieldSpec {
  name: Field;
  label: string;
  /** One line, several lines of Markdown, or an address. */
  kind: "title" | "text" | "url";
  hint?: string;
}

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-xs text-base-content/70";
const TITLE_MAX = 80;
const TEXT_MAX = 5000;

const PILLARS = [1, 2, 3] as const;
const SECTIONS: { id: string; title: string; fields: FieldSpec[] }[] = [
  {
    id: "hero",
    title: "Haut de page",
    fields: [
      { name: "hero_label", label: "Étiquette", kind: "title" },
      {
        name: "hero_title",
        label: "Titre",
        kind: "title",
        hint: "Le passage entre astérisques (*ensemble.*) s'affiche en doré.",
      },
      { name: "hero_text", label: "Introduction", kind: "text" },
    ],
  },
  {
    id: "club",
    title: "Le club",
    fields: [
      { name: "club_title", label: "Titre du bloc", kind: "title" },
      { name: "club_text", label: "Introduction du bloc", kind: "text" },
      ...PILLARS.flatMap((n): FieldSpec[] => [
        { name: `pillar_${n}_title`, label: `Colonne ${n} : titre`, kind: "title" },
        { name: `pillar_${n}_text`, label: `Colonne ${n} : texte`, kind: "text" },
      ]),
    ],
  },
  {
    id: "questmaster",
    title: "QuestMaster",
    fields: [
      { name: "questmaster_title", label: "Titre de l'encart", kind: "title" },
      { name: "questmaster_text", label: "Texte de l'encart", kind: "text" },
      { name: "signup_note", label: "Note sous les annonces ouvertes", kind: "text" },
    ],
  },
  {
    id: "association",
    title: "Association et dons",
    fields: [
      { name: "association_title", label: "Titre sur l'association", kind: "title" },
      { name: "association_text", label: "Texte sur l'association", kind: "text" },
      {
        name: "donation_url",
        label: "Lien de don",
        kind: "url",
        hint: "Adresse du formulaire de don HelloAsso, aussi dans le pied de page. Vide : « Faire un don » n'apparaît pas.",
      },
    ],
  },
];

function fieldError({ label, kind }: FieldSpec): string {
  if (kind === "url") return "Le lien de don doit être une adresse complète commençant par https://.";
  const max = kind === "title" ? TITLE_MAX : "5 000";
  return `« ${label} » est trop long (${max} caractères au plus).`;
}

const ERRORS: Record<string, string> = Object.fromEntries(
  SECTIONS.flatMap((section) => section.fields).map((field) => [field.name, fieldError(field)]),
);

const { session } = useSession();
const canPublish = computed(() => canOpen(session.user as Schemas["User"] | null, "site.publish"));
const siteUrl = `${frontConfig().siteUrl}/`;

const home = useResource(() => apiGet("/site/home/"));
const form = ref<Partial<Home>>({});
const { saved } = useUnsavedGuard(() => form.value);
watch(home.data, (loaded) => {
  if (!loaded) return;
  form.value = { ...loaded };
  saved();
});

const outcome = ref<ActionStatus | null>(null);
const { busy, run } = useAction();

async function save(): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      home.data.value = await apiSend("patch", "/site/home/", {}, form.value);
      outcome.value = { ok: true, message: "Page d'accueil mise à jour. Le site l'affiche dans quelques secondes." };
    },
    (error) => {
      outcome.value = { ok: false, message: adminError(error, ERRORS, "La page d'accueil n'a pas pu être enregistrée.") };
    },
  );
  await showOutcome();
}

/** The message is at the top of a long form, its buttons at the bottom. */
async function showOutcome(): Promise<void> {
  await nextTick();
  document.getElementById("home-outcome")?.scrollIntoView?.({ block: "center" });
}

async function preview(): Promise<void> {
  if (busy.value) return;
  // Opened by the click itself: after the API's answer, the browser would block it.
  const tab = window.open("", "_blank");
  if (tab) tab.opener = null;
  await run(
    async () => {
      outcome.value = null;
      const { preview_url } = await apiSend("post", "/site/home/preview/", {}, form.value);
      if (tab) tab.location.replace(preview_url);
      else outcome.value = { ok: false, message: "Le navigateur a bloqué l'aperçu : autorisez les nouveaux onglets pour QuestMaster." };
    },
    (error) => {
      tab?.close();
      outcome.value = { ok: false, message: adminError(error, ERRORS, "L'aperçu n'a pas pu être préparé.") };
    },
  );
  if (outcome.value) await showOutcome();
}
</script>

<template>
  <PageTour :steps="SITE_HOME_TOUR" :ready="!!home.data.value" />
  <AdminPageHeader title="Accueil du site" icon="ph-house" />
  <p class="text-sm text-base-content/70 mb-4 max-w-3xl">
    Les textes de la <a class="link" :href="siteUrl">page d'accueil du site</a>. Les textes longs sont en Markdown ; un
    champ vidé reprend son texte par défaut. Les chiffres, parties, sessions et actualités se remplissent tout seuls, et
    le texte « Adhérez au Club JDR » se modifie dans
    <RouterLink class="link" to="/admin/memberships/">Adhésions</RouterLink>.
  </p>
  <div id="home-outcome"><AdminActionStatus :status="outcome" /></div>
  <p v-if="!canPublish" class="alert alert-info text-sm mb-4">
    <i class="ph ph-lock-simple" aria-hidden="true"></i>
    <span>Modifier la page d'accueil est réservé aux personnes ayant le droit « Publier le contenu du site ».</span>
  </p>
  <LoadStatus :state="home.state.value" :retry="home.load" loading="Chargement de la page d'accueil…" failed="Impossible de charger la page d'accueil.">
    <template v-if="!home.data.value" #skeleton>
      <SkeletonForm wide footer="none" :fields="['input', 'input', 'textarea']" />
    </template>
  </LoadStatus>
  <form v-if="home.data.value" id="home-form" class="space-y-4" @submit.prevent="save">
    <section
      v-for="section in SECTIONS"
      :key="section.id"
      data-tour="site-home-section"
      class="card bg-base-100"
      :aria-labelledby="`home-${section.id}`"
    >
      <div class="card-body space-y-3">
        <h2 :id="`home-${section.id}`" class="font-semibold text-base">{{ section.title }}</h2>
        <div v-for="field in section.fields" :key="field.name" class="flex flex-col gap-1 max-w-3xl">
          <label :for="field.name" :class="LABEL">{{ field.label }}</label>
          <textarea
            v-if="field.kind === 'text'"
            :id="field.name"
            v-model="form[field.name]"
            rows="5"
            :maxlength="TEXT_MAX"
            class="textarea textarea-bordered w-full font-mono text-sm"
            :readonly="!canPublish"
            :aria-describedby="field.hint ? `${field.name}_help` : undefined"
          ></textarea>
          <input
            v-else
            :id="field.name"
            v-model="form[field.name]"
            :type="field.kind === 'url' ? 'url' : 'text'"
            :maxlength="field.kind === 'title' ? TITLE_MAX : undefined"
            class="input input-bordered w-full"
            autocomplete="off"
            :placeholder="field.kind === 'url' ? 'https://www.helloasso.com/associations/…' : undefined"
            :readonly="!canPublish"
            :aria-describedby="field.hint ? `${field.name}_help` : undefined"
          />
          <span v-if="field.hint" :id="`${field.name}_help`" :class="HINT">{{ field.hint }}</span>
        </div>
      </div>
    </section>
    <div data-tour="site-home-actions" v-if="canPublish" class="flex flex-wrap items-center justify-end gap-2">
      <span id="preview_help" :class="HINT">L'aperçu n'enregistre rien ; son lien est valable une heure.</span>
      <button type="button" class="btn gap-1" :disabled="busy" aria-describedby="preview_help" @click="preview">
        <i class="ph ph-eye" aria-hidden="true"></i> Aperçu <span class="sr-only">(nouvel onglet)</span>
      </button>
      <button type="submit" class="btn btn-primary" :disabled="busy">Enregistrer</button>
    </div>
  </form>
</template>
