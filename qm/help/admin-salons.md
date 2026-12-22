---
title: Comment gérer les catégories de salons Discord ?
summary: **Catégories (salons)** (`/admin/channels/`) gère les catégories Discord où sont rangés les salons de partie, 50 salons au plus chacune. QuestMaster en crée une nouvelle quand celles d'un type sont pleines.
category: Administrer QuestMaster
audience: admin
link: /admin/channels/
order: 40
wordings:
  - catégorie pleine
  - salons de partie
  - recompter les salons
related:
  - admin-file-discord
  - admin-parametres
---
**Créer** fait une vraie catégorie sur Discord, nommée d'après le modèle du type (one-shot ou campagne) et un numéro.

**Recompter les salons** corrige le nombre de salons de chaque catégorie d'après Discord. « Presque pleine » signale celles qui atteignent le seuil.

**Modifier ou retirer** corrige le type ou le nombre d'une catégorie, ou arrête de la suivre (elle reste sur Discord).

**Paramètres des catégories**, en bas de page : le seuil de remplissage et le modèle de nom de chaque type (avec `{n}` pour le numéro). Chaque jour, QuestMaster recompte et crée une catégorie quand toutes celles d'un type ont atteint le seuil.

**La visite guidée** : le bouton **Visite guidée**, en haut de la page, en fait le tour, des catégories suivies à leur création automatique.
