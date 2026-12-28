#!/usr/bin/env python3
# outils/renommer_iphone.py
"""Transforme une copie de l'appli iPhone de NetBird en Souterrain.

Usage : renommer_iphone.py <dossier ios-client>
"""
import json
import pathlib
import plistlib
import re
import shutil
import sys

from commun import CONFIG, IDENTIFIANT, NOM, RACINE

COULEURS = json.loads((RACINE / "marque/couleurs.json").read_text(encoding="utf-8"))
CIBLES = ("NetBird", "NetbirdKit", "NetbirdNetworkExtension", "NetBirdWidgetExtension")
# Le mot isolé seulement : NetBirdSDK, NetBirdAdapter… sont des noms de code.
MOT = re.compile(r"\bNet[Bb]ird\b(?!(?:['’]s)?\s(?:[Cc]loud|servers?)\b)")
CHAINE_SWIFT = re.compile(r'"(?:[^"\\\n]|\\.)*"')


def textes(src):
    """Textes affichés : dans le code et dans le catalogue de traductions.
    La même règle s'applique aux deux, car le texte anglais sert de clé."""
    def traduire(t):
        return t if re.search(r"rights reserved|io\.netbird|Firebase", t) else MOT.sub(NOM, t)

    for cible in CIBLES:
        for f in (src / cible).rglob("*.swift"):
            avant = f.read_text(encoding="utf-8")
            apres = CHAINE_SWIFT.sub(lambda m: traduire(m.group(0)), avant)
            if apres != avant:
                f.write_text(apres, encoding="utf-8")
        for f in (src / cible).rglob("*.xcstrings"):
            d = json.loads(f.read_text(encoding="utf-8"))
            d["strings"] = {traduire(k): _valeurs(v, traduire) for k, v in d["strings"].items()}
            f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _valeurs(noeud, f):
    if isinstance(noeud, dict):
        return {k: f(v) if k == "value" and isinstance(v, str) else _valeurs(v, f) for k, v in noeud.items()}
    return [_valeurs(v, f) for v in noeud] if isinstance(noeud, list) else noeud


def identifiants(src):
    """Identifiants de l'appli, de ses extensions et du groupe partagé."""
    projet = src / "NetBird.xcodeproj/project.pbxproj"
    s = projet.read_text(encoding="utf-8")
    s = s.replace("TA739QLA7A", CONFIG["equipe_apple"])
    s = re.sub(r"\bio\.netbird\.app\b", IDENTIFIANT, s)
    s = re.sub(r'(INFOPLIST_KEY_CFBundleDisplayName = )(?:NetBird|"NetBird")(;)', rf"\g<1>{NOM}\g<2>", s)
    s = re.sub(r'(INFOPLIST_KEY_NS\w+UsageDescription = "[^"]*")', lambda m: MOT.sub(NOM, m.group(1)), s)
    projet.write_text(s, encoding="utf-8")

    for cible in CIBLES:
        for f in (src / cible).rglob("*.swift"):
            avant = f.read_text(encoding="utf-8")
            apres = re.sub(r"\bio\.netbird\.app\b", IDENTIFIANT, avant)
            if apres != avant:
                f.write_text(apres, encoding="utf-8")
        for f in [*(src / cible).rglob("*.entitlements"), src / cible / "Info.plist"]:
            if f.is_file():
                d = plistlib.loads(f.read_bytes())
                d = json.loads(re.sub(r"\bio\.netbird\.app\b", IDENTIFIANT, json.dumps(d)))
                f.write_bytes(plistlib.dumps(d))

    # Seul le nom affiché change : « CFBundleURLSchemes » netbird reste, le SDK s'en sert.
    info = src / "NetBird/Info.plist"
    d = plistlib.loads(info.read_bytes())
    d["CFBundleDisplayName"] = NOM
    info.write_bytes(plistlib.dumps(d))


def images(src):
    for f in (RACINE / "marque/iphone").rglob("*"):
        if f.is_file():
            cible = src / f.relative_to(RACINE / "marque/iphone")
            if not cible.parent.is_dir():
                print("ATTENTION, image que NetBird n'utilise plus :", cible)
                continue
            shutil.copy(f, cible)

    # Symbole du centre de contrôle : même arche dans les 27 variantes du gabarit.
    # Unités du gabarit : la lettre fait environ 100 de haut, posée sur 0.
    formes = ["M-5 0V-52A48 48 0 0 1 91 -52V0H72V-52A29 29 0 0 0 14 -52V0Z",
              "M28 0V-50A15 15 0 0 1 58 -50V0Z"]
    for nom in ("netbird-logo", "netbird-logo-slash"):
        f = src / f"NetBirdWidgetExtension/Assets.xcassets/{nom}.symbolset/{nom}.svg"
        s = f.read_text(encoding="utf-8")
        s, n = re.subn(r'(<g transform="translate\(0 22\)">)<path d="[^"]*"/><path d="[^"]*"/><path d="[^"]*"/>',
                       lambda m: m.group(1) + "".join(f'<path d="{d}"/>' for d in formes), s)
        if n == 0:
            raise SystemExit(f"ERREUR : gabarit de symbole inattendu : {f}")
        f.write_text(s, encoding="utf-8")


