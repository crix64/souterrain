#!/usr/bin/env python3
# outils/icones.py
"""Génère toute l'identité visuelle de Souterrain dans marque/.

À relancer seulement pour changer le logo : les images produites sont
enregistrées dans le dépôt, la compilation n'a donc pas besoin de ce script.
Dépendances : pip install cairosvg pillow fonttools
"""
import io
import json
import pathlib
import sys

import cairosvg
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops

RACINE = pathlib.Path(__file__).resolve().parent.parent
MARQUE = RACINE / "marque"
BUREAU = MARQUE / "bureau"
IPHONE = MARQUE / "iphone"

PRINCIPAL = "#14A39A"
LUMIERE = "#F7B538"
NUIT = "#0B2B33"

# Dessin original : une arche de tunnel et la lumière de la sortie (repère 100 x 100).
ARCHE = "M8 92V50A42 42 0 0 1 92 50V92H75V50A25 25 0 0 0 25 50V92Z"
SORTIE = "M37 92V51A13 13 0 0 1 63 51V92Z"


def arche(c1=PRINCIPAL, c2=LUMIERE, opacite=1.0):
    return (f'<g opacity="{opacite}"><path d="{ARCHE}" fill="{c1}"/>'
            f'<path d="{SORTIE}" fill="{c2}"/></g>')


def svg(contenu, w=100, h=100, vb="0 0 100 100"):
    return (f'<svg width="{w}" height="{h}" viewBox="{vb}" fill="none" '
            f'xmlns="http://www.w3.org/2000/svg">{contenu}</svg>')


def png(source, w, h=None):
    data = cairosvg.svg2png(bytestring=source.encode(), output_width=w, output_height=h or w)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def enregistrer(image, chemin):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    image.save(chemin)


def tuile(arrondi=22, marge=20, fond=NUIT):
    e = (100 - 2 * marge) / 100
    return svg(f'<rect width="100" height="100" rx="{arrondi}" fill="{fond}"/>'
               f'<g transform="translate({marge} {marge}) scale({e})">{arche()}</g>')


def mot(police, couleur):
    """« souterrain » tracé en courbes : aucune police à installer."""
    f = TTFont(police)
    glyphes, cmap, x, corps = f.getGlyphSet(), f.getBestCmap(), 0, ""
    for lettre in "souterrain":
        nom = cmap[ord(lettre)]
        plume = SVGPathPen(glyphes)
        glyphes[nom].draw(plume)
        corps += f'<path transform="translate({x} 0)" d="{plume.getCommands()}" fill="{couleur}"/>'
        x += glyphes[nom].width
    return corps, x, f["head"].unitsPerEm


def logo_complet(police, couleur, w, h):
    corps, largeur, em = mot(police, couleur)
    e = min(h * 0.86 / em, (w - h * 1.25) / largeur)
    return svg(f'<g transform="scale({h / 100})">{arche()}</g>'
               f'<g transform="translate({h * 1.2} {h * 0.76}) scale({e} {-e})">{corps}</g>',
               w, h, f"0 0 {w} {h}")


def barre_systeme():
    """Icônes de la zone de notification, une par état."""
    pastilles = {"connected": None, "connecting": "#F7B538", "disconnected": None,
                 "error": "#E5484D", "needs-login": "#F59E0B",
                 "update-connected": "#3B82F6", "update-disconnected": "#3B82F6"}

    def dessin(etat, plein, gris, mono=None):
        coupe = etat in ("disconnected", "update-disconnected")
        c1, c2 = (gris, gris) if coupe else plein
        if mono:
            c1 = c2 = mono
        corps = arche(c1, c2, 0.55 if coupe or etat == "connecting" else 1)
        couleur = pastilles[etat]
        if couleur:
            c = mono or couleur
            badge = ""
            if mono and etat == "needs-login":
                badge = f'<circle cx="78" cy="78" r="17" stroke="{c}" stroke-width="8"/>'
            elif mono and etat == "error":
                badge = f'<path d="M62 62L94 94M94 62L62 94" stroke="{c}" stroke-width="10"/>'
            else:
                badge = f'<circle cx="78" cy="78" r="21" fill="{c}"/>'
            return svg(corps), svg(badge)
        return svg(corps), None

    def rendre(deux, taille):
        """Pose la pastille en évidant l'arche autour, pour rester lisible en petit."""
        corps, badge = deux
        image = png(corps, taille)
        if badge:
            trou = png(svg('<circle cx="78" cy="78" r="28" fill="#000"/>'), taille).getchannel("A")
            alpha = ImageChops.subtract(image.getchannel("A"), trou)
            image.putalpha(alpha)
            image.alpha_composite(png(badge, taille))
        return image

    for etat in pastilles:
        base = BUREAU / "client/ui/assets" / f"netbird-systemtray-{etat}"
        sortie = lambda suffixe: base.with_name(base.name + suffixe + ".png")
        enregistrer(rendre(dessin(etat, (PRINCIPAL, LUMIERE), "#6B7280"), 256), sortie(""))
        if etat not in ("disconnected", "needs-login"):  # NetBird n'en a pas pour ces deux états
            enregistrer(rendre(dessin(etat, ("#2BC4B9", LUMIERE), "#C4C9D1"), 256), sortie("-dark"))
        enregistrer(rendre(dessin(etat, ("#000", "#000"), "#000", "#000"), 48), sortie("-mono"))
        enregistrer(rendre(dessin(etat, ("#fff", "#fff"), "#fff", "#fff"), 48), sortie("-mono-dark"))
        # macOS : image modèle, noire avec transparence, centrée avec une marge.
        fond = Image.new("RGBA", (366, 366))
        fond.alpha_composite(rendre(dessin(etat, ("#000", "#000"), "#000", "#000"), 270), (48, 48))
        enregistrer(fond.convert("LA"), sortie("-macos"))


