"""Pages de la macro-catégorie « Programmes » : candidats, fiche d'un candidat, comparaison.

Dossier de conception, étape 8 : une seule couleur, des citations sourcées, aucun
classement ni note. Les fiches viennent de `programmes/<élection>/` (donnees.programmes).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi import Path as Chemin
from fastapi.responses import HTMLResponse

from demographie.donnees import programmes, sondages
from demographie.web.pages import Connexion, _decimal_fr, gabarits
from demographie.web.securite import chiffre

routeur = APIRouter(include_in_schema=False)

STATUTS = {
    "declare": "Candidature déclarée",
    "officiel": "Candidature officielle",
    "non_retenu": "Candidature non retenue",
    "retire": "Candidature retirée",
}
MOIS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)


def date_fr(jour) -> str:
    """2026-11-20 -> « 20 novembre 2026 »."""
    premier = "1er" if jour.day == 1 else str(jour.day)
    return f"{premier} {MOIS[jour.month - 1]} {jour.year}"


def montant(valeur: float, unite: str) -> str:
    """12e9, EUR_PAR_AN -> « 12 milliards d'euros par an »."""
    v = abs(valeur)
    if v >= 1e9:
        texte = f"{_decimal_fr(valeur / 1e9, 0 if valeur % 1e9 == 0 else 1)} milliards d'euros"
    elif v >= 1e6:
        texte = f"{_decimal_fr(valeur / 1e6, 0 if valeur % 1e6 == 0 else 1)} millions d'euros"
    else:
        texte = f"{_decimal_fr(valeur, 0)} euros"
    return texte + (" par an" if unite == "EUR_PAR_AN" else "")


def pourcentage(valeur) -> str:
    """17.5 -> « 17,5 % » ; 13 -> « 13 % » ; 6.25 (médiane) -> « 6,25 % »."""
    valeur = float(valeur)
    chiffres = next((n for n in (0, 1) if round(valeur * 10**n, 6) == int(valeur * 10**n)), 2)
    return f"{_decimal_fr(valeur, chiffres)} %"


def valeur_echelle(valeur: float, unite: str) -> str:
    entier = valeur == int(valeur)
    nombre = _decimal_fr(valeur, 0 if entier else 1)
    return f"{nombre} %" if unite == "%" else f"{nombre} {unite}"


gabarits.env.filters.update(
    date_fr=date_fr, montant=montant, valeur_echelle=valeur_echelle, pourcentage=pourcentage
)
gabarits.env.globals["statuts_candidature"] = STATUTS


def frise(prog: programmes.Programmes, aujourdhui: date) -> dict | None:
    """Frise des dates : déclaration de candidature et publication de chaque version, du
    premier événement au premier tour. Positions en % de la largeur."""
    fiches = prog.candidats
    if not fiches:
        return None
    debut = min(f.candidat.declare_le or f.derniere_version.publie_le for f in fiches)
    debut = date(debut.year, 1 if debut.month < 7 else 7, 1)
    fin = prog.grille.election.premier_tour
    duree = (fin - debut).days or 1

    def position(jour: date) -> float:
        return round(100 * min(max((jour - debut).days, 0), duree) / duree, 2)

    lignes = []
    for f in fiches:
        c = f.candidat
        reperes = []
        if c.declare_le:
            reperes.append(
                {"type": "declaration", "jour": c.declare_le, "position": position(c.declare_le)}
            )
        for v in sorted(f.versions, key=lambda v: v.publie_le):
            reperes.append(
                {
                    "type": "texte",
                    "jour": v.publie_le,
                    "position": position(v.publie_le),
                    "titre": v.titre,
                }  # fmt: skip
            )
        lignes.append({"fiche": f, "reperes": reperes})
    annees = [
        {"annee": a, "position": position(date(a, 1, 1))}
        for a in range(debut.year + 1, fin.year + 1)
    ]
    return {
        "lignes": lignes,
        "annees": annees,
        "debut": debut,
        "fin": fin,
        "aujourdhui": position(aujourdhui) if debut <= aujourdhui <= fin else None,
    }


