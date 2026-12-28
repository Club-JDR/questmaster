<script setup lang="ts">
/**
 * The Discord slash commands reference (`/aide/commandes-discord/`). Public. Every command
 * registered by `flask sync-discord-commands` (`SLASH_COMMANDS` in qm/cli.py) has its row here: a
 * Python test checks it. A command written in a text of the help centre or the rules links to
 * `#commande-<name>`, which opens its row.
 *
 * Shown by role, not a safeguard (Discord and the bot check): players and visitors read the
 * players' commands, GMs the GMs' too, the staff all. `/role-mj` sits with the players' commands
 * when members may ask for or take the role (`gm_role_mode` from `GET /help/`), and its `membre`
 * form, given by the staff, with the admins'.
 */
import { computed, nextTick, onMounted, watch } from "vue";
import { useRoute } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import { useSession } from "@shared/composables/useSession";
import { useResource } from "@shared/composables/useResource";

import DiscordCommand from "../components/help/DiscordCommand.vue";
import { showsAdmin } from "../navigation";

const route = useRoute();
const { session } = useSession();
const user = computed(() => session.user as Schemas["User"] | null);

/** The staff: the admin menu's readers, or those who welcome members (`/accueillir`). */
const staff = computed(
  () => showsAdmin(user.value) || Boolean(user.value?.permissions.includes("member.welcome")),
);
const gm = computed(() => staff.value || user.value?.is_gm === true);

const index = useResource(() => apiGet("/help/"), { key: () => "help index" });
/** How members get the GM role; « given » (staff only) until known. */
const gmRoleMode = computed(() => index.data.value?.gm_role_mode ?? "given");
const membersAsk = computed(() => gmRoleMode.value !== "given");

/** The commands this reader sees that work in any channel, for the note. */
const anywhere = computed(() => {
  const names = ["/aide", "/badges", "/signaler", "/mon-agenda"];
  if (membersAsk.value || staff.value) names.push("/role-mj");
  return names;
});

