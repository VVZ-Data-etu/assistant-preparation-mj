"""
Construit le dossier d'architecture (.docx) depuis docs/dossier/dossier.md.

Le fichier de départ est le template du cours (document 05) : on garde ses styles, son en-tête et
son pied de page, et on remplace son contenu. Les textes [[...]] sont surlignés : il reste à les remplir.

    pip install python-docx
    python scripts/construire_dossier.py template_05.docx dossier.docx
    soffice --headless --convert-to pdf dossier.docx

Commentaires reconnus dans le Markdown :
    <!-- page -->            le titre suivant commence une nouvelle page
    <!-- w: 30 70 -->        largeurs des colonnes du tableau suivant, en %
    <!-- prompt: agents.createur INSTRUCTIONS -->  insère cette constante du module
    ![légende](image.png){11}  image de 11 cm de large (17 par défaut)
"""

import importlib
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RACINE = Path(__file__).resolve().parent.parent
SOURCE = RACINE / "docs" / "dossier" / "dossier.md"
LARGEUR = 9638  # largeur utile de la page du template, en vingtièmes de point
COULEURS_MATRICE = [["FFF1D6", "FBE0DF", "FBE0DF"], ["E2F3EA", "FFF1D6", "FBE0DF"], ["E2F3EA", "E2F3EA", "FFF1D6"]]
COUVERTURE = [
    ("Groupe", "3 INTAR, Hénallux"),
    ("Membres", "Victor Van Zieleghem, Adrien Dai Pra"),
    ("Dépôt Git", "https://github.com/VVZ-Data-etu/assistant-preparation-mj"),
    ("Version", "[[Brouillon]]"),
    ("Date de dépôt", "[[à compléter]]"),
]


def element(nom, **attributs):
    e = OxmlElement(nom)
    for cle, valeur in attributs.items():
        e.set(qn(f"w:{cle}"), str(valeur))
    return e


def ecrire(paragraphe, texte, taille=None, couleur=None, gras=False, police=None):
    """Ajoute du texte avec **gras**, `code` et [[à compléter]] surligné."""
    for morceau in re.split(r"(\*\*.+?\*\*|`[^`]+`|\[\[.+?\]\])", texte):
        if not morceau:
            continue
        run = paragraphe.add_run()
        run.bold = gras or None
        if morceau.startswith("**"):
            morceau, run.bold = morceau[2:-2], True
        elif morceau.startswith("`"):
            morceau, run.font.name = morceau[1:-1], "Consolas"
            run.font.size = Pt((taille or 10.5) - 1)
        elif morceau.startswith("[["):
            morceau = morceau[2:-2]
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        run.text = morceau
        if taille and not run.font.size:
            run.font.size = Pt(taille)
        if couleur:
            run.font.color.rgb = RGBColor.from_string(couleur)
        if police:
            run.font.name = police


def espacer(paragraphe, avant=0, apres=6):
    paragraphe.paragraph_format.space_before = Pt(avant)
    paragraphe.paragraph_format.space_after = Pt(apres)


def tableau(doc, lignes, largeurs, matrice=False):
    """Même mise en forme que les tableaux du template. Un en-tête vide donne un tableau clé / valeur."""
    entete, corps = lignes[0], lignes[1:]
    cle_valeur = not any(entete)
    if not cle_valeur:
        corps = [entete] + corps
    n = len(entete)
    largeurs = [round(LARGEUR * p / sum(largeurs)) for p in (largeurs or [100 / n] * n)]
    t = doc.add_table(rows=0, cols=n)
    t.autofit = False
    proprietes = t._tbl.tblPr
    for ancien in proprietes.findall(qn("w:tblW")):
        proprietes.remove(ancien)
    proprietes.append(element("w:tblW", type="dxa", w=sum(largeurs)))
    for colonne, largeur in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), largeurs):
        colonne.set(qn("w:w"), str(largeur))
    for i, ligne in enumerate(corps):
        est_entete = i == 0 and not cle_valeur
        cellules = t.add_row()
        reglages = cellules._tr.get_or_add_trPr()
        reglages.append(element("w:cantSplit"))
        if est_entete:
            reglages.append(element("w:tblHeader"))
        for j, texte in enumerate(ligne):
            cellule = cellules.cells[j]
            tc = cellule._tc.get_or_add_tcPr()
            for ancien in tc.findall(qn("w:tcW")):
                tc.remove(ancien)
            tc.append(element("w:tcW", type="dxa", w=largeurs[j]))
            bords = element("w:tcBorders")
            for cote in ("top", "left", "bottom", "right"):
                bords.append(element(f"w:{cote}", val="single", color="C9C9D2", sz=4))
            tc.append(bords)
            fond = "16161D" if est_entete else "F2F2F5" if j == 0 and (cle_valeur or matrice) else None
            if matrice and i > 0 and j > 0:
                fond = COULEURS_MATRICE[i - 1][j - 1]
            if fond:
                tc.append(element("w:shd", fill=fond, color="auto", val="clear"))
            marges = element("w:tcMar")
            for cote, valeur in (("top", 50), ("left", 90), ("bottom", 50), ("right", 90)):
                marges.append(element(f"w:{cote}", type="dxa", w=valeur))
            tc.append(marges)
            p = cellule.paragraphs[0]
            espacer(p, 1, 1)
            # une ligne d'en-tête reste avec la première ligne de contenu
            p.paragraph_format.keep_with_next = est_entete
            ecrire(p, texte, taille=9.5, couleur="FFFFFF" if est_entete else None, gras=est_entete,
                   police="Arial" if est_entete else None)
    vide = doc.add_paragraph()  # sépare deux tableaux
    espacer(vide, 0, 0)
    vide.paragraph_format.line_spacing = Pt(8)


