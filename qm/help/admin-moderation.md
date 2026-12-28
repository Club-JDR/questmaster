---
title: Comment enregistrer une infraction ?
summary: Sur la fiche du membre dans **Modération** (`/admin/infractions/`), ou avec `/avertir` sur Discord. Choisissez l'article du règlement et le manquement : la sanction prévue par le tableau s'affiche, la gravité reste votre choix.
category: Modération
audience: admin
link: /admin/infractions/
order: 10
wordings:
  - avertir un membre
  - sanctionner
  - rappel à l'ordre
  - avertissement
  - historique de modération
  - post de modération
related:
  - admin-reglement
  - admin-todo
---
**Trois gravités :** **Note** (une information utile, pas une infraction), **Rappel à l'ordre** (par défaut) et **Avertissement**. Les avertissements comptent pour l'adhésion : un membre averti récemment ne peut pas adhérer (voir les paramètres).

**L'article** se choisit parmi le règlement en vigueur. L'infraction garde le texte de l'article tel qu'il était ce jour-là, même s'il change ensuite. **Le manquement** vient du tableau des sanctions de l'article : QuestMaster compte les infractions du membre pour ce manquement et ses avertissements, et propose la sanction prévue. C'est une proposition : vous choisissez la gravité, et vous agissez vous-même sur Discord (mise en sourdine, exclusion).

**Le post de modération** se choisit dans la liste : d'abord ceux du membre (ceux de ses tâches, puis ceux dont le titre porte son nom), puis les autres posts du forum, même ceux ouverts à la main. Le bot y écrit l'infraction (gravité, article, manquement, admin et raison) et corrige ce message si vous la modifiez, ou le retire si vous la supprimez. Un post ouvert à l'instant n'apparaît qu'après la relecture des salons Discord (au plus une heure, ou **Relire** dans les paramètres) ; **Autre lien…** garde un lien libre, sans message du bot. Ajoutez une date passée si vous reportez un fait ancien.

**Depuis une tâche :** sur une tâche qui a son post de modération, **Sanctionner** ouvre ce formulaire avec le membre, la tâche et son post déjà remplis. La tâche affiche ensuite l'infraction enregistrée.

**Rien n'est publié** pour le membre, qui n'est pas prévenu : prévenez-le vous-même. Sur Discord, `/avertir` enregistre une infraction et `/infractions` affiche l'historique d'un membre, visible par vous seul·e.

Un signalement (`/signaler`, bouton « Signaler ») arrive comme tâche dans **À faire**, avec un bouton vers la fiche de modération de la personne signalée.

**Les visites guidées :** le bouton **Visite guidée**, en haut de **Modération**, fait le tour du journal ; celui de la fiche d'un membre détaille l'enregistrement d'une infraction.
