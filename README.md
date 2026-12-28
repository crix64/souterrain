# Souterrain

Ton réseau privé chiffré, d'après NetBird : même programme, à ton nom, avec des mises à jour automatiques.

## Comment ça marche

Chaque nuit, GitHub regarde si NetBird a publié une version. Si oui, il la renomme, la compile,
l'installe sur de vraies machines Windows, Mac et Linux pour l'essayer, la signe et la publie ici.
Si une étape échoue, rien n'est publié et GitHub t'envoie un e-mail.

| Appareil | Mise à jour |
| --- | --- |
| PC Windows, MacBook | Automatique, en moins d'une heure après la publication |
| NAS, Raspberry Pi, Debian | Automatique, vers 4 h 20, avec retour à l'ancienne version si le service ne démarre pas |
| iPhone | Automatique par TestFlight |

Coût : 0 €. Le dépôt doit rester **public** : c'est ce qui rend GitHub Actions gratuit, et tes
appareils y téléchargent leurs mises à jour. Aucun secret n'y figure.

## 1. Mise en route (une seule fois, sur ton PC)

1. Décompresse le dossier, par exemple dans `Documents\souterrain`.
2. Ouvre PowerShell dans ce dossier et lance :

   ```powershell
   winget install Git.Git GitHub.cli
   ```

3. Ferme et rouvre PowerShell dans le dossier, puis :

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\initialiser.ps1
   ```

4. Copie `Documents\Souterrain-cles` sur une clé USB. **Ne publie jamais ce dossier.**

## 2. Installer sur tes appareils

Quand la première compilation est finie, tout est dans l'onglet **Releases**.

- **Windows** : lance `souterrain_installer_…_windows_amd64.exe`. Windows affiche « Éditeur inconnu » :
  *Informations complémentaires*, puis *Exécuter quand même*.
- **MacBook Intel** : ouvre `souterrain_…_darwin_amd64.pkg`. S'il est bloqué :
  *Réglages Système > Confidentialité et sécurité > Ouvrir quand même*.
- **Raspberry Pi, Debian, NAS Synology (DSM 7, en SSH)** :

  ```sh
  curl -fsSL https://github.com/crix64/souterrain/releases/latest/download/installer.sh | sudo sh
  sudo souterrain up
  ```

Désinstalle NetBird avant si tu l'avais déjà : les deux utilisent la même interface réseau.

La connexion s'ouvre sur la page de **NetBird Cloud** (offre gratuite) : c'est lui qui met tes appareils
en relation. Le trafic, lui, est chiffré de bout en bout entre eux. Pour un serveur à toi :
`souterrain up --management-url https://ton-serveur`.

## 3. Atteindre Home Assistant

HA OS ne permet pas d'installer Souterrain. Une autre machine sert de passerelle, de préférence le
gardien (Debian ou Raspberry Pi) plutôt que le NAS :

1. Installe Souterrain sur le gardien.
2. Dans le tableau de bord NetBird, *Networks* : crée un réseau et choisis le gardien comme *routing peer*.
3. Ajoute comme ressource l'adresse de Home Assistant seule, par exemple `192.168.1.20/32`.

N'ajoute pas tout `192.168.1.0/24` : beaucoup de box utilisent la même plage, et tu perdrais l'accès chez les autres.

## 4. iPhone (facultatif, à faire quand le reste marche)

1. Sur [developer.apple.com](https://developer.apple.com/account/resources/identifiers/list), crée le groupe
   `group.fr.crix64.souterrain`, puis trois identifiants d'appli :

   | Identifiant | Capacités à cocher |
   | --- | --- |
   | `fr.crix64.souterrain` | App Groups, Network Extensions, Access Wi-Fi Information |
   | `fr.crix64.souterrain.NetbirdNetworkExtension` | App Groups, Network Extensions |
   | `fr.crix64.souterrain.NetBirdWidgetExtension` | App Groups, Network Extensions |

   Pour chacun, associe le groupe ci-dessus à *App Groups*.
2. Dans App Store Connect, crée l'appli avec l'identifiant `fr.crix64.souterrain`. Dans *TestFlight*, crée un
   groupe de **testeurs internes** avec distribution automatique.
3. Dans *Utilisateurs et accès > Intégrations*, il te faut une clé API de rôle **Admin**.
4. Depuis PowerShell, dans le dossier :

   ```powershell
   gh secret set ASC_CLE_ID
   gh secret set ASC_EMETTEUR
   Get-Content -Raw .\AuthKey_XXXX.p8 | gh secret set ASC_CLE_P8
   gh workflow run iphone.yml
   ```

5. Apple demande pour chaque envoi si l'appli utilise un chiffrement « non exempté ». Tant que tu n'as pas
   répondu, l'appli reste bloquée dans TestFlight. Lis sa
   [notice](https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations),
   puis enregistre ta réponse une fois pour toutes : `gh variable set CHIFFREMENT_NON_EXEMPT --body oui` (ou `non`).

## Dépannage

| Problème | Solution |
| --- | --- |
| « Passage introuvable » dans Actions | NetBird a changé son code : il faut adapter `outils/`. Tes appareils gardent la version actuelle en attendant. |
| Recompiler la même version | Actions > Mise à jour automatique > *Run workflow*, coche *Recompiler* |
| Voir les mises à jour sous Linux | `sudo journalctl -u souterrain-maj` |
| Forcer une mise à jour sous Linux | `sudo souterrain-maj` |
| Journal Windows | `C:\ProgramData\Souterrain\client.log` |
| Après une grosse mise à jour de DSM, plus de service | Relance la commande d'installation |

**Décembre 2031** : la clé de signature expire (5 ans). Il faudra en créer une nouvelle avec la clé racine
gardée sur ta clé USB, sinon les mises à jour s'arrêteront.

**Si NetBird corrige une faille** et que la compilation échoue plusieurs jours, réinstalle le NetBird
officiel en attendant : c'est le seul vrai risque d'un clone.

## Modifier le logo

`pip install cairosvg pillow fonttools`, change les couleurs ou les formes en haut de `outils/icones.py`, puis
`python outils/icones.py chemin\vers\Poppins-Medium.ttf`.
