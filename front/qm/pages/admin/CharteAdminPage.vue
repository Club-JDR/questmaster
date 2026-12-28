<script setup lang="ts">
/**
 * The club's design system reference (`/admin/charte/`, `site.edit`): the
 * resolved tokens of the build (`/brand/tokens.json`) with live
 * samples of the theme components. Swatches are decorative (`aria-hidden`):
 * every colour is also given as text.
 */
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";

import LoadStatus from "@shared/components/LoadStatus.vue";

import { FROST_SURFACES, loadDesignTokens, percent, ratio, type DesignTokens, type ThemeTokens } from "../../admin/brand";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import CharteComponents from "../../components/admin/CharteComponents.vue";
import CharteElements from "../../components/admin/CharteElements.vue";
import UserAvatar from "@shared/components/UserAvatar.vue";

const state = ref<"loading" | "ready">("loading");
const tokens = ref<DesignTokens | null>(null);
void loadDesignTokens().then((loaded) => {
  tokens.value = loaded;
  state.value = "ready";
});

const SECTIONS = [
  ["palette", "Palette"],
  ["fonctionnelles", "Couleurs fonctionnelles"],
  ["typographie", "Typographie"],
  ["themes", "Thèmes"],
  ["surfaces", "Surfaces givrées"],
  ["composants", "Composants"],
  ["elements", "Éléments partagés"],
  ["contrastes", "Contrastes"],
  ["logos", "Logos"],
] as const;

const LOGOS = [
  { file: "logo-256.webp", label: "Logo (256 px)", size: 128 },
  { file: "apple-touch-icon.png", label: "Icône Apple", size: 90 },
  { file: "favicon.png", label: "Favicon", size: 48 },
] as const;

const frosted = computed(() => (tokens.value?.themes ?? []).filter((theme) => theme.frost));

function frostTexts(theme: ThemeTokens): string[] {
  return [...new Set((theme.frost?.pairs ?? []).map((pair) => pair.fg))];
}
function frostPair(theme: ThemeTokens, fg: string, surface: string) {
  return theme.frost?.pairs.find((pair) => pair.fg === fg && pair.surface === surface);
}
</script>

