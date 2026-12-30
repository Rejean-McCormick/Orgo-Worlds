# Orgo Worlds

Orgo Worlds fournit le contexte des Worlds et des packs de scénarios à Orgo. Koali supervise son API comme service headless et présente le contexte Worlds dans l'interface Orgo. Le [contrat Koali](koali.integration.json) définit le démarrage et la sonde locale `/api/runtime`.

## Développement local

Avec les dépendances du dépôt déjà installées, lancer `npm run dev:api` pour l'API et `npm run validate` pour les contrôles de packs et du Tandem autonome. `npm run dev:web` ouvre le client de développement autonome. Les commandes et leurs paramètres sont définis dans [package.json](package.json).

- [Architecture et limites des Worlds](docs/Technical-Reference/Worlds/00_CANONICAL_SPEC.md)
- [Contrat de revue pédagogique P2](docs/TANDEM_EDUCATION_P2_REVIEW_ONLY.md) et [autorité World P3](docs/TANDEM_EDUCATION_P3_WORLD_AUTHORITY.md)
- [Scénario Fakeplant et préconditions](FAKEPLANT_LIRE_MOI.md)
- [Consignes de contribution IA](AGENTS.md) et [index IA](docs/ai/INDEX.md)

Les scénarios de démonstration utilisent des données synthétiques. Pour une opération de classe réelle, appliquer les contrôles du World, de l'identité et de l'autorité propriétaire. Orgo conserve l'autorité sur les effets métier.
