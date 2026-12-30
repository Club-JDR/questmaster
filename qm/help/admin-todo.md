---
title: Comment fonctionne la todo des admins ?
summary: Les tâches des admins sont sur **À faire** (`/admin/todo/`) et dans le salon des admins sur Discord, avec des boutons pour les prendre, les terminer ou les commenter. On en crée avec `/todo`, depuis le menu d'un message ou sur la page.
category: Tâches des admins
audience: admin
link: /admin/todo/
order: 10
wordings:
  - tâche admin
  - prendre une tâche
  - ajouter à la todo
  - modèle de tâche
  - rappel de tâche
  - post de modération
  - tâche liée à un projet
related:
  - admin-tableau-de-bord
  - admin-moderation
  - admin-projets
---
**Créer :** sur la page, avec `/todo titre: …` sur Discord, ou depuis le message d'un membre : clic droit (appui long sur téléphone) › **Applications** › **Ajouter à la todo**. Le message est cité dans la tâche. QuestMaster en crée aussi : signalements, envois Discord en échec, départ du serveur d'un·e MJ ou d'un·e joueur·euse d'une partie ouverte, demande du rôle MJ.

**Agir :** prenez la tâche, cochez les sous-tâches (le bouton **Sous-tâche** en ajoute une, le crayon d'une sous-tâche la renomme, sa croix la retire), commentez, terminez. Sur la page seulement : la modifier (le crayon), la rendre ou la reprendre à quelqu'un (menu **⋯**), la rouvrir. Qui l'a prise est en tête de sa carte (**Personne** tant qu'elle est à prendre) ; une tâche finie porte le badge **Terminée**. Le bot met 🗒️ sur le message du membre dès qu'il devient une tâche, puis 👀 quand quelqu'un la prend ; en la terminant, il propose de lui répondre (« Régler ma réponse » règle votre message ou votre GIF habituel).

**Modération :** sur Discord, une tâche née d'un message ou d'un signalement a un bouton **Ouvrir un post de modération**. Le bot ouvre un post dans le forum de modération (réservé aux admins : les témoins ne le voient pas), titré du préfixe des paramètres et du nom de la personne, avec son pseudo, son ID Discord et la tâche. Le lien du post s'ajoute à la tâche. Un seul post par tâche. Une fois le post ouvert, **Sanctionner** (sur la page comme dans le message) ouvre le formulaire d'infraction avec le membre et le post remplis ; l'infraction enregistrée s'affiche sur la tâche et le bot l'écrit dans le post.

**Projets :** une tâche créée depuis un projet (**Projets**, le **+** de « Tâches ») est l'une de ses étapes : elle porte un lien **Voir le projet**, sur la page comme dans son message, et le projet la place sur sa frise des échéances. Elle n'est postée dans le salon que si on coche **Poster dans #admin-todo** ; sinon sa carte dit **Hors de #admin-todo** et ses rappels vont dans le post du projet. Le crayon la poste ou l'en retire, et règle **Après…** : les tâches du projet qu'elle attend. Tant qu'une est ouverte, sa carte dit « Après … », elle n'est ni postée ni rappelée ; elle est postée quand la dernière est faite (son journal dit qui l'a débloquée). La terminer avant demande confirmation. Le bot écrit sa création et sa fin dans le post du projet ; la terminer, ou son retard, l'écrit dans son journal ; sa date limite ne dépasse pas l'échéance du projet (**Modifier** propose de la décaler) ; elle n'est pas rappelée tant que le projet est en attente, ni effacée au bout d'un an.

**Modèles** (`/admin/todo/modeles/`) : des mots-clés reconnus dans une demande ajoutent ses sous-tâches et parfois un bouton (créer le système demandé, ouvrir la fiche de modération).

**Rappels**, vers 10 h : deux jours avant la date limite, puis le lendemain si elle est passée ; sans date, après 7 jours sans changement. Le message remonte en bas du salon et mentionne la personne qui a la tâche, sinon le rôle admin.

Ne supprimez pas un message de tâche sur Discord : terminez la tâche. Les tâches terminées sont gardées 12 mois.

**La visite guidée** : le bouton **Visite guidée**, en haut de **À faire**, fait le tour de la page et d'une tâche.
