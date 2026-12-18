<script setup lang="ts">
/** The home page's content (`/` and its admin preview): hero and figures, the club, open games and running events, next sessions and news, membership and donations. */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ data: Site["PublicHome"] }>();
const layout = await useSiteLayout();
const qm = computed(() => layout.value.questmaster_url);
const membership = computed(() => layout.value.membership);

/** The icon of each column presenting the club, in order. */
const PILLAR_ICONS = [
  ["M4 5h16v11H9l-5 4z"],
  ["M12 21s-7-4.5-9-9a5 5 0 0 1 9-3 5 5 0 0 1 9 3c-2 4.5-9 9-9 9z"],
  ["M12 2l9 5v10l-9 5-9-5V7z", "M12 2v20M3 7l9 5 9-5"],
];

function openGames(count: number): string {
  if (count === 0) return "Pas de partie ouverte pour l'instant";
  return `${count} partie${count > 1 ? "s" : ""} ouverte${count > 1 ? "s" : ""}`;
}
</script>

<template>
  <section class="heros" aria-labelledby="heros-titre">
    <div class="conteneur heros-contenu">
      <div class="heros-texte">
        <p class="badge badge-primary etiquette">{{ data.texts.hero_label }}</p>
        <!-- eslint-disable-next-line vue/no-v-html -- escaped by the API, <em> apart -->
        <h1 id="heros-titre" v-html="data.texts.hero_title_html" />
        <EditedText :html="data.texts.hero_html" />
        <div class="actions">
          <a class="btn btn-orange" href="#parties">Voir les prochaines parties</a>
          <a v-if="layout.discord_url" class="btn btn-contour" :href="layout.discord_url">
            <svg
              class="ico"
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linejoin="round"
            >
              <path d="M4 5h16v11H9l-5 4z" />
            </svg>
            Rejoindre le Discord
          </a>
        </div>
      </div>
      <dl class="chiffres" aria-label="Le club en chiffres">
        <div v-if="data.figures.players != null" class="chiffre">
          <dt>joueur·euses</dt>
          <dd>{{ data.figures.players }}</dd>
        </div>
        <div v-if="data.figures.gms != null" class="chiffre">
          <dt>meneur·euses de jeu</dt>
          <dd>{{ data.figures.gms }}</dd>
        </div>
        <div v-if="data.figures.members" class="chiffre">
          <dt>adhérent·es</dt>
          <dd>{{ data.figures.members }}</dd>
        </div>
        <div class="chiffre">
          <dt>parties ouvertes</dt>
          <dd>{{ data.figures.open_games }}</dd>
        </div>
        <div class="chiffre">
          <dt>parties organisées</dt>
          <dd>{{ data.figures.games_total }}</dd>
        </div>
        <div class="chiffre">
          <dt>systèmes de jeu</dt>
          <dd>{{ data.figures.systems }}</dd>
        </div>
      </dl>
    </div>
    <a class="defiler" href="#club" aria-label="Descendre vers la présentation du club">
      <svg
        aria-hidden="true"
        width="28"
        height="28"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="3"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path d="M6 9l6 6 6-6" />
      </svg>
    </a>
  </section>

  <div class="fenetre" aria-hidden="true" />

  <section id="club" class="conteneur" aria-labelledby="club-titre">
    <div class="card panneau panneau-large">
      <h2 id="club-titre">{{ data.texts.club_title }}</h2>
      <EditedText :html="data.texts.club_html" />
      <div class="piliers">
        <div v-for="(pillar, index) in data.texts.pillars" :key="index" class="pilier">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path v-for="path in PILLAR_ICONS[index]" :key="path" :d="path" />
          </svg>
          <h3>{{ pillar.title }}</h3>
          <EditedText :html="pillar.html" />
        </div>
      </div>
      <div class="questmaster">
        <div class="questmaster-texte">
          <h3>{{ data.texts.questmaster_title }}</h3>
          <EditedText :html="data.texts.questmaster_html" />
        </div>
        <a class="btn btn-orange" :href="`${qm}/annonces/`">Voir les annonces</a>
      </div>
    </div>
  </section>

  <div class="fenetre" aria-hidden="true" />

  <section id="parties" class="conteneur" aria-labelledby="parties-titre">
    <div class="card panneau">
      <div class="panneau-tete">
        <h2 id="parties-titre">Annonces ouvertes</h2>
        <a class="link" :href="`${qm}/annonces/`">Toutes les annonces</a>
      </div>
      <div v-if="data.events.length" class="evenements">
        <h3 id="evenements-titre">En ce moment</h3>
        <ul aria-labelledby="evenements-titre">
          <li v-for="event in data.events" :key="event.id">
            <a
              class="evenement"
              :href="`${qm}/annonces/?event=${event.id}`"
              :style="event.color ? { borderInlineStartColor: event.color } : undefined"
            >
              <span class="evenement-nom"
                ><span v-if="event.emoji" aria-hidden="true">{{ event.emoji }} </span
                >{{ event.name }}</span
              >
              <small>{{ openGames(event.open_games) }}</small>
            </a>
          </li>
        </ul>
      </div>
      <ul v-if="data.games.length" class="annonces">
        <GameItem
          v-for="game in data.games"
          :key="game.slug"
          :game="game"
          :href="`${qm}/annonces/${game.slug}/`"
        />
      </ul>
      <p v-else class="vide">
        Aucune partie ouverte pour le moment : les prochaines annonces arrivent sur QuestMaster.
      </p>
      <div class="note"><EditedText :html="data.texts.signup_note_html" /></div>
    </div>
  </section>

  <div class="conteneur duo">
    <section id="sessions" class="card panneau" aria-labelledby="sessions-titre">
      <h2 id="sessions-titre">Prochaines sessions</h2>
      <ul v-if="data.sessions.length" class="sessions">
        <SessionItem
          v-for="session in data.sessions"
          :key="session.slug"
          :session="session"
          :href="`${qm}/annonces/${session.slug}/`"
        />
      </ul>
      <p v-else class="vide">Aucune session prévue pour le moment.</p>
      <a class="link lien-fort" :href="`${qm}/calendrier/`">Voir le calendrier</a>
    </section>

    <section id="actualites" class="card panneau" aria-labelledby="actus-titre">
      <h2 id="actus-titre">Actualités</h2>
      <template v-if="data.posts.length">
        <PostTiles :posts="data.posts" />
        <NuxtLink class="link lien-fort" to="/actualites/">Toutes les actualités</NuxtLink>
      </template>
      <p v-else class="vide">Les premières actualités du nouveau site arrivent bientôt.</p>
    </section>
  </div>

  <!-- Joining (while a season is open) beside the association and its donations. -->
  <section
    v-if="membership || data.texts.donation_url"
    :id="membership ? 'adherer' : 'don'"
    class="conteneur adhesion"
    :aria-labelledby="membership ? 'adherer-titre' : 'asso-titre'"
  >
    <img class="sceau" src="/img/sceau-480.webp" alt="" width="220" height="220" />
    <div class="encart" :class="membership ? 'encart-duo' : 'encart-seul'">
      <div v-if="membership" class="encart-volet">
        <h2 id="adherer-titre">Adhérez au Club JDR</h2>
        <!-- The tier's text, written in QuestMaster's membership admin. -->
        <EditedText :html="membership.text_html" />
        <div class="actions">
          <a class="btn btn-orange" :href="membership.join_url">Adhérer pour {{ membership.season }}</a>
        </div>
        <a v-if="layout.discord_url" class="link self-start" :href="layout.discord_url"
          >Une question ? Écrivez-nous sur Discord</a
        >
      </div>
      <div class="encart-volet">
        <h2 id="asso-titre">{{ data.texts.association_title }}</h2>
        <EditedText :html="data.texts.association_html" />
        <div v-if="data.texts.donation_url" class="actions">
          <a class="btn" :class="membership ? 'btn-contour' : 'btn-orange'" :href="data.texts.donation_url"
            >Faire un don</a
          >
        </div>
      </div>
    </div>
  </section>
</template>
