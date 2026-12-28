<script setup lang="ts">
/**
 * The runtime settings (`/admin/settings/`, admins only): the operational
 * settings (page sizes, Discord permissions, profile sync), the cache panel,
 * and the environment overrides, fenced in red (a wrong value can break the
 * app; a blank field goes back to the environment's).
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { MAJORITY_LABELS } from "../../admin/decisions";
import { nameOf, optionsOf, type PickKind, useDiscordDirectory } from "../../admin/discordDirectory";
import { SEVERITIES, SEVERITY_LABELS } from "../../admin/infractions";
import { adminError, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DiscordDirectoryStatus from "../../components/admin/DiscordDirectoryStatus.vue";
import DiscordIdPicker from "../../components/admin/DiscordIdPicker.vue";
import { SETTINGS_TOUR } from "../../tours";
import { useUnsavedGuard } from "../../unsaved";

type Settings = Schemas["Settings"];
type Operational = Required<Schemas["OperationalSettings"]>;

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-xs text-base-content/70";
const UNSET = "(non défini)";

const settings = useResource(() => apiGet("/settings/"));
// The server's channels and roles by name, for the overrides naming one.
const { directory, asking, failed, reread } = useDiscordDirectory();
const known = computed(() => directory.data.value);
/** A Discord id with its name, when the server has it. */
const named = (id: string | null | undefined) => (id ? [nameOf(known.value, id), id].filter(Boolean).join(" · ") : UNSET);
const emptyChoice = (envValue: string | null | undefined) =>
  envValue ? `Valeur d'environnement : ${nameOf(known.value, envValue) ?? envValue}` : "— Aucun —";
const limits = computed(() => settings.data.value?.limits ?? {});

const operational = ref<Operational>({
  direct_permissions: false,
  role_auto_threshold: 1,
  dashboard_agenda_limit: 1,
  dashboard_open_limit: 1,
  games_per_page: 1,
  profile_refresh_batch_size: 1,
  membership_blocking_severity: 2,
  membership_infraction_window_months: 6,
  gm_role_mode: "given",
  decision_majority: "two_thirds",
  decision_min_votes: 3,
  decision_closes_early: true,
  project_reminder_hour: 10,
});
const overrides = ref<Record<string, string>>({});
const { saved: markSaved } = useUnsavedGuard(() => [operational.value, overrides.value]);
function fill(loaded: Settings): void {
  operational.value = { ...operational.value, ...loaded.operational };
  overrides.value = Object.fromEntries(loaded.overrides.map((item) => [item.key, item.override ?? ""]));
  markSaved();
}
watch(settings.data, (loaded) => {
  if (loaded) fill(loaded);
});

// The fields SettingsService names (the role threshold is `threshold`).
const OPERATIONAL_ERRORS: Record<string, string> = {
  threshold: "Le seuil d'activation doit être un entier positif.",
  dashboard_agenda_limit: "Le nombre de sessions à venir est hors limites.",
  dashboard_open_limit: "Le nombre d'annonces ouvertes est hors limites.",
  games_per_page: "Le nombre de cartes par page est hors limites.",
  profile_refresh_batch_size: "Le nombre de profils rafraîchis par cycle est hors limites.",
  membership_blocking_severity: "Niveau de gravité inconnu.",
  membership_infraction_window_months: "La durée doit être un nombre de mois dans les limites.",
  gm_role_mode: "Cette façon d'obtenir le rôle MJ n'existe pas.",
  decision_majority: "Cette majorité n'existe pas.",
  decision_min_votes: "Le minimum de votes est hors limites.",
  project_reminder_hour: "L'heure des rappels doit être entre 0 et 23 h.",
};
const HOURS = Array.from({ length: 24 }, (_, hour) => hour);

