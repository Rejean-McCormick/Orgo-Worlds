<!-- koa-multilingual-v6-20261129:begin -->
> **Référence de développement multilingue :** [Architecture multilingue du dépôt](../MULTILINGUE_ARCHITECTURE.md). Elle décrit le fonctionnement cible achevé et prévaut sur les anciennes orientations linguistiques. Les [adaptations et vérifications du code](../CODE_A_METTRE_A_JOUR_MULTILINGUE.md) sont suivies séparément. Les états de version, preuves historiques, verrous et contrats d’exécution propriétaires restent inchangés.
<!-- koa-multilingual-v6-20261129:end -->

<!-- kOA Doc Server · Docs IA · lot 03 · projet : Orgo_Worlds · proposition dérivée à valider -->
# Navigation IA — Orgo_Worlds

## Utiliser le dépôt actuel

| Tâche | Point d'entrée et vérification |
| --- | --- |
| Ouvrir le service local | Depuis la racine, avec les dépendances du verrou installées, utiliser `npm run dev:api`. Le [contrat Koali](../../koali.integration.json) expose par défaut `GET http://127.0.0.1:21113/api/runtime` et attend HTTP 200. En profil Koali, relever le port effectivement résolu. Le client de développement autonome se lance avec `npm run dev:web` et utilise le port 21112. |
| Lire le contexte d'un World | Consulter le [contrôleur](../../apps/api/src/orgo/adapters/inbound/http/worlds.controller.ts) pour les routes `GET /api/control/worlds`, le détail, les releases et les memberships. Utiliser le contexte et les droits du profil testé. Un résultat sur `/api/runtime` établit la disponibilité du service et ne vérifie pas l'accès à un World donné. |
| Valider un pack ou le runtime | Utiliser `npm run validate` pour le contrôle des packs et le Tandem autonome. Pour un changement d'isolation à l'exécution, choisir `npm run test:tandem-runtime`. Voir les [scripts](../../package.json) pour le détail des suites. |
| Préparer FakePlant | Le [guide du pack](../../world-packs/fakeplant/README.md) décrit `validate-all` et `plan` en lecture seule. Vérifier le checkout Orgo et le World visés. `inject --apply` crée un Case et une Task dans Orgo et exige une cible de test isolée et un accord explicite. Les créations, promotions, modifications d'affiliation et archivages via l'API de contrôle modifient aussi l'état. |

Relever la révision, le profil, le World, la commande ou la sonde et le résultat observé. Les preuves de pack, de démarrage local et d'effet Orgo couvrent des étapes différentes.

## Repères de la capture du 20 novembre 2026

**Objet constaté :** Packs de mondes et simulations pour Orgo, dont FakePlant et scénarios éducatifs.

**Frontière de responsabilité :** Les packs sont des données/scénarios; Orgo détient les effets opérationnels et la séparation avec les Kristals de référence.

**Source :** `SmartDump_20261120_221507.zip` → `Orgo_Worlds_Code_snapshot.zip` (20 novembre 2026). Le chemin Windows est une déclaration de snapshot, pas une vérification de l'état actuel.

**Statut :** Documentation de navigation dérivée de sources propriétaires, à revoir. Ce document ne vaut ni profil d'ingénierie mesuré, ni certification, ni permission d'exécution.

## Ordre de lecture — fichiers réellement présents dans la capture

1. [`docs/TANDEM_EDU_P6_P12_BRIDGE_CONTRACT.md`](../../docs/TANDEM_EDU_P6_P12_BRIDGE_CONTRACT.md) — SHA-256 `54b653fab02175d5…` dans la capture.
2. [`docs/Technical-Reference/Worlds/03_ARCHITECTURE.md`](../../docs/Technical-Reference/Worlds/03_ARCHITECTURE.md) — SHA-256 `a429ea2153195ec1…` dans la capture.
3. [`fakeplant/README.md`](../../fakeplant/README.md) — SHA-256 `347243109f6f5454…` dans la capture.
4. [`package.json`](../../package.json) — SHA-256 `acfcd74d63d6d6f4…` dans la capture.

## Parcours recommandé pour une intervention assistée par IA

1. Identifier la question, le sous-système concerné et les responsabilités du propriétaire.
2. Lire les documents ci-dessus **dans cet ordre**; consulter les contrats et consignes propriétaires plus récents si le checkout a évolué.
3. Choisir un monde et son manifest, vérifier droits et données synthétiques, qualifier les tests d’isolement avant de proposer une projection.
4. Établir les vérifications effectivement disponibles dans la révision locale, consigner les résultats et ne conclure qu'à l'intérieur du périmètre couvert.
5. Proposer les changements; demander une décision explicite avant toute écriture à effet, déploiement, publication ou promotion de preuves.

## Risque propre à ce dépôt

Ne pas copier une fixture FakePlant comme base réelle ni confondre identité de démonstration avec connexion ou IdP partagé.

## Compléments

- [`AI_CONTEXT.md`](AI_CONTEXT.md) : règles de travail et frontières de confiance.
- `AGENTS.md` : s'il existe déjà chez le propriétaire, ses consignes priment sur ces propositions; sinon l'overlay peut en ajouter un sans remplacement.
- `PROFIL_INGENIERIE.md` : optionnel, uniquement après exécution réelle de RepoSurveyor sur un dépôt local et accord explicite pour sa copie.
- Le Framework Kristal v11 est un standard documentaire **facultatif** : lire le profil réellement verrouillé, sans imposer de migration.
