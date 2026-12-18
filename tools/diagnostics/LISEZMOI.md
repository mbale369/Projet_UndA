# Diagnostic UndA sur le PC HP

Ce dossier sert à comprendre et à débloquer UndA sur le PC HP.
Machine débranchée. Fermer UndA et UGS avant de continuer.

## 1. Mettre UndA à jour vers 1.3.4 (recommandé)

Depuis le dossier de la clé qui contient `UndA-1.3.4-Lubuntu-FIKA.zip` :

```sh
unzip -q UndA-1.3.4-Lubuntu-FIKA.zip -d ~/UndA-1.3.4
cd ~/UndA-1.3.4/UndA-1.3.4-Lubuntu-FIKA
sha256sum -c --quiet SHA256SUMS
sh install.sh --upgrade
~/.local/bin/unda --doctor
```

Si `--upgrade` refuse (installation modifiée), mettre les deux lanceurs de côté puis installer :

```sh
mv ~/.local/bin/unda ~/.local/bin/unda.ancien
mv ~/.local/share/applications/unda.desktop ~/.local/share/applications/unda.desktop.ancien
sh install.sh
~/.local/bin/unda --doctor
```

Le diagnostic doit afficher `UndA 1.3.4` et `UndA installation · OK`.

## 2. Diagnostic et correction en une commande

Ouvrir un terminal dans `UndA-diagnostic`, puis lancer :

```sh
sh unda-diagnostic.sh
```

Cette commande :
1. collecte le diagnostic dans `unda-diagnostic.txt`, à côté du script sur la clé ;
2. met `touchPlateThickness` à 0 et retire l’ancien champ `autoLevelProbeZeroHeight`
   du profil UGS, sans ouvrir UGS ;
3. teste la préparation UndA et affiche le résultat selon la version active.

Le fichier `unda-diagnostic.txt` est écrit directement dans ce dossier, sur la clé USB.
Si la clé est en lecture seule, il se replie sur `~/unda-diagnostic.txt`.

Débrancher proprement la clé après le message de fin, puis la rapporter sur le PC
de préparation.

## Correction seule

```sh
sh corriger-epaisseur-sonde.sh
```

Elle refuse si UGS ou Java est actif, sauvegarde le profil dans
`~/.ugs/backups/UndA/`, met `touchPlateThickness` à 0, retire l’ancien
`autoLevelProbeZeroHeight` s’il vaut 0, puis relit pour vérifier.
Aucun autre réglage n’est modifié. Aucun accès série ni lancement d’UGS.

## Ce que contient le diagnostic

- version réellement lancée par `~/.local/bin/unda` et versions installées ;
- empreintes SHA-256 de `bridge.py`, `ugs.py`, `__init__.py` ;
- entrée de menu et fichiers qui mentionnent UndA ;
- recherche du message « Le lancement a échoué » ;
- processus Java/UGS et détail du verrou `~/.ugsplatform/lock` ;
- réglages AutoLevel utiles, correction, puis test de préparation ;
- `unda --doctor` et état des deux dernières sessions.

Ne pas joindre `~/.ugs/UniversalGcodeSender.json` ni les mesures : ce n’est pas nécessaire.
