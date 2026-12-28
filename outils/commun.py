# outils/commun.py
"""Règles de renommage partagées par le bureau et l'iPhone."""
import json
import pathlib
import re

RACINE = pathlib.Path(__file__).resolve().parent.parent
CONFIG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
NOM, COMMANDE, IDENTIFIANT = CONFIG["nom"], CONFIG["commande"], CONFIG["identifiant"]

# Ce qui ne doit JAMAIS changer : adresses réelles, protocole parlé avec le
# serveur, identifiants internes échangés avec du code non renommé.
PROTEGE = re.compile(
    r"""
      github\.com/netbirdio[^\s"'`)]*          # dépôts d'origine
    | netbirdio/[^\s"'`)]*
    | (?:[\w-]+\.)*netbird\.(?:io|cloud|selfhosted|stage|ai)\b[^\s"'`),]*  # serveurs
    | x-netbird-[\w-]+                          # en-têtes réseau
    | netbird:[a-z][\w:-]*                      # événements internes de l'interface
    | netbird-desktop-ui/                       # signature reconnue par le service
    | netbird-kubeapi-proxy
    | netbird_[a-z]\w*                          # mesures
    | NETBIRD[-_]\w+
    | netbirdIp\w*                              # champs JSON
    | NetBird(?:['’]s)?\s(?:Cloud|cloud|servers?)\b  # le service en ligne NetBird
    | ©[^\n"]*NetBird                           # mention de droits d'auteur
    """,
    re.VERBOSE,
)


def renommer_texte(texte):
    """Remplace NetBird par le nouveau nom, en laissant intact ce qui est protégé."""
    # Les identifiants d'application passent en premier : io.netbird.client…
    texte = re.sub(r"(?<![\w.])io\.netbird\.(?=[a-z])", IDENTIFIANT + ".", texte)
    morceaux, fin = [], 0
    for m in PROTEGE.finditer(texte):
        morceaux += [_brut(texte[fin:m.start()]), m.group(0)]
        fin = m.end()
    return "".join(morceaux + [_brut(texte[fin:])])


def _brut(t):
    return t.replace("NetBird", NOM).replace("Netbird", NOM).replace("netbird", COMMANDE)


def remplacer(chemin, *couples):
    """Remplacement exact. Échoue si NetBird a changé le passage attendu :
    mieux vaut ne rien publier qu'une version mal renommée."""
    s = chemin.read_text(encoding="utf-8")
    for ancien, nouveau in couples:
        if ancien not in s:
            raise SystemExit(f"ERREUR : passage introuvable dans {chemin} :\n{ancien}")
        s = s.replace(ancien, nouveau)
    chemin.write_text(s, encoding="utf-8")


def remplacer_corps(chemin, entete, corps):
    """Remplace le corps d'une fonction Go commençant par `entete`."""
    s = chemin.read_text(encoding="utf-8")
    debut = s.find(entete)
    fin = s.find("\n}\n", debut)
    if debut < 0 or fin < 0:
        raise SystemExit(f"ERREUR : fonction introuvable dans {chemin} : {entete}")
    chemin.write_text(s[:debut] + entete + "\n" + corps + s[fin:], encoding="utf-8")
