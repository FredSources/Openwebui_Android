"""OpenWebUI Android — recherche de fichiers insensible à la forme (P48/P55/P73).

Module AJOUTÉ hors amont. La recherche de fichiers d'une base de connaissances
doit retrouver « rapport-vulnerabilites.json » à partir de « rapport
vulnerabilites » et ignorer les accents (« vérité » = « verite »). Les deux
fonctions de normalisation étaient écrites deux fois dans
`open_webui/models/knowledge.py` (une par fonction de recherche) ; elles sont
définies une seule fois ici et l'amont n'appelle plus que `filtre_jetons`.

Dépendances : stdlib et SQLAlchemy (déjà requise par Open WebUI).
"""
import re
import unicodedata

from sqlalchemy import and_, func, or_

# P73 : SQLite ignore les accents dans lower() — repli explicite des
# diacritiques français, côté SQL.
_DIACRITIQUES = (
    ('é', 'e'), ('è', 'e'), ('ê', 'e'), ('ë', 'e'),
    ('É', 'e'), ('È', 'e'), ('Ê', 'e'),
    ('à', 'a'), ('â', 'a'), ('À', 'a'), ('Â', 'a'),
    ('ù', 'u'), ('û', 'u'), ('ü', 'u'), ('Ù', 'u'), ('Û', 'u'),
    ('ô', 'o'), ('Ô', 'o'), ('î', 'i'), ('ï', 'i'), ('Î', 'i'), ('Ï', 'i'),
    ('ç', 'c'), ('Ç', 'c'), ('œ', 'oe'), ('Œ', 'oe'), ('æ', 'ae'), ('Æ', 'ae'),
)


def jetons_norm(texte) -> list:
    """Requête découpée en jetons normalisés (côté Python) : espaces, tirets et
    underscores sont équivalents ; casse, accents et ligatures sont gommés."""
    s = re.sub(r'[\s_\-]+', ' ', (texte or '').lower()).strip()
    s = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
    return [j for j in s.replace('œ', 'oe').replace('æ', 'ae').split(' ') if j]


def plier(expr):
    """Expression SQL : diacritiques français repliés (é → e, ç → c…)."""
    for _src, _dst in _DIACRITIQUES:
        expr = func.replace(expr, _src, _dst)
    return expr


def filtre_jetons(nom, contenu, requete, inclure_contenu: bool):
    """Filtre SQLAlchemy : chaque jeton de la requête doit figérer dans le nom
    du fichier et, si `inclure_contenu`, dans le nom OU le texte extrait
    (`contenu`, ignoré et pouvant valoir None sinon). Sans jeton, le filtre est
    neutre (True)."""
    nom_norm = plier(func.replace(func.replace(func.lower(nom), '-', ' '), '_', ' '))
    jetons = jetons_norm(requete)
    if not jetons:
        return True
    if inclure_contenu:
        cont_norm = plier(func.replace(func.replace(func.lower(contenu), '-', ' '), '_', ' '))
        return and_(*[or_(nom_norm.like(f'%{j}%'), cont_norm.like(f'%{j}%')) for j in jetons])
    return and_(*[nom_norm.like(f'%{j}%') for j in jetons])