<template>
  <AdminPageHeader title="Charte graphique" icon="ph-palette">
    <RouterLink to="/admin/charte/erreurs/" class="btn btn-sm btn-ghost">
      <i class="ph ph-warning-octagon" aria-hidden="true"></i> Pages d'erreur
    </RouterLink>
  </AdminPageHeader>
  <LoadStatus :state="state" loading="Chargement de la charte…" failed="" />
  <div v-if="state === 'ready' && !tokens" role="alert" class="alert alert-warning text-sm">
    <i class="ph ph-warning" aria-hidden="true"></i>
    <span
      >Les jetons de la charte sont introuvables : les assets n'ont pas été construits (<code>npm run build</code>).</span
    >
  </div>
  <template v-if="tokens">
    <div class="alert alert-info mb-6 text-sm">
      <i class="ph ph-info" aria-hidden="true"></i>
      <div class="text-sm space-y-1">
        <p>
          Couleurs, polices et règles de contraste communes à toutes les applications du club (QuestMaster,
          club-jdr.fr…). Source unique : <code>assets/brand/tokens.json</code>, puis <code>npm run tokens</code> pour
          régénérer les fichiers.
        </p>
        <p>
          Version machine : <a class="link" href="/brand/tokens.json">tokens.json</a>. En CSS, utilisez
          <code>var(--cj-…)</code> plutôt qu'une valeur en dur.
        </p>
      </div>
    </div>

    <nav aria-label="Sections de la charte" class="mb-6">
      <ul class="flex flex-wrap gap-2">
        <li v-for="[anchor, label] in SECTIONS" :key="anchor">
          <a class="btn btn-sm btn-ghost" :href="`#${anchor}`">{{ label }}</a>
        </li>
      </ul>
    </nav>

    <section
      v-for="group in [
        { id: 'palette', title: 'Palette du club', colors: tokens.brand },
        { id: 'fonctionnelles', title: 'Couleurs fonctionnelles', colors: tokens.semantic },
      ]"
      :id="group.id"
      :key="group.id"
      class="mb-10"
      :aria-labelledby="`${group.id}-title`"
    >
      <h2 :id="`${group.id}-title`" class="text-xl font-bold mb-3">{{ group.title }}</h2>
      <template v-if="group.id === 'fonctionnelles'">
        <p class="text-sm text-base-content/70 mb-3 -mt-2">
          Indépendantes du thème : un badge campagne reste bleu, quel que soit le thème. Toujours du texte Nuit dessus.
        </p>
        <div class="flex flex-wrap gap-2 mb-4" aria-label="Exemples de badges">
          <span class="badge color-oneshot font-semibold">One-shot</span>
          <span class="badge color-campaign font-semibold">Campagne</span>
          <span class="badge color-16plus font-semibold">16+</span>
          <span class="badge color-18plus font-semibold">18+</span>
        </div>
      </template>
      <ul class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <li v-for="color in group.colors" :key="color.id" class="card bg-base-100 overflow-hidden">
          <div class="h-20 border-b border-base-300" :style="{ background: color.value }" aria-hidden="true"></div>
          <div class="card-body p-4 gap-1">
            <h3 class="font-bold">{{ color.name }}</h3>
            <p class="text-sm text-base-content/70">{{ color.usage }}</p>
            <dl class="text-xs font-mono grid grid-cols-[auto_1fr] gap-x-2 mt-1">
              <dt class="text-base-content/70">CSS</dt>
              <dd>var({{ color.css }})</dd>
              <dt class="text-base-content/70">HEX</dt>
              <dd>{{ color.hex }}</dd>
              <dt class="text-base-content/70">OKLCH</dt>
              <dd class="break-all">{{ color.value }}</dd>
            </dl>
          </div>
        </li>
      </ul>
    </section>

    <section id="typographie" class="mb-10" aria-labelledby="typographie-title">
      <h2 id="typographie-title" class="text-xl font-bold mb-3">Typographie</h2>
      <ul class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <li v-for="font in tokens.font" :key="font.id" class="card bg-base-100">
          <div class="card-body p-4 gap-2">
            <p class="text-4xl leading-tight" :style="{ fontFamily: `var(${font.css})` }">Club JDR · Lancez les dés</p>
            <h3 class="font-bold">{{ font.name }}</h3>
            <p class="text-sm text-base-content/70">{{ font.usage }}</p>
            <p class="text-xs font-mono">var({{ font.css }})</p>
          </div>
        </li>
      </ul>
    </section>

    <section id="themes" class="mb-10" aria-labelledby="themes-title">
      <h2 id="themes-title" class="text-xl font-bold mb-1">Thèmes</h2>
      <p class="text-sm text-base-content/70 mb-3">
        Rôles DaisyUI (<code>--color-primary</code>…) de chaque thème, avec des composants réels. Une couleur de rôle
        suit le thème ; une couleur de la palette (<code>--cj-…</code>) ne change jamais.
      </p>
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div
          v-for="theme in tokens.themes"
          :key="theme.id"
          :data-theme="theme.id"
          class="rounded-box border border-base-300 bg-base-200 text-base-content p-4 space-y-4"
        >
          <h3 class="font-bold text-lg">Thème {{ theme.name.toLowerCase() }}</h3>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="btn btn-primary btn-sm">Primaire</button>
            <button type="button" class="btn btn-secondary btn-sm">Secondaire</button>
            <button type="button" class="btn btn-accent btn-sm">Accent</button>
            <button type="button" class="btn btn-neutral btn-sm">Neutre</button>
            <button type="button" class="btn btn-orange btn-sm">Adhérer</button>
          </div>
          <div class="flex flex-wrap gap-2">
            <span class="badge badge-info">Info</span>
            <span class="badge badge-success">Succès</span>
            <span class="badge badge-warning">Attention</span>
            <span class="badge badge-error">Erreur</span>
          </div>
          <div class="card bg-base-100">
            <div class="card-body p-4 gap-1 text-sm">
              <p>Texte courant sur une carte.</p>
              <p class="text-base-content/70">Texte secondaire (opacité minimale /70).</p>
              <p>
                <span class="text-oneshot-accent font-semibold">One-shot</span> ·
                <span class="text-campaign-accent font-semibold">Campagne</span> ·
                <span class="text-error-accent font-semibold">Erreur</span> ·
                <a class="link link-primary" href="#themes">Lien</a>
              </p>
            </div>
          </div>
          <details class="text-xs">
            <summary class="cursor-pointer font-semibold">Valeurs des rôles</summary>
            <table class="table table-xs mt-2">
              <caption class="sr-only">Rôles du thème {{ theme.name.toLowerCase() }}</caption>
              <thead>
                <tr>
                  <th scope="col">Rôle</th>
                  <th scope="col">Valeur</th>
                  <th scope="col">Jeton</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="color in theme.colors" :key="color.key">
                  <th scope="row" class="font-mono font-normal">
                    <span
                      class="inline-block size-3 rounded-full align-middle border border-base-300 mr-1"
                      :style="{ background: color.value }"
                      aria-hidden="true"
                    ></span
                    >{{ color.key }}
                  </th>
                  <td class="font-mono">{{ color.hex }}</td>
                  <td class="font-mono">{{ color.ref || "—" }}</td>
                </tr>
              </tbody>
            </table>
          </details>
        </div>
      </div>
    </section>

    <section v-if="frosted.length" id="surfaces" class="mb-10" aria-labelledby="surfaces-title">
      <h2 id="surfaces-title" class="text-xl font-bold mb-1">Surfaces givrées</h2>
      <p class="text-sm text-base-content/70 mb-4">
        Les pages QuestMaster sont posées sur une brume aux couleurs de la bannière et des dés en filigrane. Les cartes,
        <code>collapse</code> et panneaux <code>rounded-box</code> en <code>bg-base-100</code> sont en verre : base-100
        translucide, flou et liseré. À l'intérieur, <code>base-200</code> devient un voile qui fonce le verre. Les surfaces
        de navigation (<code>glass-nav</code> : menu admin, recherche avancée) sont en verre liquide, plus clair, sans
        texte coloré. Valeurs :
        <code>themes.&lt;thème&gt;.frost</code> → <code>var(--cj-&lt;thème&gt;-frost-*)</code>.
      </p>
      <template v-for="theme in frosted" :key="theme.id">
        <h3 class="font-bold mb-1">Thème {{ theme.name.toLowerCase() }}</h3>
        <p class="text-sm text-base-content/70 mb-2">
          Carte à {{ percent(theme.frost!.card) }} %, voile {{ percent(theme.frost!.veil) }} %, zébrage
          {{ percent(theme.frost!.zebra) }} %, brume {{ theme.frost!.haze
          }}<template v-if="theme.frost!.glass">, navigation en verre liquide à {{ percent(theme.frost!.glass) }} %</template>.
        </p>
        <div class="grid grid-cols-1 xl:grid-cols-[3fr_2fr] gap-4 items-start mb-6">
          <!-- A local copy of the page backdrop (dice symbols from AppBackdrop.vue): this theme's glass whatever the viewer's. -->
          <div :data-theme="theme.id" class="relative isolate overflow-hidden rounded-box bg-base-200 text-base-content p-4 sm:p-6">
            <div class="qm-haze" aria-hidden="true"></div>
            <svg class="qm-die qm-die-violet" style="right: -40px; top: -20px; --die-size: 260px; --die-rotate: 9deg" aria-hidden="true">
              <use href="#qm-d20" />
            </svg>
            <svg class="qm-die qm-die-gold" style="left: 30%; bottom: -30px; --die-size: 150px; --die-rotate: -11deg" aria-hidden="true">
              <use href="#qm-d10" />
            </svg>
            <div class="relative grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
              <div class="card bg-base-100 overflow-hidden">
                <div class="bg-base-200 p-4 text-center">
                  <div class="text-3xl font-black text-primary">3<span class="text-base-content/20">/</span>5</div>
                  <div class="text-sm font-semibold text-base-content/70">Joueur·euses</div>
                </div>
                <div class="p-4 flex justify-center gap-4">
                  <div v-for="seat in 2" :key="seat" class="flex flex-col items-center">
                    <UserAvatar :user="null" size="lg" ring="primary" />
                    <div class="text-[0.6rem] mt-0.5 leading-tight text-base-content/70">Libre</div>
                  </div>
                </div>
                <div class="bg-base-200 px-4 py-3 text-center text-xs text-base-content/70">
                  Bandeau collé au bord : pas d'arrondi propre, la carte le découpe.
                </div>
              </div>
              <div class="card bg-base-100 overflow-x-auto">
                <table class="table table-zebra table-sm">
                  <caption class="sr-only">Exemple de tableau zébré sur une carte givrée</caption>
                  <thead>
                    <tr>
                      <th scope="col">Partie</th>
                      <th scope="col">Type</th>
                      <th scope="col">Statut</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Les Masques <span class="text-base-content/70">(#412)</span></td>
                      <td class="text-campaign-accent font-semibold">Campagne</td>
                      <td class="text-error-accent font-semibold">Annulée</td>
                    </tr>
                    <tr>
                      <td>Le Bal des Lucioles <span class="text-base-content/70">(#415)</span></td>
                      <td class="text-oneshot-accent font-semibold">One-shot</td>
                      <td class="text-warning-accent font-semibold">Complète</td>
                    </tr>
                    <tr>
                      <td><a class="link link-primary" href="#surfaces">La Crypte</a></td>
                      <td class="text-campaign-accent font-semibold">Campagne</td>
                      <td class="text-info-accent font-semibold">Brouillon</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-if="theme.frost!.glass" class="glass-nav bg-base-100 rounded-box md:col-span-2 p-2 flex flex-wrap items-center gap-1 text-sm">
                <span class="rounded-full px-3 py-1 font-semibold text-primary">Modération</span>
                <span class="rounded-full px-3 py-1">Utilisateurs</span>
                <span class="rounded-full px-3 py-1">Trophées</span>
                <span class="px-3 py-1 text-base-content/70">Verre liquide : navigation seulement</span>
              </div>
            </div>
          </div>
          <!-- Scrolls sideways on narrow screens: reachable with the keyboard. -->
          <div class="overflow-x-auto" tabindex="0" role="region" :aria-label="`Contrastes, thème ${theme.name.toLowerCase()}`">
            <table class="table table-sm">
              <caption class="text-left text-sm font-bold mb-1">
                Contraste sur le verre, thème {{ theme.name.toLowerCase() }}, pire cas (fond
                <span class="font-mono">{{ theme.frost!.worstBackdropHex }}</span>)
              </caption>
              <thead>
                <tr>
                  <th scope="col">Texte</th>
                  <th scope="col">Verre</th>
                  <th scope="col">Voile</th>
                  <th scope="col">Zébrage</th>
                  <th scope="col">Verre liquide</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="fg in frostTexts(theme)" :key="fg">
                  <th scope="row" class="font-mono font-normal">{{ fg }}</th>
                  <td v-for="surface in FROST_SURFACES" :key="surface" class="font-mono whitespace-nowrap">
                    <template v-if="frostPair(theme, fg, surface)">
                      {{ ratio(frostPair(theme, fg, surface)!.ratio) }}
                      <span v-if="!frostPair(theme, fg, surface)!.pass" class="badge badge-sm color-18plus gap-1"
                        ><i class="ph ph-x" aria-hidden="true"></i> Insuffisant</span
                      >
                    </template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
      <div class="text-sm space-y-2">
        <h3 class="font-bold">Règles</h3>
        <ul class="list-disc ps-5 space-y-1">
          <li>
            Les surfaces posées <em>sur</em> le contenu (menus, listes de suggestions, popovers, modales, champs) restent
            opaques.
          </li>
          <li>Texte secondaire : jamais sous <code>text-base-content/70</code>.</li>
          <li>
            Un bandeau collé au bord d'une carte n'a pas d'arrondi propre : la carte (<code>overflow-hidden</code>) le
            découpe.
          </li>
          <li>Icône décorative en pastille (place libre, état vide, stat) : <code>stat-icon</code>, pas un gris délavé.</li>
          <li>
            Mettre une surface au premier plan : <code>z-index</code> seulement, jamais <code>position</code> (une carte
            <code>sticky</code> perdrait son ancrage).
          </li>
          <li>
            Les opacités se changent dans <code>tokens.json</code> : le build revérifie alors ces contrastes. Si la brume
            ou les dés changent, recalculer <code>worst-backdrop</code>.
          </li>
        </ul>
      </div>
    </section>

    <CharteComponents />

    <CharteElements />

    <section id="contrastes" class="mb-10" aria-labelledby="contrastes-title">
      <h2 id="contrastes-title" class="text-xl font-bold mb-1">Contrastes</h2>
      <p class="text-sm text-base-content/70 mb-3">
        Mesurés à chaque build (WCAG 2.2 AA : 4,5:1 pour le texte, 3:1 pour le grand texte et les composants). Un couple
        sous son minimum fait échouer le build.
      </p>
      <template
        v-for="table in [
          { title: 'Associations autorisées', caption: 'Associations de couleurs autorisées et leur contraste', why: 'Usage', pairs: tokens.contrast.required, status: true },
          { title: 'Associations à éviter', caption: 'Associations de couleurs interdites en texte', why: 'Pourquoi', pairs: tokens.contrast.forbidden, status: false },
        ]"
        :key="table.title"
      >
        <h3 class="font-bold mb-2">{{ table.title }}</h3>
        <div class="overflow-x-auto mb-6">
          <table class="table table-sm">
            <caption class="sr-only">{{ table.caption }}</caption>
            <thead>
              <tr>
                <th scope="col"><span class="sr-only">Aperçu</span></th>
                <th scope="col">Texte</th>
                <th scope="col">Fond</th>
                <th scope="col">Ratio</th>
                <th scope="col">{{ table.why }}</th>
                <th v-if="table.status" scope="col">Statut</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(pair, index) in table.pairs" :key="index">
                <td>
                  <span
                    class="inline-flex items-center justify-center w-10 h-8 rounded font-bold border border-base-300"
                    :style="{ color: pair.fgValue, background: pair.bgValue }"
                    aria-hidden="true"
                    :data-contrast-sample="table.status ? undefined : ''"
                    >Aa</span
                  >
                </td>
                <td>{{ pair.fgName }}</td>
                <td>{{ pair.bgName }}</td>
                <td class="font-mono">{{ ratio(pair.ratio) }}</td>
                <td class="text-base-content/70">{{ pair.context }}</td>
                <td v-if="table.status">
                  <span v-if="pair.pass" class="badge badge-sm color-oneshot gap-1"
                    ><i class="ph ph-check" aria-hidden="true"></i> Conforme</span
                  >
                  <span v-else class="badge badge-sm color-18plus gap-1"
                    ><i class="ph ph-x" aria-hidden="true"></i> Insuffisant</span
                  >
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section id="logos" class="mb-10" aria-labelledby="logos-title">
      <h2 id="logos-title" class="text-xl font-bold mb-3">Logos</h2>
      <ul class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <li v-for="logo in LOGOS" :key="logo.file" class="card bg-base-100">
          <div class="card-body p-4 items-center text-center gap-2">
            <div class="rounded-box bg-[var(--cj-nuit)] p-3">
              <img :src="`/brand/${logo.file}`" alt="" :width="logo.size" :height="logo.size" />
            </div>
            <a class="link font-semibold" :href="`/brand/${logo.file}`" download>{{ logo.label }}</a>
            <span class="text-xs font-mono text-base-content/70">/brand/{{ logo.file }}</span>
          </div>
        </li>
      </ul>
    </section>
  </template>
</template>
