"""Intentions de vote au premier tour (page /programmes/sondages et fiches candidats).

Règles d'affichage, décidées avec Muthu le 2 décembre 2026 :
- une personne testée apparaît si elle a au moins 3 mesures (une par sondage et hypothèse de
  candidature) dont le dernier jour de terrain tombe dans les 45 derniers jours du relevé ;
- la ligne est la médiane de ces mesures sur une fenêtre glissante de 45 jours, calculée ici
  chaque semaine en remontant depuis le dernier jour de terrain relevé ;
- les personnes sont présentées par ordre alphabétique de nom, jamais par score ;
- rien n'est affiché pendant la réserve électorale : la loi du 19 juillet 1977 interdit de
  publier un sondage la veille et le jour du scrutin ; les électeurs de plusieurs outre-mer
  votant le samedi, la page est fermée du vendredi au dimanche de chaque tour.
"""

import re
import statistics
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import psycopg

FENETRE = timedelta(days=45)
PAS = timedelta(days=7)
MINIMUM = 3
DERNIERS = 12
PARTICULES = ("de ", "d'", "d’", "du ", "des ")


def tours(premier_tour: date) -> tuple[date, date]:
    """Le second tour a lieu le deuxième dimanche suivant le premier (Constitution, art. 7)."""
    return premier_tour, premier_tour + timedelta(days=14)


def en_reserve(jour: date, premier_tour: date) -> bool:
    """Vrai du vendredi au dimanche de chaque tour."""
    return any(tour - timedelta(days=2) <= jour <= tour for tour in tours(premier_tour))


def identifiant(nom: str) -> str:
    """« Jean-Luc Mélenchon » -> « jean-luc-melenchon »."""
    sans = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", sans.lower()).strip("-")


def cle_alphabetique(personne: str) -> str:
    """Tri par nom de famille : « Marine Le Pen » -> « le pen », « Dominique de Villepin »
    -> « villepin » (usage français pour les particules)."""
    _, _, nom = personne.partition(" ")
    nom = nom or personne
    for particule in PARTICULES:
        if nom.lower().startswith(particule):
            nom = nom[len(particule) :]
            break
    return identifiant(nom) + " " + identifiant(personne)


@dataclass
class Personne:
    nom: str
    id: str
    points: list[dict] = field(default_factory=list)
    mediane: list[list] = field(default_factory=list)
    actuelle: dict | None = None


def _resume(mesures: list[dict]) -> dict | None:
    if len(mesures) < MINIMUM:
        return None
    valeurs = [m["intention_pct"] for m in mesures]
    return {
        "mediane": statistics.median(valeurs),
        "plus_bas": min(valeurs),
        "plus_haut": max(valeurs),
        "mesures": len(valeurs),
        "instituts": len({m["institut"] for m in mesures}),
    }


def personnes(lignes: list[dict]) -> tuple[list[Personne], list[list], date | None]:
    """Personnes à afficher (ordre alphabétique), mesures référencées et dernier jour de
    terrain relevé. Chaque point est [jour, intention, n° de la mesure] ; la mesure donne
    institut, commanditaire, dates de terrain, hypothèse et notice (une seule fois pour
    toutes les personnes testées dans la même hypothèse)."""
    if not lignes:
        return [], [], None
    fin = max(ligne["terrain_fin"] for ligne in lignes)
    debut = min(ligne["terrain_fin"] for ligne in lignes)
    par_personne: dict[str, list[dict]] = defaultdict(list)
    for ligne in lignes:
        par_personne[ligne["personne"]].append(ligne)
    numeros: dict[tuple, int] = {}
    retenues = []
    for nom, mesures in par_personne.items():
        recentes = [m for m in mesures if fin - FENETRE < m["terrain_fin"] <= fin]
        actuelle = _resume(recentes)
        if actuelle is None:
            continue
        personne = Personne(nom=nom, id=identifiant(nom), actuelle=actuelle)
        for m in sorted(mesures, key=lambda m: (m["terrain_fin"], m["institut"])):
            cle = (
                m["institut"],
                m["commanditaire"],
                m["terrain_debut"].isoformat(),
                m["terrain_fin"].isoformat(),
                m["hypothese"] or "",
                m["notice_url"],
            )
            numero = numeros.setdefault(cle, len(numeros))
            personne.points.append([cle[3], float(m["intention_pct"]), numero])
        jour = fin
        while jour >= debut:
            fenetre = [m for m in mesures if jour - FENETRE < m["terrain_fin"] <= jour]
            resume = _resume(fenetre)
            personne.mediane.append(
                [jour.isoformat(), None if resume is None else float(resume["mediane"])]
            )
            jour -= PAS
        personne.mediane.reverse()
        retenues.append(personne)
    retenues.sort(key=lambda p: cle_alphabetique(p.nom))
    return retenues, [list(cle) for cle in numeros], fin


def derniers_sondages(lignes: list[dict], nombre: int = DERNIERS) -> list[dict]:
    """Les sondages les plus récents (une ligne par enquête, toutes hypothèses réunies)."""
    enquetes: dict[tuple, dict] = {}
    for ligne in lignes:
        cle = (
            ligne["institut"],
            ligne["commanditaire"],
            ligne["terrain_debut"],
            ligne["terrain_fin"],
            ligne["notice_url"],
        )
        enquete = enquetes.setdefault(
            cle,
            {
                "institut": ligne["institut"],
                "commanditaire": ligne["commanditaire"],
                "terrain_debut": ligne["terrain_debut"],
                "terrain_fin": ligne["terrain_fin"],
                "echantillon": ligne["echantillon"],
                "marge_erreur": ligne["marge_erreur"],
                "notice": ligne["notice_url"],
                "hypotheses": set(),
            },
        )
        enquete["hypotheses"].add(ligne["hypothese"] or "")
    tries = sorted(enquetes.values(), key=lambda e: (e["terrain_fin"], e["institut"]), reverse=True)
    for enquete in tries:
        enquete["hypotheses"] = len(enquete["hypotheses"])
    return tries[:nombre]


def echelle_max(liste: list[Personne]) -> int:
    """Haut commun des graphiques, arrondi aux 5 points supérieurs."""
    plus_haut = max((pt[1] for p in liste for pt in p.points), default=0)
    return max(5, int(-(-plus_haut // 5) * 5))


def lire(conn: psycopg.Connection, election: str) -> list[dict]:
    return conn.execute(
        "SELECT institut, commanditaire, terrain_debut, terrain_fin, echantillon, marge_erreur,"
        " hypothese, personne, intention_pct, notice_url"
        " FROM api.sondage_intention WHERE election = %s",
        (election,),
    ).fetchall()


def releve(conn: psycopg.Connection, election: str) -> dict | None:
    return conn.execute(
        "SELECT url, releve_le, lignes, message, dernier_succes"
        " FROM api.sondage_releve WHERE election = %s",
        (election,),
    ).fetchone()


def pour_candidat(liste: list[Personne], prenom: str, nom: str) -> Personne | None:
    cible = identifiant(f"{prenom} {nom}")
    return next((p for p in liste if p.id == cible), None)
