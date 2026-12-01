<script setup lang="ts">
/** Home page: hero and figures, the club, running events and next games, news, membership. */
import type { Site } from "~/composables/usePublicApi";

const layout = await useSiteLayout();
const { data, error } = await usePublicApi<Site["PublicHome"]>("/public/home/");
if (error.value) await answerMissing(error.value);

useSiteSeo({});

const qm = computed(() => layout.value.questmaster_url);
const membership = computed(() => layout.value.membership);
const price = (cents: number) =>
  new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" }).format(cents / 100);

/** Above this, the figures alone: one mark per seat would not fit. */
const GAUGE_MAX_SEATS = 12;

function seatsLeft(game: Site["PublicGame"]): string {
  const left = game.party_size - game.player_count;
  if (left <= 0) return "Complet";
  return `${left} place${left > 1 ? "s" : ""} sur ${game.party_size}`;
}

function openGames(count: number): string {
  if (count === 0) return "Pas de partie ouverte pour l'instant";
  return `${count} partie${count > 1 ? "s" : ""} ouverte${count > 1 ? "s" : ""}`;
}
</script>

<template>
  <template v-if="data">
    <section class="heros" aria-labelledby="heros-titre">
      <div class="conteneur heros-contenu">
        <div class="heros-texte">
          <p class="badge badge-primary etiquette">Association de jeu de rôle</p>
          <h1 id="heros-titre">Des histoires à vivre, <em>ensemble.</em></h1>
          <p class="heros-intro">
            Le Club JDR rassemble des rôlistes francophones de tous horizons qui jouent en ligne, sur Discord : one-shots et campagnes, de la fantasy
            médiévale à la science-fiction, débutants ou confirmés.
          </p>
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
        <h2 id="club-titre">Le club en bref</h2>
        <p>
          Toute l’année, des passionné·es se retrouvent en ligne autour du jeu de rôle pour partager de belles aventures, que ce soit le temps d’une découverte ou d’une grande histoire à vivre ensemble.
        </p>
        <div class="piliers">
          <div class="pilier">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M4 5h16v11H9l-5 4z" />
            </svg>
            <h3>Une communauté sur Discord</h3>
            <p>
              Tout se passe sur notre serveur Discord : on y lance les parties, on y discute de
              nos dernières aventures, on s'y donne des conseils et on y prépare les prochaines
              séances. Passez dire bonjour, l'ambiance est détendue !
            </p>
          </div>
          <div class="pilier">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 21s-7-4.5-9-9a5 5 0 0 1 9-3 5 5 0 0 1 9 3c-2 4.5-9 9-9 9z" />
            </svg>
            <h3>Débutant·es bienvenu·es</h3>
            <p>
              Jamais joué ? Aucun souci : des tables de découverte vous attendent, avec des
              meneur·euses de jeu qui vous expliquent les règles au fil de la partie. Pas besoin
              de matériel ni de connaissances, juste l'envie de jouer. En plus tout est gratuit !
            </p>
          </div>
          <div class="pilier">
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 2l9 5v10l-9 5-9-5V7z" />
              <path d="M12 2v20M3 7l9 5 9-5" />
            </svg>
            <h3>One-shots et campagnes</h3>
            <p>
              Une histoire à vivre le temps d’une soirée (un <em>one-shot</em>) ou une grande aventure à partager sur plusieurs mois (une <em>campagne</em>) : à vous de choisir ! Enquête horrifique, épopée fantastique, science-fiction… Il y a mille univers à explorer et autant d’histoires à raconter ensemble.
            </p>
          </div>
        </div>
        <div class="questmaster">
          <div class="questmaster-texte">
            <h3>QuestMaster, l'application du club</h3>
            <p>
              Nos parties s'organisent sur QuestMaster : les MJ y publient leurs annonces, les
              joueur·euses s'y inscrivent en un clic avec leur compte Discord, et le salon de la
              partie est créé automatiquement sur le serveur.
            </p>
          </div>
          <a class="btn btn-orange" :href="`${qm}/annonces/`">Voir les annonces</a>
        </div>
      </div>
    </section>

    <div class="fenetre" aria-hidden="true" />

    <div class="conteneur duo">
      <section id="parties" class="card panneau" aria-labelledby="parties-titre">
        <div class="panneau-tete">
          <h2 id="parties-titre">Prochaines parties</h2>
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
        <ul v-if="data.games.length" class="parties">
          <li v-for="game in data.games" :key="game.slug" class="partie">
            <span
              class="hexa"
              :class="{ 'hexa-campagne': game.type === 'campaign' }"
              aria-hidden="true"
            >
              <b>{{ numeroJour(game.date) }}</b><small>{{ moisCourt(game.date) }}</small>
            </span>
            <span class="partie-corps">
              <a class="partie-titre" :href="`${qm}/annonces/${game.slug}/`">{{ game.name }}</a>
              <small
                >{{ game.system }} ·
                <time :datetime="game.date"
                  ><span aria-hidden="true">{{ jourCourt(game.date) }}</span
                  ><span class="sr-only">{{ jourLong(game.date) }}</span></time
                >
                · avec {{ game.gm }}</small
              >
              <span class="partie-infos">
                <span class="badge badge-outline badge-primary badge-sm format">{{
                  game.type === "campaign" ? "Campagne" : "One-shot"
                }}</span>
                <span>{{ seatsLeft(game) }}</span>
                <span v-if="game.party_size <= GAUGE_MAX_SEATS" class="jauge" aria-hidden="true"
                  ><i
                    v-for="i in game.party_size"
                    :key="i"
                    :class="{ prise: i <= game.player_count }"
                /></span>
              </span>
            </span>
          </li>
        </ul>
        <p v-else class="vide">
          Aucune partie ouverte pour le moment : les prochaines annonces arrivent sur QuestMaster.
        </p>
        <p class="note">
          Pour vous inscrire, rejoignez le serveur Discord, puis connectez-vous à QuestMaster avec
          le même compte Discord.
        </p>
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

    <section v-if="membership" id="adherer" class="conteneur adhesion" aria-labelledby="adherer-titre">
      <img class="sceau" src="/img/sceau-480.webp" alt="" width="220" height="220" />
      <div class="encart">
        <h2 id="adherer-titre">Adhérez au Club JDR</h2>
        <p>
          Adhérer, c’est aussi faire vivre l’association et contribuer à cette belle aventure collective ! Votre adhésion vous donne le droit de vote à l’assemblée générale et nous aide à faire tourner le club au quotidien, à prendre soin de nos outils en ligne et à organiser des événements pour nous retrouver autour de notre passion commune.
        </p>
        <p>
          Les adhésions {{ membership.season }} sont ouvertes :
          <strong>{{ price(membership.price_cents) }}</strong>, valable jusqu'au 31 décembre
          {{ membership.season }}. L'adhésion se fait en ligne sur QuestMaster, avec votre compte
          Discord, et s'adresse aux membres qui ont déjà joué sur notre serveur.
        </p>
        <p>
          Nous travaillons en partenariat avec
          <a class="link" href="https://www.helloasso.com/associations/club-jdr">HelloAsso</a>,
          la plateforme de paiement des associations, qui gère le paiement des cotisations et le
          versement des dons.
        </p>
        <div class="actions">
          <a class="btn btn-orange" :href="membership.join_url">Adhérer pour {{ membership.season }}</a>
          <a v-if="layout.discord_url" class="link" :href="layout.discord_url"
            >Une question ? Écrivez-nous sur Discord</a
          >
        </div>
      </div>
    </section>
  </template>
</template>
