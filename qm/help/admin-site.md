---
title: Comment modifier le site public ?
summary: Le groupe **Site** écrit le site du Club : l'accueil, les pages, les actualités et la médiathèque. Rédiger demande la permission « Rédiger le contenu du site », publier ou supprimer celle de « Publier ».
category: Communication
audience: admin
link: /admin/site/posts/
order: 20
wordings:
  - actualité
  - article du site
  - page du site
  - médiathèque
  - modèle d'article
related:
  - admin-messages-discord
  - admin-adhesions
---
**Accueil** (`/admin/site/home/`) : ses titres et textes ; un champ vidé revient au texte par défaut ; « Voir l'aperçu » montre la page sans enregistrer.

**Pages** : à `/<adresse>/`, avec un niveau de sous-pages, et une place dans le menu du site. **Actualités** : à `/actualites/<adresse>/`, avec un extrait, une image et une date (une date future les programme). Chaque contenu a ses réglages de référencement et un score calculé pendant la saisie. L'aperçu ouvre le brouillon sur le site.

**Modèles d'article** (`/admin/site/templates/`) : un nouvel article peut partir d'un modèle, rempli pour un mois (`{mois}`, `{parties_du_mois}`…). Le modèle mensuel donne chaque 1er du mois un brouillon sur le mois passé, et une tâche pour le relire ; il n'est jamais publié seul.

**Annoncer sur Discord :** la case de l'article le poste une fois en ligne.

**Changer l'adresse** d'un contenu publié crée une redirection ; les autres se gèrent dans `/admin/site/redirects/`.

**Médiathèque** (`/admin/media/`) : images et PDF, décrits pour l'accessibilité. Un fichier utilisé ne peut pas être supprimé.

**Les visites guidées** : le bouton **Visite guidée** fait le tour de l'accueil, des pages, des actualités et du formulaire d'une page ou d'une actualité.
