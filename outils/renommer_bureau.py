#!/usr/bin/env python3
# outils/renommer_bureau.py
"""Transforme une copie des sources de NetBird en Souterrain (Windows, Mac, Linux).

Usage : renommer_bureau.py <dossier netbird> <compte/depot GitHub>
"""
import json
import pathlib
import re
import shutil
import sys

from commun import (COMMANDE, IDENTIFIANT, NOM, RACINE, remplacer,
                    remplacer_corps, renommer_texte)

# Dossiers dont les textes sont renommés. Le reste (pare-feu, chiffrement, SSH,
# échanges avec le serveur) garde ses noms internes, invisibles à l'écran.
DOSSIERS = [
    "client/cmd", "client/configs", "client/server", "client/status", "client/ui",
    "client/internal/auth", "client/internal/daemonaddr", "client/internal/debug",
    "client/internal/elevate", "client/internal/profilemanager",
    "client/internal/updater/installer",
]
FICHIERS = [
    "client/internal/connect.go", "client/internal/session.go",
    "client/internal/engine_certposture.go", "client/internal/updater/manager.go",
    "client/internal/ipcauth/privileged.go", "client/internal/certproof/keychain_darwin.go",
]
EXCLUS = ("client/cmd/signer/", "client/cmd/kubernetes.go")

# Chaînes, commentaires et caractères Go, dans l'ordre où ils apparaissent.
JETONS = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|`[^`]*`|\'(?:[^\'\\\n]|\\.)+\'', re.S)


def renommer_go(source, seulement_chemins=False):
    def un(m):
        t = m.group(0)
        if t[0] not in '"`':
            return t  # commentaires (dont //go:embed) et caractères : intacts
        if seulement_chemins:
            return re.sub(r"(/var/(?:run|lib|log|db)/|/etc/|npipe://)netbird", rf"\1{COMMANDE}", t)
        return renommer_texte(t)
    return JETONS.sub(un, source)


def fichiers_go(src):
    vus = set()
    for d in DOSSIERS:
        vus.update((src / d).rglob("*.go"))
    vus.update(src / f for f in FICHIERS)
    for f in sorted(vus):
        rel = f.relative_to(src).as_posix()
        if not f.name.endswith(("_test.go", ".pb.go", ".pb.gw.go")) and not rel.startswith(EXCLUS):
            yield f


def textes_go(src):
    renommes = set()
    for f in fichiers_go(src):
        avant = f.read_text(encoding="utf-8")
        apres = renommer_go(avant)
        renommes.add(f)
        if apres != avant:
            f.write_text(apres, encoding="utf-8")
    # Partout ailleurs : seulement les chemins partagés (socket, réglages, journaux).
    for f in (src / "client").rglob("*.go"):
        if f in renommes or f.name.endswith("_test.go"):
            continue
        avant = f.read_text(encoding="utf-8")
        apres = renommer_go(avant, seulement_chemins=True)
        if apres != avant:
            f.write_text(apres, encoding="utf-8")