const OVERRIDE_ERRORS: Record<string, string> = {
  DISCORD_GUILD_ID: "L'ID du serveur ne doit contenir que des chiffres.",
  DISCORD_GM_ROLE_ID: "L'ID du rôle MJ ne doit contenir que des chiffres.",
  DISCORD_ADMIN_ROLE_ID:
    "L'ID du rôle Admin ne doit contenir que des chiffres et désigner un rôle que vous avez, sinon vous perdriez l'accès.",
  DISCORD_PLAYER_ROLE_ID: "L'ID du rôle Joueur ne doit contenir que des chiffres.",
  GM_RULES_URL: "Le lien vers les règles des MJ doit commencer par https://.",
  POSTS_CHANNEL_ID: "L'ID du salon des annonces ne doit contenir que des chiffres.",
  ADMIN_CHANNEL_ID: "L'ID du salon admin ne doit contenir que des chiffres.",
  DECISIONS_CHANNEL_ID: "L'ID du salon des décisions ne doit contenir que des chiffres.",
  NEWS_CHANNEL_ID: "L'ID du salon des actualités ne doit contenir que des chiffres.",
  MODERATION_FORUM_ID: "L'ID du forum de modération ne doit contenir que des chiffres.",
  PROJECTS_FORUM_ID: "L'ID du forum des projets ne doit contenir que des chiffres.",
  DISCORD_INVITE: "L'invitation Discord doit être un code (PQtFvW9JGE) ou un lien (https://discord.gg/PQtFvW9JGE).",
};

const outcome = ref<ActionStatus | null>(null);
const { busy, run } = useAction();

/** Save a part of the settings; on a refusal, show what is stored. */
async function save(body: Schemas["SettingsWrite"], errors: Record<string, string>): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      settings.data.value = await apiSend("patch", "/settings/", {}, body);
      outcome.value = { ok: true, message: "Paramètres mis à jour." };
    },
    async (error) => {
      outcome.value = { ok: false, message: adminError(error, errors, "L'enregistrement des paramètres a échoué.") };
      await settings.refresh();
      if (settings.data.value) fill(settings.data.value);
    },
  );
}

function saveOperational(): Promise<void> {
  return save({ operational: operational.value }, OPERATIONAL_ERRORS);
}

function saveOverrides(): Promise<void> {
  const values = Object.fromEntries(
    Object.entries(overrides.value).map(([key, value]) => [key, value.trim() || null]),
  );
  return save({ overrides: values }, OVERRIDE_ERRORS);
}

const groups = computed(() => {
  const byGroup = new Map<string, Schemas["SettingOverride"][]>();
  for (const item of settings.data.value?.overrides ?? []) {
    byGroup.set(item.group, [...(byGroup.get(item.group) ?? []), item]);
  }
  return [...byGroup];
});

async function clearCache(target: string, label: string): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      await apiSend("post", "/settings/cache/clear/", {}, { target });
      outcome.value = { ok: true, message: `${label} : cache vidé.` };
    },
    () => {
      outcome.value = { ok: false, message: "Le cache n'a pas pu être vidé." };
    },
  );
}
</script>