def matrice(prog: programmes.Programmes) -> dict:
    """Nombre de mesures en vigueur par sujet et par candidat en course."""
    fiches = [f for f in prog.candidats if f.candidat.statut in ("declare", "officiel")]
    comptes = {
        s.id: [sum(m.sujet == s.id for m in f.mesures_en_vigueur) for f in fiches]
        for s in prog.grille.sujets
    }
    plus_grand = max((n for ligne in comptes.values() for n in ligne), default=0) or 1
    return {
        "fiches": fiches,
        "lignes": [
            {
                "sujet": s,
                "cases": [
                    {"n": n, "part": round(n / plus_grand, 2), "fiche": f}
                    for n, f in zip(comptes[s.id], fiches, strict=True)
                ],
            }
            for s in prog.grille.sujets
        ],
    }


def droite(valeurs: list[tuple[str, float]], actuelle: float | None) -> dict:
    """Position de chaque valeur sur une droite commune ; noms regroupés par valeur."""
    tout = [v for _, v in valeurs] + ([actuelle] if actuelle is not None else [])
    bas, haut = min(tout), max(tout)
    marge = (haut - bas) * 0.08 or max(abs(haut) * 0.05, 1)
    bas, haut = bas - marge, haut + marge

    def position(v: float) -> float:
        return round(100 * (v - bas) / (haut - bas), 2)

    groupes: dict[float, list[str]] = {}
    for nom, v in valeurs:
        groupes.setdefault(v, []).append(nom)
    return {
        "points": [
            {"valeur": v, "noms": sorted(noms), "position": position(v)}
            for v, noms in sorted(groupes.items())
        ],
        "actuelle": None
        if actuelle is None
        else {"valeur": actuelle, "position": position(actuelle)},
    }


def _election() -> programmes.Programmes:
    return programmes.election()


def _contexte(conn, codes: set[str]) -> dict[str, dict]:
    lignes = programmes.contexte_france(conn, sorted(codes))
    for ligne in lignes.values():
        ligne["texte"] = (
            None if ligne["valeur"] is None else chiffre(ligne["valeur"], ligne["unite"])
        )
    return lignes


@routeur.get("/programmes", response_class=HTMLResponse)
def candidats(request: Request) -> HTMLResponse:
    prog = _election()
    nb_sujets = len(prog.grille.sujets)
    cartes = [
        {
            "fiche": f,
            "mesures": len(f.mesures_en_vigueur),
            "sujets": len({m.sujet for m in f.mesures_en_vigueur}),
        }
        for f in prog.candidats
    ]
    en_course = [c for c in cartes if c["fiche"].candidat.statut in ("declare", "officiel")]
    contexte = {
        "election": prog.grille.election,
        "frise": frise(prog, _aujourdhui()),
        "cartes": cartes,
        "en_course": len(en_course),
        "nb_sujets": nb_sujets,
    }
    return gabarits.TemplateResponse(request, "programmes.html", contexte)


@routeur.get("/programmes/comparer", response_class=HTMLResponse)
def comparer(
    request: Request,
    conn: Connexion,
    sujet: Annotated[str | None, Query(pattern=r"^[a-z0-9-]+$")] = None,
) -> HTMLResponse:
    prog = _election()
    choisi = prog.sujet(sujet) if sujet else prog.grille.sujets[0]
    if choisi is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sujet inconnu")
    lignes = prog.comparer(choisi.id)
    echelles = []
    for echelle in (e for e in prog.grille.echelles if e.sujet == choisi.id):
        valeurs = [
            (f.candidat.nom_complet, m.echelle.valeur)
            for f, mesures in lignes
            for m in mesures
            if m.echelle is not None and m.echelle.code == echelle.code
        ]
        if not valeurs:
            continue
        echelles.append({"echelle": echelle, "droite": droite(valeurs, echelle.valeur_actuelle)})
    contexte = {
        "election": prog.grille.election,
        "sujets": prog.grille.sujets,
        "sujet": choisi,
        "matrice": matrice(prog),
        "lignes": lignes,
        "echelles": echelles,
        "indicateurs": _contexte(conn, set(choisi.indicateurs)),
    }
    return gabarits.TemplateResponse(request, "programmes_comparer.html", contexte)