def traductions(src):
    for f in (src / "client/ui/i18n/locales").glob("*/common.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for cle, v in d.items():
            # L'envoi d'un rapport part vraiment chez NetBird : on le dit tel quel.
            if "troubleshooting" in cle and ("upload" in cle.lower()):
                continue
            if cle.endswith("about.copyright"):
                v["message"] += f" {NOM} : version modifiée."
                continue
            v["message"] = renommer_texte(v["message"])
        f.write_text(json.dumps(d, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")


def interface(src, depot):
    ui = src / "client/ui/frontend"
    pages = f"https://github.com/{depot}/releases"
    remplacer(ui / "src/modules/auto-update/UpdateVersionCard.tsx",
              ("https://github.com/netbirdio/netbird/releases", pages))
    remplacer(ui / "src/components/empty-state/DaemonOutdatedOverlay.tsx",
              ("https://github.com/netbirdio/netbird/releases/latest", pages + "/latest"),
              ("https://pkgs.netbird.io/releases/rc", pages))
    remplacer(ui / "src/modules/settings/SettingsAbout.tsx",
              ('"https://github.com/netbirdio/netbird"', f'"https://github.com/{depot}"'))
    index = ui / "index.html"
    index.write_text(renommer_texte(index.read_text(encoding="utf-8")), encoding="utf-8")

    # Palette orange → turquoise (les noms de classes CSS restent, c'est interne).
    teintes = {"50": "#effcfa", "100": "#d3f7f2", "150": "#bcf1ea", "200": "#a6ebe2",
               "300": "#5fd6cb", "400": "#1fb5ab", "500": "#14a39a", "600": "#0f8a83",
               "700": "#0e6f6b", "800": "#0f5755", "900": "#0e4443", "950": "#052727"}
    css = ui / "src/globals.css"
    s = css.read_text(encoding="utf-8")
    for n, c in teintes.items():
        s = re.sub(rf"(--color-netbird-{n}: )#\w+", rf"\g<1>{c}", s)
    s = re.sub(r"(--color-netbird: )#\w+", r"\g<1>#1fb5ab", s)
    s = s.replace("#e55311", "#0f8a83").replace("#f68330", "#1fb5ab")
    css.write_text(s, encoding="utf-8")


def mise_a_jour(src, depot):
    """Branche le système de mise à jour signé sur le dépôt de Crix."""
    telech = f"https://github.com/{depot}/releases/download/v%version/"
    maj = src / "client/internal/updater"
    amont = "https://github.com/netbirdio/netbird/releases/download/v%version/"
    remplacer(maj / "installer/installer_run_windows.go",
              (amont + "netbird_installer_", telech + f"{COMMANDE}_installer_"))
    remplacer(maj / "installer/installer_run_darwin.go", (amont + "netbird_", telech + f"{COMMANDE}_"))
    remplacer(maj / "installer/repourl_prod.go",
              ("https://publickeys.netbird.io/artifact-signatures",
               f"https://raw.githubusercontent.com/{depot}/main/signatures"))
    remplacer(src / "version/update.go",
              ("https://pkgs.netbird.io/releases/latest/version",
               f"https://github.com/{depot}/releases/latest/download/version"))
    page = f"https://github.com/{depot}/releases/latest"
    remplacer(src / "version/url.go", ("https://app.netbird.io/install", page))
    remplacer(src / "version/url_windows.go", ("https://pkgs.netbird.io/windows/x64", page),
              ("https://pkgs.netbird.io/windows/arm64", page), ("Paths\\\\Netbird", f"Paths\\\\{NOM}"))
    remplacer(src / "version/url_darwin.go", ("https://pkgs.netbird.io/macos/amd64", page),
              ("https://pkgs.netbird.io/macos/arm64", page))

    # Seule la clé de Crix est acceptée : celle de NetBird est retirée.
    certs = maj / "reposign/certs"
    shutil.rmtree(certs)
    certs.mkdir()
    cle = RACINE / "cles/root-pub.pem"
    if not cle.is_file():
        raise SystemExit("ERREUR : cles/root-pub.pem absent. Lance d'abord initialiser.ps1.")
    shutil.copy(cle, certs / "root-pub.pem")

    # Toujours la dernière version, installée sans clic, quoi que dise le serveur :
    # il pourrait demander une version que ce dépôt n'a pas encore publiée.
    force = 'SetVersion("latest", true)'
    remplacer(src / "client/server/server.go",
              ("s.updateManager.SetNotificationsDisabled(s.checkUpdateNotificationsDisabled)\n",
               "s.updateManager.SetNotificationsDisabled(s.checkUpdateNotificationsDisabled)\n"
               f"\t\ts.updateManager.{force}\n"))
    remplacer_corps(
        src / "client/internal/engine.go",
        "func (e *Engine) handleAutoUpdateVersion(autoUpdateSettings *mgmProto.AutoUpdateSettings) {",
        f"\tif e.updateManager != nil {{\n\t\te.updateManager.{force}\n\t}}")
    remplacer_corps(maj / "manager.go", "func (m *Manager) ResetMode() {",
                    "\t// Souterrain : le mode « toujours à jour » survit aux reconnexions.")


def fichiers_annexes(src):
    for rel in ("client/manifest.xml", "client/ui/build/darwin/Info.plist",
                "client/ui/build/windows/wails.exe.manifest", "client/ui/build/windows/info.json"):
        f = src / rel
        if f.is_file():
            f.write_text(renommer_texte(f.read_text(encoding="utf-8")), encoding="utf-8")
    manquants = []
    for f in (RACINE / "marque/bureau").rglob("*"):
        if f.is_file():
            cible = src / f.relative_to(RACINE / "marque/bureau")
            if not cible.exists():
                manquants.append(str(cible))
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, cible)
    if manquants:
        print("ATTENTION, images que NetBird n'utilise plus :", *manquants, sep="\n  ")
    shutil.copytree(RACINE / "ajouts", src, dirs_exist_ok=True)


def verifier(src):
    """Dernier contrôle : tout le monde doit utiliser les mêmes chemins."""
    fautes = []
    interdits = re.compile(r"/var/run/netbird|npipe://netbird|/var/lib/netbird|/etc/netbird"
                           r"|io\.netbird\.client|NetBird\.app|pkgs\.netbird\.io/releases")
    for f in [*(src / "client").rglob("*.go"), *(src / "version").rglob("*.go")]:
        rel = f.relative_to(src).as_posix()
        if f.name.endswith("_test.go") or "/metrics/" in rel or "mdm/" in rel:
            continue
        for m in JETONS.finditer(f.read_text(encoding="utf-8")):
            if m.group(0)[0] in '"`' and interdits.search(m.group(0)):
                fautes.append(f"{rel} : {m.group(0)[:100]}")
    if fautes:
        raise SystemExit("ERREUR : noms d'origine restants :\n  " + "\n  ".join(fautes))


def main():
    if len(sys.argv) != 3 or not re.fullmatch(r"[\w.-]+/[\w.-]+", sys.argv[2]):
        sys.exit(__doc__)
    src, depot = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
    textes_go(src)
    mise_a_jour(src, depot)
    traductions(src)
    interface(src, depot)
    fichiers_annexes(src)
    verifier(src)
    print(f"Renommage terminé : {NOM} ({IDENTIFIANT}), mises à jour depuis {depot}.")


if __name__ == "__main__":
    main()
