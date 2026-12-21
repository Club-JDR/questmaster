---
title: Que faire quand un envoi Discord échoue ?
summary: **File d'envoi Discord** (`/admin/discord/tasks/`) montre ce que QuestMaster fait sur Discord (accès aux salons, annonces, sessions). Corrigez la cause d'un envoi en échec, puis **Réessayer** ou **Abandonner**.
category: Administrer QuestMaster
audience: admin
link: /admin/discord/tasks/
order: 60
wordings:
  - échec discord
  - tâche en échec
  - réessayer
  - salon pas créé
related:
  - admin-annonces
  - admin-todo
---
**Comment ça marche :** chaque action sur Discord attend dans la file et part en quelques secondes. Un échec est retenté (1 min, 5 min, 15 min, 1 h, puis toutes les 6 h, 8 fois). Une demande refusée par Discord (permission manquante…) passe en **Échec** tout de suite.

**Une alerte** arrive dans **À faire** quand un envoi est en échec, avec un lien vers cette page filtrée.

**Réessayer** remet l'envoi dans la file ; une publication reprend à la dernière étape réussie, et le ou la MJ retrouve ses 2 essais. **Abandonner** l'enlève.

Les envois terminés ou abandonnés sont effacés après 7 jours ; ceux en échec restent jusqu'à ce que vous les traitiez.
