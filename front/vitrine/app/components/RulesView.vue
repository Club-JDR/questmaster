<script setup lang="ts">
/**
 * A document of the club's rules (`/reglement/`, `/reglement/mj/`): the version in force, as
 * QuestMaster's `/reglement/` shows it, of which this page is the reference (canonical). Its
 * anchors (`#article-3`, `#article-mj-3`) are QuestMaster's; « Détail » on Discord leads there.
 * Under an article, its sanctions table, folded.
 */
import { timeName } from "@shared/sanctions";

import type { Site } from "~/composables/usePublicApi";

type RulesDocument = Site["RulesPage"]["document"];

const DOCUMENTS: { document: RulesDocument; tab: string; path: string }[] = [
  { document: "general", tab: "Règlement du Club", path: "/reglement/" },
  { document: "gm", tab: "Règlement des MJ", path: "/reglement/mj/" },
];
const DESCRIPTIONS: Record<RulesDocument, string> = {
  general:
    "Le règlement du Club JDR : ce qu'on attend de chaque membre, sur Discord et autour de la table.",
  gm: "Le règlement des MJ du Club JDR : leurs engagements envers les joueur·euses et le Club.",
};

const props = defineProps<{ document: RulesDocument }>();

const { data: rules, error } = await usePublicApi<Site["RulesPage"]>(
  `/public/rules/${props.document}/`,
);
if (error.value) await answerMissing(error.value);

useSiteSeo(() => ({ title: rules.value?.name, description: DESCRIPTIONS[props.document] }));

const followLink = useProseLinks();
/** As many columns as the article's longest row of sanctions. */
const times = (article: Site["RulesArticlePublished"]) =>
  Math.max(...article.breaches.map((breach) => breach.steps.length));

const heading = (article: Site["RulesArticlePublished"]) =>
  `${article.emoji ? `${article.emoji} ` : ""}${article.label} – ${article.title}`;
</script>

<template>
  <article v-if="rules">
    <section class="fen-titre" aria-labelledby="titre">
      <div class="conteneur">
        <nav class="breadcrumbs fil" aria-label="Fil d'Ariane">
          <ol>
            <li><NuxtLink class="link" to="/">Accueil</NuxtLink></li>
            <li aria-current="page">{{ rules.name }}</li>
          </ol>
        </nav>
        <h1 id="titre">{{ rules.name }}</h1>
        <nav class="onglets" aria-label="Règlements">
          <NuxtLink
            v-for="other in DOCUMENTS"
            :key="other.document"
            :to="other.path"
            class="btn btn-sm btn-contour"
            :aria-current="other.document === document ? 'page' : undefined"
          >
            {{ other.tab }}
          </NuxtLink>
        </nav>
      </div>
    </section>

    <div class="fenetre" aria-hidden="true" />

    <div class="conteneur">
      <div class="card panneau">
        <div class="article">
          <p class="article-meta">
            <span>
              Version {{ rules.number }}, en vigueur depuis le
              <time :datetime="isoDay(rules.published_at)">{{ dateFr(rules.published_at) }}</time>
            </span>
          </p>
          <nav class="sommaire sommaire-libre" aria-labelledby="sommaire-titre">
            <p id="sommaire-titre" class="sommaire-titre">Sommaire</p>
            <ol>
              <li v-for="article in rules.articles" :key="article.id">
                <a :href="`#${article.anchor}`">{{ heading(article) }}</a>
              </li>
            </ol>
          </nav>
          <div class="prose" @click="followLink">
            <section v-for="article in rules.articles" :key="article.id">
              <h2 :id="article.anchor">{{ heading(article) }}</h2>
              <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
              <div v-html="article.body_html" />
              <details v-if="article.breaches.length" class="sanctions">
                <summary>Sanctions ({{ article.breaches.length }} manquement{{ article.breaches.length > 1 ? "s" : "" }})</summary>
                <!-- Focusable: a keyboard scrolls the table when it is wider than a phone. -->
                <div class="tableau-defile" tabindex="0" role="region" :aria-label="`Sanctions de l'${article.label}`">
                  <table>
                    <caption class="sr-only">Sanctions de l'{{ article.label }}</caption>
                    <thead>
                      <tr>
                        <th scope="col">Manquement</th>
                        <th v-for="time in times(article)" :key="time" scope="col">{{ timeName(time) }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="breach in article.breaches" :key="breach.id">
                        <th scope="row">{{ breach.label }}</th>
                        <td v-for="time in times(article)" :key="time" :class="breach.steps[time - 1] ? `sanction-${breach.steps[time - 1]!.level}` : ''">
                          {{ breach.steps[time - 1]?.name ?? "" }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </details>
            </section>
          </div>
        </div>
      </div>
    </div>
  </article>

  <div class="fenetre" aria-hidden="true" />
</template>