def _aujourdhui() -> date:
    return date.today()


def _sondages(conn, prog: programmes.Programmes) -> dict:
    """Données des intentions de vote, vides pendant la réserve électorale."""
    election = prog.grille.election
    if sondages.en_reserve(_aujourdhui(), election.premier_tour):
        return {"reserve": True, "personnes": [], "mesures": [], "fin": None, "releve": None}
    liste, mesures, fin = sondages.personnes(sondages.lire(conn, election.id))
    return {
        "reserve": False,
        "personnes": liste,
        "mesures": mesures,
        "fin": fin,
        "releve": sondages.releve(conn, election.id),
        "max": sondages.echelle_max(liste),
    }


def _graphique(personne: sondages.Personne, maximum: int) -> dict:
    return {
        "nom": personne.nom,
        "points": personne.points,
        "mediane": personne.mediane,
        "max": maximum,
    }


@routeur.get("/programmes/sondages", response_class=HTMLResponse)
def intentions_de_vote(request: Request, conn: Connexion) -> HTMLResponse:
    prog = _election()
    donnees = _sondages(conn, prog)
    lignes = [] if donnees["reserve"] else sondages.lire(conn, prog.grille.election.id)
    fiches = {
        sondages.identifiant(f"{f.candidat.prenom} {f.candidat.nom}"): f.candidat.id
        for f in prog.candidats
    }
    contexte = {
        "election": prog.grille.election,
        "donnees": donnees,
        "graphiques": [
            {"personne": p, "fiche": fiches.get(p.id), "graphique": _graphique(p, donnees["max"])}
            for p in donnees["personnes"]
        ],
        "derniers": sondages.derniers_sondages(lignes),
        "tours": sondages.tours(prog.grille.election.premier_tour),
    }
    return gabarits.TemplateResponse(request, "programmes_sondages.html", contexte)


@routeur.get("/programmes/{candidat}", response_class=HTMLResponse)
def fiche(
    request: Request,
    conn: Connexion,
    candidat: Annotated[str, Chemin(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")],
) -> HTMLResponse:
    prog = _election()
    lue = prog.fiche(candidat)
    if lue is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidat inconnu")
    groupes = []
    codes: set[str] = set()
    for sujet in prog.grille.sujets:
        mesures = [m for m in lue.mesures if m.sujet == sujet.id]
        blocs = []
        for m in mesures:
            indicateurs = m.indicateurs or sujet.indicateurs
            codes.update(indicateurs)
            blocs.append({"mesure": m, "indicateurs": indicateurs})
        en_vigueur = sum(m.retiree_dans is None for m in mesures)
        groupes.append({"sujet": sujet, "blocs": blocs, "en_vigueur": en_vigueur})
    versions = sorted(lue.versions, key=lambda v: (v.publie_le, v.releve_le), reverse=True)
    donnees = _sondages(conn, prog)
    personne = sondages.pour_candidat(donnees["personnes"], lue.candidat.prenom, lue.candidat.nom)
    plus_grand = max((g["en_vigueur"] for g in groupes), default=0) or 1
    for g in groupes:
        g["largeur"] = round(100 * g["en_vigueur"] / plus_grand, 1)
    contexte = {
        "sondage": None
        if personne is None
        else {
            "personne": personne,
            "graphique": _graphique(personne, donnees["max"]),
            "mesures": donnees["mesures"],
            "fin": donnees["fin"],
        },
        "election": prog.grille.election,
        "fiche": lue,
        "versions": versions,
        "groupes": groupes,
        "indicateurs": _contexte(conn, codes),
    }
    return gabarits.TemplateResponse(request, "programmes_candidat.html", contexte)