function reveal(hash: string): void {
  if (!hash.startsWith("#commande-")) return;
  const row = document.getElementById(hash.slice(1));
  if (row?.tagName !== "DETAILS") return;
  (row as HTMLDetailsElement).open = true;
  row.scrollIntoView();
  row.querySelector("summary")?.focus();
}
onMounted(() => reveal(route.hash));
watch(() => route.hash, reveal);
// A row shown once the mode is known (`/role-mj`) opens then.
watch(gmRoleMode, () => nextTick(() => reveal(route.hash)));
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-discord-logo" aria-hidden="true"></i> Commandes Discord
  </h1>

  <div class="space-y-6">
    <p>
      QuestMaster propose des <strong>commandes slash</strong> utilisables directement dans le salon
      Discord de votre partie. Elles effectuent les mêmes actions que les boutons de la page de
      l'annonce, sans quitter Discord. Les réponses du bot ne sont visibles que par vous ; les
      effets (embed de signalement, annonce de session, notification) sont publiés dans le salon
      comme depuis le site.
    </p>

    <div class="alert text-sm" role="note">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span
        >Les commandes doivent être lancées <strong>dans le salon de la partie</strong> concernée
        (sauf <template v-for="(name, i) in anywhere" :key="name"
          ><template v-if="i">{{ i === anywhere.length - 1 && !staff ? " et " : ", " }}</template
          ><code>{{ name }}</code></template
        ><template v-if="staff"> et les commandes d'administration</template>, utilisables partout). Les dates s'écrivent au format
        <code>JJ/MM/AAAA HH:MM</code> (ex. <code>31/12/2026 20:30</code>) et les durées sous la
        forme <code>3h</code> ou <code>2h30</code>.</span
      >
    </div>

    <section aria-labelledby="players-heading" class="space-y-2">
      <h2 id="players-heading" class="font-bold text-xl mt-8">
        <i class="ph ph-user" aria-hidden="true"></i> Pour les joueur·euses
      </h2>

      <DiscordCommand
        name="info"
        summary="Affiche un résumé de la partie du salon."
        audience="player"
        :examples="['/info']"
      >
        Nom, lien de l'annonce, rôle (ou liste des joueur·euses), prochaine session et statut de la
        partie associée au salon.
      </DiscordCommand>

      <DiscordCommand
        name="signaler"
        args="message [motif] [personne] [session]"
        summary="Signale un problème aux admins."
        audience="player"
        scope="anywhere"
        :examples="[
          '/signaler message: Le lien FoundryVTT ne fonctionne plus',
          '/signaler message: Absent·e sans prévenir motif: Joueur·euse absent·e personne: @Jadow session: 05/12/2026 20:30',
        ]"
      >
        Utilisable partout. Dans le salon d'une partie, le signalement référence la partie (réservé
        aux MJ, admins et joueur·euses inscrit·es), comme le bouton « Signaler » de la page de
        l'annonce. Le motif reprend ses modèles (problème avec le MJ, absence, retards…) ; la
        personne doit être le·a MJ ou un·e joueur·euse de la partie, la session l'une des siennes.
        Ailleurs, votre nom, votre message, le motif et la personne sont transmis aux admins.
      </DiscordCommand>

      <DiscordCommand
        name="aide"
        args="question"
        summary="Cherche une réponse dans l'aide du Club : la FAQ et le guide de QuestMaster."
        audience="player"
        scope="anywhere"
        :examples="['/aide question: comment s\'inscrire à une partie']"
      >
        Utilisable partout. Le bot vous montre la meilleure réponse, en entier, et quelques autres à lire sur
        <RouterLink to="/aide/">l'aide de QuestMaster</RouterLink>. Une question sans réponse est transmise aux
        admins, sans votre nom, pour compléter l'aide.
      </DiscordCommand>

      <DiscordCommand
        name="badges"
        args="[membre]"
        summary="Affiche les badges d'un membre (les vôtres par défaut)."
        audience="player"
        scope="anywhere"
        :examples="['/badges', '/badges membre: @Loulou']"
      >
        Fonctionne dans n'importe quel salon. Sans paramètre, affiche vos propres badges.
      </DiscordCommand>

      <DiscordCommand
        name="mon-agenda"
        summary="Affiche vos prochaines sessions."
        audience="player"
        scope="anywhere"
        :examples="['/mon-agenda']"
      >
        Fonctionne dans n'importe quel salon. Liste vos sessions à venir — MJ, joueur·euse et
        spectateur·ice (parties suivies) confondues, mêmes données que le panneau « Mon agenda » du
        site.
      </DiscordCommand>

      <DiscordCommand
        v-if="membersAsk"
        name="role-mj"
        :summary="
          gmRoleMode === 'self_service'
            ? 'Prend le rôle MJ, nécessaire pour proposer des parties.'
            : 'Demande le rôle MJ, nécessaire pour proposer des parties.'
        "
        audience="player"
        scope="anywhere"
        :examples="['/role-mj']"
      >
        Il faut déjà avoir le rôle joueur·euse.
        <template v-if="gmRoleMode === 'self_service'">Vous recevez le rôle tout de suite.</template>
        <template v-else>Les admins reçoivent votre demande et vous répondent.</template>
      </DiscordCommand>
    </section>

    <section v-if="gm" aria-labelledby="gms-heading" class="space-y-2">
      <h2 id="gms-heading" class="font-bold text-xl mt-8">
        <i class="ph ph-crown" aria-hidden="true"></i> Pour les MJs
      </h2>

      <DiscordCommand
        name="notifier"
        args="message"
        summary="Notifie les joueur·euses de la partie."
        audience="gm"
        :examples="['/notifier message: Pensez à préparer vos fiches pour samedi !']"
      >
        Publie votre message dans le salon en mentionnant les joueur·euses de la partie.
      </DiscordCommand>

      <DiscordCommand
        name="ajouter-session"
        args="debut [duree] [fin]"
        summary="Ajoute une session de jeu."
        audience="gm"
        :examples="[
          '/ajouter-session debut: 31/12/2026 20:30',
          '/ajouter-session debut: 31/12/2026 20:30 duree: 2h30',
          '/ajouter-session debut: 31/12/2026 20:30 fin: 31/12/2026 23:30',
        ]"
      >
        La session est créée et annoncée dans le salon. Sans <code>duree</code> ni <code>fin</code>,
        la durée de session configurée pour la partie est utilisée ; <code>fin</code> est
        prioritaire sur <code>duree</code>.
      </DiscordCommand>

      <DiscordCommand
        name="editer-session"
        args="debut nouveau_debut [duree] [nouvelle_fin]"
        summary="Déplace une session existante."
        audience="gm"
        :examples="[
          '/editer-session debut: 31/12/2026 20:30 nouveau_debut: 02/01/2027 20:30',
          '/editer-session debut: 31/12/2026 20:30 nouveau_debut: 02/01/2027 20:30 duree: 4h',
        ]"
      >
        La session est identifiée par sa date de début actuelle (<code>debut</code>). Sans
        <code>duree</code> ni <code>nouvelle_fin</code>, sa durée actuelle est conservée.
      </DiscordCommand>

      <DiscordCommand
        name="supprimer-session"
        args="debut"
        summary="Supprime une session."
        audience="gm"
        :examples="['/supprimer-session debut: 31/12/2026 20:30']"
      >
        La session qui commence à cette date est supprimée et l'annulation est annoncée dans le
        salon.
      </DiscordCommand>

      <DiscordCommand
        name="inscrire"
        args="membre"
        summary="Inscrit un·e joueur·euse à la partie."
        audience="gm"
        :examples="['/inscrire membre: @Riri']"
      >
        Équivalent de la page de gestion des joueur·euses : le membre est ajouté à la partie et
        reçoit l'accès au salon. Le membre doit avoir le rôle joueur·euse sur le Discord.
      </DiscordCommand>

      <DiscordCommand
        name="desinscrire"
        args="membre"
        summary="Désinscrit un·e joueur·euse de la partie."
        audience="gm"
        :examples="['/desinscrire membre: @Fifi']"
      >
        Le membre est retiré de la liste des joueur·euses et perd l'accès au salon.
      </DiscordCommand>

      <DiscordCommand
        name="ouvrir"
        summary="Rouvre les inscriptions de l'annonce."
        audience="gm"
        :examples="['/ouvrir']"
      >
        Repasse une annonce fermée au statut « ouverte » et met à jour son embed d'annonce.
      </DiscordCommand>

      <DiscordCommand
        name="fermer"
        summary="Ferme les inscriptions de l'annonce."
        audience="gm"
        :examples="['/fermer']"
      >
        Passe une annonce ouverte au statut « fermée » et met à jour son embed d'annonce.
      </DiscordCommand>

      <DiscordCommand
        name="publier"
        summary="Publie l'annonce de la partie si elle ne l'est pas encore."
        audience="gm"
        :examples="['/publier']"
      >
        Utile après une publication silencieuse : publie l'embed d'annonce de la partie du salon, une
        fois ses inscriptions ouvertes (<code>/ouvrir</code>). Un brouillon sans salon Discord se publie depuis le site.
      </DiscordCommand>

      <DiscordCommand
        name="pause"
        args="[jusquau]"
        summary="Met la campagne en pause."
        audience="gm"
        :examples="['/pause', '/pause jusquau: 31/01/2027']"
      >
        Plus aucun rappel de session n'est envoyé. Un message l'annonce dans le salon, avec un bouton
        pour reprendre. Avec <code>jusquau</code>, la campagne reprend d'elle-même ce jour-là, à 9 h ;
        relancez la commande pour changer la date. Les inscriptions et les sessions prévues ne
        changent pas.
      </DiscordCommand>

      <DiscordCommand
        name="reprendre"
        summary="Reprend la campagne en pause."
        audience="gm"
        :examples="['/reprendre']"
      >
        Équivalent du bouton « Reprendre la campagne » du message de pause : les rappels de session
        repartent et la reprise est annoncée dans le salon.
      </DiscordCommand>
    </section>

    <section v-if="staff" aria-labelledby="admins-heading" class="space-y-2">
      <h2 id="admins-heading" class="font-bold text-xl mt-8">
        <i class="ph ph-shield-star" aria-hidden="true"></i> Pour les admins
      </h2>

      <DiscordCommand
        name="avertir"
        args="membre raison [gravite] [article] [lien]"
        summary="Enregistre une infraction pour un membre."
        audience="admin"
        scope="anywhere"
        :examples="[
          '/avertir membre: @Loulou raison: Spam dans #général',
          '/avertir membre: @Loulou raison: Récidive gravite: Avertissement article: Article 3',
        ]"
      >
        Équivalent de la page d'administration « Modération » : l'infraction est enregistrée dans
        QuestMaster (rien n'est publié et le membre n'est pas notifié). Sans <code>gravite</code>,
        un rappel à l'ordre est enregistré ; la gravité <code>Note</code> conserve une information
        utile sans constituer une infraction. <code>article</code> et <code>lien</code> (vers le
        post de modération) sont optionnels.
      </DiscordCommand>

      <DiscordCommand
        name="infractions"
        args="membre"
        summary="Liste les infractions d'un membre."
        audience="admin"
        scope="anywhere"
        :examples="['/infractions membre: @Loulou']"
      >
        Affiche l'historique des infractions du membre (de la plus récente à la plus ancienne),
        visible uniquement par vous.
      </DiscordCommand>

      <DiscordCommand
        name="todo"
        args="titre [date_limite]"
        summary="Ajoute une tâche à la todo des admins."
        audience="admin"
        scope="anywhere"
        :examples="[
          '/todo titre: Renommer le salon de la convention',
          '/todo titre: Archiver les salons finis date_limite: 15/01/2027',
        ]"
      >
        La tâche est créée sur la page d'administration « À faire » et postée dans le salon des
        admins, avec des boutons pour la prendre, la terminer ou la commenter. Les sous-tâches
        s'ajoutent depuis QuestMaster.
      </DiscordCommand>

      <DiscordCommand
        name="decision"
        summary="Demande une décision aux admins, par un vote."
        audience="admin"
        scope="anywhere"
        :examples="['/decision']"
      >
        Un formulaire demande le sujet, ce qui est décidé, le lien d'un message et la fin du vote (3 jours par
        défaut, entre 24 heures et 30 jours). Le vote est posté dans le salon des décisions : Pour, Contre ou NSPP, à
        changer jusqu'à la fin ; les noms sont visibles. La majorité demandée (2/3 par défaut), le minimum de votes
        Pour ou Contre (3 par défaut) et la clôture dès que tous les admins ont voté se règlent dans
        l'administration. Vous seul·e pouvez clore votre vote plus tôt ou l'annuler. Une décision se demande aussi
        depuis Administration › Décisions, où tout admin peut la modifier pendant le vote, puis en corriger les votes une fois clos, en disant pourquoi.
      </DiscordCommand>

      <DiscordCommand
        name="projet"
        summary="Crée un projet des admins, ou fait suivre le post du forum où vous êtes."
        audience="admin"
        scope="anywhere"
        :examples="['/projet']"
      >
        Ailleurs que dans le forum des projets, un formulaire demande le titre, le type, le premier message et
        l'échéance : le bot ouvre le post du projet, avec ses étiquettes de type et de statut. Lancée dans un post du
        forum, la commande le fait suivre dans QuestMaster au lieu d'en ouvrir un. « Je le porte » vous en confie le
        suivi. Le reste se règle sur la page d'administration « Projets ».
      </DiscordCommand>

      <DiscordCommand
        name="accueillir"
        args="membre tranche"
        summary="Accueille un nouveau membre : rôle joueur et tranche d'âge."
        audience="admin"
        scope="anywhere"
        :examples="[
          '/accueillir membre: @Loulou tranche: 18 ans et plus',
          '/accueillir membre: 123456789012345678 tranche: 15-17 ans',
        ]"
      >
        Pour les admins et les personnes qui ont le droit « Accueillir les membres ». Le bot ne poste rien :
        écrivez vous-même votre message de bienvenue. La tranche se lit dans la présentation du membre et reste
        privée. Pour un·e 15-17 ans, le salon « téléphone rouge » s'ouvre aussi : prévenez la personne en message
        privé. À ses 18 ans, relancez la commande avec l'autre tranche. Depuis sa présentation, « Accueillir » dans
        le menu du message fait de même.
      </DiscordCommand>

      <DiscordCommand
        name="role-mj"
        args="membre"
        summary="Donne le rôle MJ à un membre."
        audience="admin"
        scope="anywhere"
        :anchor="membersAsk ? 'commande-role-mj-membre' : undefined"
        :examples="['/role-mj membre: @Loulou', '/role-mj membre: 123456789012345678']"
      >
        Pour les admins et les personnes qui ont le droit « Donner le rôle MJ ». Le membre doit déjà avoir le rôle
        joueur·euse.
        <template v-if="membersAsk">Les membres peuvent aussi le demander eux-mêmes, d'après le réglage du club.</template>
        <template v-else
          >D'après le réglage du club, seul le staff donne le rôle : un membre qui lance <code>/role-mj</code> est
          invité à écrire aux admins.</template
        >
      </DiscordCommand>

      <DiscordCommand
        name="Ajouter à la todo"
        args="menu d'un message"
        summary="Fait une tâche du message d'un membre."
        audience="admin"
        scope="anywhere"
        in-menu
        :examples="['Clic droit sur le message (appui long sur téléphone) › Applications › Ajouter à la todo']"
      >
        Un formulaire propose le titre d'après le message, et les sous-tâches si un modèle reconnaît la
        demande, à compléter d'une date limite. Le message est cité dans la tâche. Un message ne donne qu'une seule tâche. Le bot y met 👀 quand quelqu'un
        prend la tâche, puis y répond quand elle est terminée, avec le message ou le GIF de l'admin.
      </DiscordCommand>

      <DiscordCommand
        name="Accueillir"
        args="menu d'un message"
        summary="Accueille l'auteur·ice du message : rôle joueur et tranche d'âge."
        audience="admin"
        scope="anywhere"
        in-menu
        :examples="['Clic droit sur sa présentation (appui long sur téléphone) › Applications › Accueillir']"
      >
        Comme <code>/accueillir</code>, sans taper son nom : un formulaire propose l'auteur·ice du message et
        demande la tranche d'âge lue dans sa présentation. Pour les admins et les personnes qui ont le droit
        « Accueillir les membres ». Le bot ne poste rien : écrivez vous-même votre message de bienvenue.
      </DiscordCommand>
    </section>

    <p>
      Si une commande est lancée dans un salon qui n'est pas associé à une partie, le bot répond «
      Ce salon n'est pas associé à une partie. ». Cette page ne montre que les commandes de votre rôle ; les
      commandes réservées aux MJ ou aux admins sont refusées poliment aux autres membres — aucune action
      n'est effectuée.
    </p>
  </div>
</template>