<template>
  <PageTour :steps="SETTINGS_TOUR" :ready="!!settings.data.value" />
  <AdminPageHeader title="Paramètres" icon="ph-sliders" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="settings.state.value" :retry="settings.load" loading="Chargement des paramètres…" failed="Impossible de charger les paramètres.">
    <!-- The operational form's six sections (display, game channels, Discord profiles, memberships, GM role, admins' votes), the cache, the overrides. -->
    <template v-if="!settings.data.value" #skeleton>
      <div class="rounded-box border border-base-300 p-4 space-y-4 mb-6">
        <div class="text-base"><span class="skeleton inline-block align-middle h-4 w-24"></span></div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div class="space-y-3">
            <div class="text-sm"><span class="skeleton inline-block align-middle h-4 w-20"></span></div>
            <div class="flex flex-col gap-1 max-w-xs">
              <SkeletonField />
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-full"></span></span>
              <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-1/2"></span></span>
            </div>
          </div>
          <div class="space-y-3">
            <div class="text-sm"><span class="skeleton inline-block align-middle h-4 w-28"></span></div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <SkeletonField />
              <SkeletonField />
            </div>
            <span class="block text-xs"><span class="skeleton inline-block align-middle h-3 w-full"></span></span>
          </div>
        </div>
        <div class="divider"></div>
        <div class="text-base"><span class="skeleton inline-block align-middle h-4 w-56"></span></div>
        <p class="text-sm">
          <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
          <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
          <span class="skeleton inline-block align-middle h-4 w-1/4"></span>
        </p>
        <SkeletonField shape="toggle" />
        <div class="max-w-xs"><SkeletonField /></div>
        <div class="divider"></div>
        <div class="text-base"><span class="skeleton inline-block align-middle h-4 w-60"></span></div>
        <p class="text-sm">
          <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
          <span class="skeleton inline-block align-middle h-4 w-2/3"></span>
        </p>
        <div class="max-w-xs"><SkeletonField /></div>
        <div class="divider"></div>
        <div class="text-base"><span class="skeleton inline-block align-middle h-4 w-24"></span></div>
        <p class="text-sm">
          <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
          <span class="skeleton inline-block align-middle h-4 w-1/3"></span>
        </p>
        <div class="flex flex-wrap gap-4">
          <div class="w-xs"><SkeletonField /></div>
          <div class="w-xs">
            <SkeletonField />
            <span class="block text-xs mt-1"><span class="skeleton inline-block align-middle h-3 w-24"></span></span>
          </div>
        </div>
        <div class="divider"></div>
        <div class="text-base"><span class="skeleton inline-block align-middle h-4 w-20"></span></div>
        <p class="text-sm">
          <span class="skeleton inline-block align-middle h-4 w-full"></span><br />
          <span class="skeleton inline-block align-middle h-4 w-1/3"></span>
        </p>
        <div class="max-w-xs"><SkeletonField /></div>
        <div class="flex justify-end"><div class="skeleton h-10 w-28"></div></div>
      </div>
      <!-- The cache box, then the overrides form. -->
      <div class="skeleton rounded-box h-42 mb-6"></div>
      <div class="skeleton rounded-box h-289"></div>
    </template>
  </LoadStatus>
  <template v-if="settings.data.value">
    <form
      id="operational-form"
      class="rounded-box border border-base-300 p-4 space-y-4 mb-6"
      @submit.prevent="saveOperational"
    >
      <h2 data-tour="settings-display" class="font-semibold text-base">Affichage</h2>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div class="space-y-3">
          <h3 class="font-semibold text-sm text-base-content/70">Annonces</h3>
          <div class="flex flex-col gap-1 max-w-xs">
            <label for="games_per_page" :class="LABEL">Cartes par page</label>
            <input
              id="games_per_page"
              v-model.number="operational.games_per_page"
              type="number"
              min="1"
              :max="limits.games_per_page_max"
              class="input input-bordered w-full font-mono"
              aria-describedby="games_per_page_help"
              required
            />
            <span id="games_per_page_help" :class="HINT">
              Nombre d'annonces affichées par page sur les annonces et les listes personnelles (maximum
              {{ limits.games_per_page_max }}).
            </span>
          </div>
        </div>
        <div class="space-y-3">
          <h3 class="font-semibold text-sm text-base-content/70">Tableau de bord</h3>
          <div class="flex flex-col gap-1">
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 sm:items-end">
              <div class="flex flex-col gap-1">
                <label for="dashboard_agenda_limit" :class="LABEL">Sessions à venir (agenda)</label>
                <input
                  id="dashboard_agenda_limit"
                  v-model.number="operational.dashboard_agenda_limit"
                  type="number"
                  min="1"
                  :max="limits.dashboard_limit_max"
                  class="input input-bordered w-full font-mono"
                  aria-describedby="dashboard_help"
                  required
                />
              </div>
              <div class="flex flex-col gap-1">
                <label for="dashboard_open_limit" :class="LABEL">Annonces ouvertes</label>
                <input
                  id="dashboard_open_limit"
                  v-model.number="operational.dashboard_open_limit"
                  type="number"
                  min="1"
                  :max="limits.dashboard_limit_max"
                  class="input input-bordered w-full font-mono"
                  aria-describedby="dashboard_help"
                  required
                />
              </div>
            </div>
            <span id="dashboard_help" :class="HINT">
              Nombre de cartes affichées dans chaque section du tableau de bord (maximum
              {{ limits.dashboard_limit_max }}).
            </span>
          </div>
        </div>
      </div>

      <div class="divider"></div>

      <h2 data-tour="settings-channels" class="font-semibold text-base">Permissions des salons de partie</h2>
      <p class="text-sm text-base-content/70">
        Un serveur Discord est limité à {{ limits.discord_role_limit }} rôles. Lorsque cette option est activée, les
        nouvelles parties n'utilisent plus de rôle dédié&nbsp;: les joueur·euses reçoivent un accès individuel au salon.
        Les parties existantes ne sont pas modifiées.
        <template v-if="settings.data.value.role_count !== null">
          <br />Nombre de rôles actuel&nbsp;:
          <span class="font-mono">{{ settings.data.value.role_count }} / {{ limits.discord_role_limit }}</span>.
        </template>
      </p>
      <div class="form-control">
        <label class="label cursor-pointer justify-start gap-3" for="direct_permissions">
          <input
            id="direct_permissions"
            v-model="operational.direct_permissions"
            type="checkbox"
            class="toggle toggle-primary"
          />
          <span class="label-text">Utiliser les permissions directes (sans rôle) pour les nouvelles parties</span>
        </label>
      </div>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="role_auto_threshold" :class="LABEL">Seuil d'activation automatique</label>
        <input
          id="role_auto_threshold"
          v-model.number="operational.role_auto_threshold"
          type="number"
          min="1"
          class="input input-bordered w-full font-mono"
          aria-describedby="role_auto_threshold_help"
          required
        />
        <span id="role_auto_threshold_help" :class="HINT">
          Au-delà de ce nombre de rôles, l'option est activée automatiquement.
        </span>
      </div>

      <div class="divider"></div>

      <h2 data-tour="settings-profiles" class="font-semibold text-base">Synchronisation des profils Discord</h2>
      <p class="text-sm text-base-content/70">
        Le planificateur rafraîchit régulièrement les profils des membres actifs depuis Discord, la moitié pour les MJ et
        joueur·euses des parties en cours : c'est ainsi qu'il repère les départs du serveur. Une valeur trop élevée
        envoie trop de requêtes d'affilée et déclenche les limitations de débit (<em>rate limits</em>) de Discord.
        Réduisez-la si des erreurs de limitation apparaissent dans les journaux.
      </p>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="profile_refresh_batch_size" :class="LABEL">Profils rafraîchis par cycle</label>
        <input
          id="profile_refresh_batch_size"
          v-model.number="operational.profile_refresh_batch_size"
          type="number"
          min="1"
          :max="limits.profile_refresh_batch_size_max"
          class="input input-bordered w-full font-mono"
          aria-describedby="profile_refresh_help"
          required
        />
        <span id="profile_refresh_help" :class="HINT">
          Nombre de membres actifs synchronisés à chaque exécution (maximum
          {{ limits.profile_refresh_batch_size_max }}).
        </span>
      </div>

      <div class="divider"></div>

      <h2 data-tour="settings-membership" class="font-semibold text-base">Adhésions</h2>
      <p class="text-sm text-base-content/70">
        L'adhésion est refusée à un membre qui a reçu une infraction au moins aussi grave que ce niveau pendant la
        période indiquée.
      </p>
      <div class="flex flex-wrap gap-4">
        <div class="flex flex-col gap-1 max-w-xs">
          <label for="membership_blocking_severity" :class="LABEL">Gravité qui bloque l'adhésion</label>
          <select
            id="membership_blocking_severity"
            v-model.number="operational.membership_blocking_severity"
            class="select select-bordered w-full"
          >
            <option v-for="severity in SEVERITIES" :key="severity" :value="severity">
              {{ SEVERITY_LABELS[severity] }} et plus
            </option>
          </select>
        </div>
        <div class="flex flex-col gap-1 max-w-xs">
          <label for="membership_infraction_window_months" :class="LABEL">Période (mois)</label>
          <input
            id="membership_infraction_window_months"
            v-model.number="operational.membership_infraction_window_months"
            type="number"
            min="1"
            :max="limits.membership_infraction_window_months_max"
            class="input input-bordered w-full font-mono"
            aria-describedby="membership_window_help"
            required
          />
          <span id="membership_window_help" :class="HINT">
            Maximum {{ limits.membership_infraction_window_months_max }} mois.
          </span>
        </div>
      </div>

      <div class="divider"></div>

      <h2 data-tour="settings-gm-role" class="font-semibold text-base">Rôle MJ</h2>
      <p class="text-sm text-base-content/70">
        Ce que fait la commande <code>/role-mj</code> sur Discord, pour un membre qui a le rôle joueur·euse. Les admins et
        les personnes qui ont le droit « Donner le rôle MJ » peuvent toujours le donner.
      </p>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="gm_role_mode" :class="LABEL">Comment l'obtenir</label>
        <select id="gm_role_mode" v-model="operational.gm_role_mode" class="select select-bordered w-full">
          <option value="given">Donné par les admins seulement</option>
          <option value="request">Sur demande, validée par les admins</option>
          <option value="self_service">En libre-service</option>
        </select>
      </div>

      <div class="divider"></div>

      <h2 data-tour="settings-votes" class="font-semibold text-base">Votes des admins</h2>
      <p class="text-sm text-base-content/70">
        Les règles des décisions demandées avec <code>/decision</code> sur Discord, et des validations des projets des
        admins. Un vote en cours garde celles de sa création. NSPP (ou Sans avis) ne compte pas.
      </p>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="decision_majority" :class="LABEL">Majorité pour acter</label>
        <select id="decision_majority" v-model="operational.decision_majority" class="select select-bordered w-full">
          <option v-for="(label, majority) in MAJORITY_LABELS" :key="majority" :value="majority">{{ label }}</option>
        </select>
      </div>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="decision_min_votes" :class="LABEL">Minimum de votes Pour ou Contre</label>
        <input
          id="decision_min_votes"
          v-model.number="operational.decision_min_votes"
          type="number"
          min="1"
          :max="limits.decision_min_votes_max"
          class="input input-bordered w-full font-mono"
          aria-describedby="decision_min_votes_help"
          required
        />
        <span id="decision_min_votes_help" :class="HINT">
          En dessous, le vote reste sans suite : à 1, une seule personne peut décider (maximum
          {{ limits.decision_min_votes_max }}).
        </span>
      </div>
      <label class="label cursor-pointer justify-start gap-3">
        <input
          id="decision_closes_early"
          v-model="operational.decision_closes_early"
          type="checkbox"
          class="toggle toggle-primary"
        />
        <span class="label-text">Clore le vote dès que tous les admins ont voté</span>
      </label>

      <div class="divider"></div>

      <h2 data-tour="settings-projects" class="font-semibold text-base">Projets des admins</h2>
      <p class="text-sm text-base-content/70">
        Une fois par jour, le bot rappelle dans le post de chaque projet son échéance proche ou dépassée et ses demandes
        d'avis, et demande si un projet sans message depuis sa période de sommeil continue. Un projet en attente n'a pas de
        rappel ; ses tâches sont rappelées dans #admin-todo, comme toutes les tâches.
      </p>
      <div class="flex flex-col gap-1 max-w-xs">
        <label for="project_reminder_hour" :class="LABEL">Heure des rappels (Paris)</label>
        <select
          id="project_reminder_hour"
          v-model.number="operational.project_reminder_hour"
          class="select select-bordered w-full"
        >
          <option v-for="hour in HOURS" :key="hour" :value="hour">{{ hour }} h</option>
        </select>
      </div>
      <div class="flex justify-end gap-2">
        <button type="submit" data-tour="settings-save" class="btn btn-primary" :disabled="busy">Enregistrer</button>
      </div>
    </form>

    <section data-tour="settings-cache" class="rounded-box border border-base-300 p-4 space-y-4 mb-6" aria-labelledby="cache-heading">
      <h2 id="cache-heading" class="font-semibold text-base">Cache</h2>
      <p class="text-sm text-base-content/70">
        Vide les données mises en cache par l'application. Utile après une correction manuelle en base qui aurait
        contourné l'invalidation automatique d'un service, ou pendant du débogage. Chaque bouton ne cible que la donnée
        indiquée&nbsp;; « Tout vider » vide entièrement le cache. « Site vitrine » et « Tout vider » font aussi
        recharger ses pages au site, en quelques secondes.
      </p>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="cache in settings.data.value.cache_targets"
          :key="cache.target"
          type="button"
          class="btn btn-sm btn-outline"
          :disabled="busy"
          @click="clearCache(cache.target, cache.label)"
        >
          {{ cache.label }}
        </button>
        <button
          type="button"
          class="btn btn-sm btn-outline text-error-accent"
          :disabled="busy"
          @click="clearCache('all', 'Tout le cache')"
        >
          Tout vider
        </button>
      </div>
    </section>

    <form data-tour="settings-overrides" id="overrides-form" class="rounded-box border-2 border-error p-4 space-y-4" @submit.prevent="saveOverrides">
      <div role="note" class="alert alert-error">
        <i class="ph ph-warning-octagon text-xl" aria-hidden="true"></i>
        <span>
          <strong>Attention :</strong> modifier ces paramètres peut empêcher le bon fonctionnement de l'application. Ces
          valeurs remplacent la configuration issue des variables d'environnement. La valeur actuellement utilisée est
          indiquée sous chaque champ ; laissez un champ vide pour revenir à la valeur d'environnement.
        </span>
      </div>
      <div v-for="[group, items] in groups" :key="group" class="space-y-3">
        <h2 class="font-semibold text-base">{{ group }}</h2>
        <DiscordDirectoryStatus
          v-if="items.some((item) => item.pick)"
          :directory="known"
          :asking="asking"
          :failed="failed"
          @reread="reread"
        />
        <div v-for="item in items" :key="item.key" class="flex flex-col gap-1">
          <label :for="item.key" :class="LABEL">{{ item.label }}</label>
          <DiscordIdPicker
            v-if="item.pick"
            :model-value="overrides[item.key] ?? ''"
            :input-id="item.key"
            :options="optionsOf(known, item.pick as PickKind)"
            :empty-label="emptyChoice(item.env_value)"
            :describedby="`${item.key}_help`"
            @update:model-value="overrides[item.key] = $event"
          />
          <input
            v-else
            :id="item.key"
            v-model="overrides[item.key]"
            type="text"
            class="input input-bordered w-full font-mono"
            autocomplete="off"
            :placeholder="item.env_value || UNSET"
            :aria-describedby="`${item.key}_help`"
          />
          <span :id="`${item.key}_help`" :class="HINT">
            <span class="font-mono">{{ item.key }}</span>
            &middot; Valeur actuelle&nbsp;:
            <span class="font-mono text-base-content/80">{{ item.pick ? named(item.effective) : item.effective || UNSET }}</span>
            &middot; Environnement&nbsp;:
            <span class="font-mono">{{ item.env_value || UNSET }}</span>
            <template v-if="item.override"> &middot; <span class="text-success-accent">surchargé</span></template>
            <span v-if="!item.effective && item.when_empty" class="block text-warning-accent font-semibold">
              Vide : {{ item.when_empty }}
            </span>
          </span>
        </div>
      </div>
      <div class="flex justify-end gap-2">
        <button type="submit" class="btn btn-error" :disabled="busy">Enregistrer</button>
      </div>
    </form>
  </template>
</template>
