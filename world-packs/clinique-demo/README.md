# Clinique des Érables

Monde fictif compatible avec la structure `orgo.world.pack.v1`. Les trois checkpoints d’aperçu utilisent `orgo.scenario.v1`. Ils créent des cas d’aperçu. Le lanceur de la clinique gère les véritables relais entre les comptes de simulation au moyen des API Identity et Work d’Orgo.

## Jouer le monde

1. Démarrer Docker Desktop. Le lanceur PowerShell du pack démarre un projet Compose isolé, initialise l’organisation `clinique-demo` et crée six comptes locaux Orgo.
2. Ouvrir la console locale `http://127.0.0.1:21212`. Se connecter avec `admin@clinique.example.test` et le mot de passe indiqué par le lanceur. Choisir un scénario.
3. Dans des profils de navigateur séparés, ouvrir la console avec les identifiants du fichier `comptes-demo.json`. Les comptes sont également utilisables dans Orgo, sur le port 3100, avec l’organisation `clinique-demo`.
4. Le compte Accueil termine la première tâche. Actualiser la file du prochain compte. Une tâche est créée à chaque relais et affectée au compte qui a l’expertise requise.

| Scénario | Relais |
|---|---|
| CL-S01 | Accueil → soins infirmiers → médecin. L’examen disponible sur place rend son résultat fictif à la fin de l’acte. |
| CL-S02 | Accueil → autorisation du médecin → Lab Hopital → transmission séparée du résultat → revue du médecin. L’inventaire fictif redirige vers l’hôpital quand l’examen sur place est indisponible. |
| CL-S03 | Accueil → accompagnement → médecin → revue. L’accompagnement indisponible envoie directement la consultation au médecin de relève. Si l’accompagnement cesse, le médecin restreint peut transmettre la tâche à la relève. |

Pour CL-S03, la présence est attestée par les intervenants dans la simulation. Le compte restreint confirme la présence au début et à la fin de la consultation fictive. Les autres comptes ne voient pas ses tâches restreintes. Les salariés du monde disposent de la lecture dans Orgo. La console authentifiée applique la règle de collaboration et effectue la transition côté Orgo avec une raison qui identifie le compte qui l’a déclenchée. L’événement Orgo est signé par l’acteur de service de la simulation.

L’inventaire sert uniquement à choisir l’option simulée et à indiquer un délai fictif. Les données de résultat dans ce pack appartiennent à la simulation. Rattacher ces événements à un épisode du runtime MediKristal nécessitera son adaptateur.

## Files dans Kor

Le publieur facultatif maintient une surface `kor.surface/1.2` par sujet Kor. Il affiche les titres et l’état de la file Orgo affectée à ce compte. Il ne transmet ni dossier ni règle d’accompagnement. Une liaison est un choix explicite du déploiement, avec **un sujet et un jeton de publication par compte**. La lecture et les autorisations restent contrôlées par Kor et Orgo.

Les actions du scénario se font dans la console locale. Cette livraison ne suppose aucun binding Kor pour modifier le statut d’une tâche Orgo. Le profil `orgo.work.status.submit/1.1.0` existant ajoute un commentaire. Une connexion native Kor et l’apparition de la surface sur un téléphone doivent être exercées avec le service Kor du site.

Copier l’exemple depuis le pack, puis renseigner l’URL du service et les sujets correspondant aux comptes. Définir les variables de jeton dans le processus qui lance PowerShell. Les jetons sont lus en mémoire.

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\Installer-Clinique.ps1 -KorBindings C:\chemin\kor-bindings.json
```

Avec `-InstallerSeulement`, le script copie le pack dans Orgo Worlds. On peut ensuite voir son plan avec le CLI Worlds.

```powershell
Set-Location C:\mycode\Orgo\Orgo_Worlds
node tools/world-scenario/cli.mjs list
node tools/world-scenario/cli.mjs validate-all clinique-demo --orgo-root C:\mycode\Orgo\Orgo
node tools/world-scenario/cli.mjs plan clinique-demo CL-S01 --orgo-root C:\mycode\Orgo\Orgo
```