def _rvb(hexa):
    return [round(int(hexa[i:i + 2], 16) / 255, 4) for i in (1, 3, 5)]


def animations(src):
    """Bouton de connexion : l'oiseau devient l'arche, l'orange devient turquoise."""
    principal, lumiere = _rvb(COULEURS["principal"]), _rvb(COULEURS["lumiere"])

    def recolorer(n):
        if isinstance(n, list):
            if len(n) in (3, 4) and all(isinstance(x, (int, float)) for x in n) and max(n) <= 1:
                r, v, b = n[:3]
                if r > 0.85 and 0.3 < v < 0.6 and b < 0.35:  # les deux oranges de NetBird
                    return principal + n[3:]
                return n
            return [recolorer(x) for x in n]
        if isinstance(n, dict):
            return {k: recolorer(v) if k in ("k", "s", "e", "c", "it", "shapes", "layers", "assets") else v
                    for k, v in n.items()}
        return n

    def contour(points, courbes):
        return {"ty": "sh", "nm": "arche", "hd": False, "ks": {"a": 0, "k": {
            "c": True, "v": points, "o": [c[0] for c in courbes], "i": [c[1] for c in courbes]}}}

    def demi_cercle(x, haut, bas, sens=1):
        """Côté gauche bas → arc → côté droit bas, centré sur 0."""
        k = 0.5523 * x
        return ([[-x, bas], [-x, haut], [0, haut - x], [x, haut], [x, bas]],
                [([0, 0], [0, 0]), ([0, -k], [0, 0]), ([k, 0], [-k, 0]), ([0, 0], [0, -k]), ([0, 0], [0, 0])])

    ext, ext_c = demi_cercle(36, 2, 38)
    inte, inte_c = demi_cercle(21, 2, 38)
    # Contour intérieur parcouru à l'envers, à la suite de l'extérieur.
    arche_v = ext + inte[::-1]
    arche_c = ext_c + [(i, o) for o, i in inte_c[::-1]]
    sortie_v, sortie_c = demi_cercle(11, 6, 38)

    def est_oiseau(couche):
        g = couche.get("shapes") or []
        return len(g) == 3 and all(x.get("ty") == "gr" for x in g) and \
            [sum(i.get("ty") == "sh" for i in x["it"]) for x in g] == [2, 1, 1]

    def redessiner(couche):
        centre = couche["ks"]["a"]["k"][:2]
        for groupe, (v, c) in zip(couche["shapes"], ((arche_v, arche_c), (sortie_v, sortie_c))):
            autres = [i for i in groupe["it"] if i["ty"] not in ("sh", "mm")]
            for i in autres:
                if i["ty"] == "tr":
                    i["p"]["k"], i["a"]["k"] = centre, [0, 0]
            groupe["it"] = [contour(v, c)] + autres
        couche["shapes"] = couche["shapes"][:2]

    total = 0
    for f in (src / "NetBird/Source/animations").glob("button-*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        couches = d["layers"] + [c for a in d.get("assets", []) for c in a.get("layers", [])]
        for couche in filter(est_oiseau, couches):
            redessiner(couche)
            total += 1
        d = recolorer(d)
        f.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
        # La sortie du tunnel prend la couleur chaude là où elle était colorée.
        d = json.loads(f.read_text(encoding="utf-8"))
        for couche in d["layers"] + [c for a in d.get("assets", []) for c in a.get("layers", [])]:
            if (couche.get("shapes") or [{}])[0].get("it", [{}])[0].get("nm") == "arche":
                texte = json.dumps(couche["shapes"][1])
                p = json.dumps(principal)[1:-1]
                couche["shapes"][1] = json.loads(texte.replace(p, json.dumps(lumiere)[1:-1]))
        f.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    if total == 0:
        raise SystemExit("ERREUR : animations du bouton inattendues.")


def firebase(src):
    """Pas de mesure d'audience : fichier factice, que l'appli sait ignorer."""
    faux = {k: "factice" for k in ("CLIENT_ID", "REVERSED_CLIENT_ID", "API_KEY", "GCM_SENDER_ID", "PROJECT_ID",
                                   "STORAGE_BUCKET", "GOOGLE_APP_ID")}
    faux |= {"PLIST_VERSION": "1", "BUNDLE_ID": IDENTIFIANT}
    faux |= {k: False for k in ("IS_ADS_ENABLED", "IS_ANALYTICS_ENABLED", "IS_APPINVITE_ENABLED",
                                "IS_GCM_ENABLED", "IS_SIGNIN_ENABLED")}
    (src / "GoogleService-Info.plist").write_bytes(plistlib.dumps(faux))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = pathlib.Path(sys.argv[1]).resolve()
    textes(src)
    identifiants(src)
    images(src)
    animations(src)
    firebase(src)
    restes = [str(f) for c in CIBLES for f in (src / c).rglob("*")
              if f.suffix in (".swift", ".plist", ".entitlements") and "io.netbird.app" in f.read_text(encoding="utf-8")]
    if restes:
        raise SystemExit("ERREUR : identifiants d'origine restants : " + ", ".join(restes))
    print(f"Renommage iPhone terminé : {NOM} ({IDENTIFIANT}).")


if __name__ == "__main__":
    main()