def bureau(police):
    barre_systeme()
    a = BUREAU / "client/ui/assets"
    enregistrer(png(tuile(), 256), a / "netbird.png")
    for t in (16, 24):
        enregistrer(png(svg(arche()), t), a / f"netbird-menu-{t}.png")
    enregistrer(png(svg(arche()), 18), a / "netbird-menu-about-18.png")
    b = BUREAU / "client/ui/build"
    enregistrer(png(tuile(), 1024), b / "appicon.png")
    (b / "windows").mkdir(parents=True, exist_ok=True)
    tailles = [16, 24, 32, 48, 64, 128, 256]
    images = [png(tuile() if t > 32 else svg(arche()), t) for t in tailles]
    images[-1].save(b / "windows/icon.ico", sizes=[(t, t) for t in tailles], append_images=images[:-1])
    (b / "darwin").mkdir(parents=True, exist_ok=True)
    fond = Image.new("RGBA", (1024, 1024))
    fond.alpha_composite(png(tuile(), 824), (100, 100))
    fond.save(b / "darwin/icons.icns")
    banniere = svg(f'<rect width="164" height="314" fill="{NUIT}"/>'
                   f'<g transform="translate(37 105) scale(.9)">{arche()}</g>', 164, 314, "0 0 164 314")
    enregistrer(png(banniere, 164, 314).convert("RGB"), b / "banner.bmp")
    l = BUREAU / "client/ui/frontend/src/assets/logos"
    l.mkdir(parents=True, exist_ok=True)
    (l / "netbird.svg").write_text(svg(f'<g transform="translate(4 0) scale(.23)">{arche()}</g>', 31, 23, "0 0 31 23"))
    # Dans NetBird : -full = thème sombre (texte clair), -full-light = thème clair.
    (l / "netbird-full.svg").write_text(logo_complet(police, "#F2F2F2", 133, 23))
    (l / "netbird-full-light.svg").write_text(logo_complet(police, "#1F2124", 133, 23))


def iphone(police):
    app = IPHONE / "NetBird/Assets.xcassets"
    ico = app / "AppIcon.appiconset"
    # L'icône App Store doit être opaque et sans coins arrondis.
    enregistrer(png(tuile(0, 18), 1024).convert("RGB"), ico / "appstore-white.png")
    transparente = svg(f'<g transform="translate(18 18) scale(.64)">{arche()}</g>')
    enregistrer(png(transparente, 1024), ico / "appstore-transparent.png")
    grise = svg(f'<g transform="translate(18 18) scale(.64)">{arche("#fff", "#bbb")}</g>')
    enregistrer(png(grise, 1024).convert("LA").convert("RGBA"), ico / "appstore-transparent 1.png")
    for e, s in ((1, ""), (2, "@2x"), (3, "@3x")):
        enregistrer(png(svg(arche()), 14 * e), app / f"icon-netbird-button.imageset/icon-netbird-button{s}.png")
        for cat in (app, IPHONE / "NetBirdWidgetExtension/Assets.xcassets"):
            w, h = {1: (150, 37), 2: (301, 74), 3: (452, 112)}[e]
            for suffixe, couleur in (("", "#1F2124"), (" 1", "#FFFFFF")):
                enregistrer(png(logo_complet(police, couleur, w, h), w, h),
                            cat / f"netbird-logo-menu.imageset/netbird-logo-menu{s}{suffixe}.png")
            w, h = {1: (117, 85), 2: (233, 169), 3: (349, 253)}[e]
            centre = svg(f'<g transform="translate(16 0) scale(.85)">{arche()}</g>', w, h, "0 0 117 85")
            enregistrer(png(centre, w, h), cat / f"logo-onboarding.imageset/logo-onboarding{s}.png")
    enregistrer(png(logo_complet(police, "#1F2124", 452, 112), 452, 112),
                app / "netbird-logo-menu@4x.imageset/netbird-logo-menu@4x.png")
    accueil = svg('<circle cx="50" cy="50" r="50" fill="#D9E4E4"/>'
                  '<g transform="translate(22 20) scale(.56)">' + arche(PRINCIPAL, LUMIERE) + "</g>")
    enregistrer(png(accueil, 888), app / "onboarding.imageset/onboarding.png")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage : icones.py /chemin/vers/Poppins-Medium.ttf")
    bureau(sys.argv[1])
    iphone(sys.argv[1])
    (MARQUE / "logo.svg").write_text(svg(arche(), 512, 512))
    (MARQUE / "couleurs.json").write_text(json.dumps(
        {"principal": PRINCIPAL, "lumiere": LUMIERE, "nuit": NUIT, "arche": ARCHE, "sortie": SORTIE}, indent=2))
    print("Icônes générées dans", MARQUE)