def bloc_code(doc, lignes, taille=9):
    p = doc.add_paragraph()
    espacer(p, 2, 8)
    p._p.get_or_add_pPr().append(element("w:shd", fill="F2F2F5", color="auto", val="clear"))
    for i, ligne in enumerate(lignes):
        run = p.add_run(ligne)
        run.font.name, run.font.size = "Consolas", Pt(taille)
        if i < len(lignes) - 1:
            run.add_break()


def couverture(doc):
    p = doc.add_paragraph()
    espacer(p, 0, 4)
    ecrire(p, "Dossier d'architecture", taille=26, gras=True, couleur="16161D", police="Arial")
    p = doc.add_paragraph()
    espacer(p, 0, 4)
    ecrire(p, "Assistant de préparation de séance pour maître du jeu", taille=14, couleur="6B6B78")
    p = doc.add_paragraph()
    espacer(p, 0, 10)
    bords = element("w:pBdr")
    bords.append(element("w:bottom", val="single", color="FF5A36", sz=12, space=1))
    p._p.get_or_add_pPr().insert(0, bords)
    tableau(doc, [["", ""]] + [[f"**{cle}**", valeur] for cle, valeur in COUVERTURE], [30, 70])


def construire(template, sortie):
    doc = Document(template)
    corps = doc.element.body
    for enfant in list(corps):
        if enfant.tag != qn("w:sectPr"):
            corps.remove(enfant)
    couverture(doc)
    # par identifiant : python-docx ne retrouve pas « Heading 1 » écrit avec une majuscule
    styles = {style.style_id: style for style in doc.styles}

    lignes = SOURCE.read_text(encoding="utf-8").splitlines()
    i, page, largeurs, matrice = 0, False, None, False
    while i < len(lignes):
        ligne = lignes[i]
        if ligne == "<!-- page -->":
            page = True
        elif m := re.match(r"<!-- w: ([\d ]+?)( matrice)? -->", ligne):
            largeurs, matrice = [int(x) for x in m[1].split()], bool(m[2])
        elif m := re.match(r"<!-- prompt: ([\w.]+) (\w+) -->", ligne):
            sys.path.insert(0, str(RACINE))
            bloc_code(doc, getattr(importlib.import_module(m[1]), m[2]).strip().splitlines(), taille=7.5)
        elif m := re.match(r"(#{1,3}) (.+)", ligne):
            titre = doc.add_paragraph(m[2])
            titre.style = styles[f"Heading{len(m[1])}"]
            titre.paragraph_format.page_break_before = page
            page = False
        elif ligne.startswith("|"):
            debut = i
            while i + 1 < len(lignes) and lignes[i + 1].startswith("|"):
                i += 1
            cellules = [[c.strip() for c in l.strip().strip("|").split("|")] if l.strip("| ") else [""] * l.count("|")
                        for l in lignes[debut:i + 1]]
            n = len(cellules[1])
            cellules = [(c + [""] * n)[:n] for c in cellules]
            tableau(doc, [cellules[0]] + cellules[2:], largeurs, matrice)
            largeurs, matrice = None, False
        elif ligne.startswith("```"):
            fin = lignes.index("```", i + 1)
            bloc_code(doc, lignes[i + 1:fin])
            i = fin
        elif m := re.match(r"!\[(.+)\]\((.+?)\)(?:\{([\d.]+)\})?$", ligne):
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.line_spacing = 1.0  # l'interligne fixe du template couperait l'image
            espacer(p, 0, 2)
            p.add_run().add_picture(str(SOURCE.parent / m[2]), width=Cm(float(m[3] or 17)))
            p = doc.add_paragraph()
            espacer(p, 0, 8)
            ecrire(p, m[1], taille=9.5, couleur="6B6B78")
        elif ligne.startswith("- "):
            p = doc.add_paragraph()
            p.style = styles["ListParagraph"]
            numerotation = element("w:numPr")
            numerotation.append(element("w:ilvl", val=0))
            numerotation.append(element("w:numId", val=2))
            p._p.get_or_add_pPr().append(numerotation)
            espacer(p, 0, 3)
            ecrire(p, ligne[2:])
        elif ligne.strip():
            p = doc.add_paragraph()
            espacer(p, 2, 6)
            # un paragraphe qui n'est qu'un titre en gras reste avec la suite
            p.paragraph_format.keep_with_next = bool(re.fullmatch(r"\*\*[^*]+\*\*", ligne))
            ecrire(p, ligne)
        i += 1
    doc.core_properties.title = "Dossier d'architecture"
    doc.core_properties.author = "Victor Van Zieleghem, Adrien Dai Pra"
    doc.save(sortie)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    construire(sys.argv[1], sys.argv[2])
