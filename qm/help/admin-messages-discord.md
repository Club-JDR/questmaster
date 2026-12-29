---
title: Comment envoyer un message Discord depuis QuestMaster ?
summary: **Messages Discord** (`/admin/discord/`) compose un message pour un salon du serveur : du texte, jusqu'à 10 embeds et 5 boutons-liens, avec un aperçu. Il reste modifiable et supprimable depuis QuestMaster.
category: Communication
audience: admin
link: /admin/discord/
order: 10
wordings:
  - poster un message
  - embed
  - annonce discord
  - choisir un salon
  - salons des personnes déléguées
  - délégué
related:
  - admin-site
  - admin-file-discord
---
**Le salon** se choisit parmi les salons textuels du serveur, rangés par catégorie, sauf ceux des parties. Un salon créé à l'instant n'y est pas encore : **Relire**, sous le choix, relit les salons sur Discord (moins d'une minute). Le bot doit pouvoir voir le salon et y écrire.

**Les personnes déléguées** (qui ont « Envoyer des messages Discord » sans être admin) n'écrivent que dans les salons que les admins ont cochés : bouton **Salons des personnes déléguées**, en haut de la page, visible des admins seulement. La même liste borne les salons où elles annoncent un article du site.

**Composer :** choisissez le salon, écrivez le texte et ajoutez des embeds (titre, description, couleur, pied, image) et des boutons-liens (texte et adresse). Il faut au moins un texte ou un embed. L'aperçu se met à jour pendant la saisie.

**Modifier** met à jour le message sur Discord. Changer de salon le renvoie dans le nouveau et supprime l'ancien. Un message reste modifiable dans son salon même si celui-ci n'est plus proposé.

**Supprimer** le retire de Discord et de la liste.

Si Discord refuse l'envoi, rien n'est enregistré : corrigez et renvoyez.

**La visite guidée** : le bouton **Visite guidée**, en haut de **Messages Discord**, fait le tour de la composition d'un message et des messages envoyés.
