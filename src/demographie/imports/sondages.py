"""Intentions de vote au premier tour de la présidentielle : relevé hebdomadaire.

Source : le relevé de Swipe Your President publié sur data.gouv.fr (Licence Ouverte 2.0),
« Intentions de vote relevées, avec leur notice » : une ligne par sondage, hypothèse de
candidature et personne testée, avec l'institut, le commanditaire, les dates de terrain,
l'échantillon, la marge d'erreur et le lien vers la notice déposée à la Commission des
sondages. L'adresse du fichier change à chaque mise à jour : elle est lue dans l'API de
data.gouv.fr.

Le fichier contient tout l'historique : un relevé réussi remplace le précédent dans
`stat.sondage_intention` (même transaction), la copie brute est gardée sur le disque du
serveur sous son empreinte, et une ligne est ajoutée au journal `ingest.sondage_releve`.
Un fichier illisible ou incohérent est refusé en entier : les données déjà en base restent.
"""

import csv
import io
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg

from demographie.imports import telechargement

JEU = "https://www.data.gouv.fr/api/1/datasets/6af8afcd5bd4944aec0aa9b0/"
FICHIER = "intentions-de-vote-premier-tour.csv"
COLONNES = (
    "identifiant_enquete",
    "institut",
    "commanditaire",
    "terrain_debut",
    "terrain_fin",
    "echantillon",
    "marge_erreur",
    "hypothese",
    "personne_testee",
    "intention_pct",
    "source_url",
)
MIN_LIGNES = 100  # un fichier presque vide est un incident, pas une mise à jour


class FichierRefuse(ValueError):
    """Fichier d'intentions de vote illisible ou incohérent : rien n'est remplacé."""


@dataclass(frozen=True)
class Intention:
    enquete: str
    institut: str
    commanditaire: str
    terrain_debut: date
    terrain_fin: date
    echantillon: int
    marge_erreur: str | None
    hypothese: str | None
    personne: str
    intention_pct: Decimal
    notice_url: str


@dataclass(frozen=True)
class Releve:
    url: str
    sha256: str | None
    lignes: int | None
    message: str | None

    @property
    def en_erreur(self) -> bool:
        return self.sha256 is None

    def ligne(self) -> str:
        if self.en_erreur:
            return f"ERREUR   intentions de vote : {self.message} ({self.url})"
        return f"relevé   intentions de vote : {self.lignes} lignes ({self.sha256[:12]})"


def adresse_du_fichier(lire_json: Callable[[str], object] | None = None) -> str:
    """Adresse actuelle du fichier sur data.gouv.fr, trouvée par son nom."""
    jeu = (lire_json or telechargement.lire_json)(JEU)
    for ressource in jeu["resources"]:
        if ressource["url"].split("?")[0].endswith("/" + FICHIER):
            return ressource["url"]
    raise FichierRefuse(f"{FICHIER} absent du jeu de données {JEU}")


def _texte(valeur: str | None) -> str | None:
    valeur = (valeur or "").strip()
    return valeur or None


def lire(contenu: str) -> list[Intention]:
    """Lit et contrôle le fichier ; lève FichierRefuse à la première incohérence."""
    lecteur = csv.DictReader(io.StringIO(contenu.lstrip("﻿")))
    manquantes = [c for c in COLONNES if c not in (lecteur.fieldnames or [])]
    if manquantes:
        raise FichierRefuse(f"colonnes absentes : {', '.join(manquantes)}")
    intentions: list[Intention] = []
    vues: set[tuple[str, str]] = set()
    for numero, ligne in enumerate(lecteur, start=2):
        try:
            intention = Intention(
                enquete=ligne["identifiant_enquete"].strip(),
                institut=ligne["institut"].strip(),
                commanditaire=ligne["commanditaire"].strip(),
                terrain_debut=date.fromisoformat(ligne["terrain_debut"]),
                terrain_fin=date.fromisoformat(ligne["terrain_fin"]),
                echantillon=int(ligne["echantillon"]),
                marge_erreur=_texte(ligne["marge_erreur"]),
                hypothese=_texte(ligne["hypothese"]),
                personne=ligne["personne_testee"].strip(),
                intention_pct=Decimal(ligne["intention_pct"]),
                notice_url=ligne["source_url"].strip(),
            )
        except (ValueError, InvalidOperation, AttributeError) as erreur:
            raise FichierRefuse(f"ligne {numero} illisible : {erreur}") from erreur
        if not (intention.enquete and intention.institut and intention.personne):
            raise FichierRefuse(f"ligne {numero} : enquête, institut ou personne vide")
        if intention.terrain_fin < intention.terrain_debut or intention.echantillon <= 0:
            raise FichierRefuse(f"ligne {numero} : dates de terrain ou échantillon incohérents")
        if not Decimal(0) <= intention.intention_pct <= Decimal(100):
            raise FichierRefuse(f"ligne {numero} : intention hors de 0 à 100 %")
        if not intention.notice_url.startswith("https://"):
            raise FichierRefuse(f"ligne {numero} : notice sans adresse https")
        cle = (intention.enquete, intention.personne)
        if cle in vues:
            raise FichierRefuse(f"ligne {numero} : {intention.personne} en double dans l’enquête")
        vues.add(cle)
        intentions.append(intention)
    if len(intentions) < MIN_LIGNES:
        raise FichierRefuse(f"seulement {len(intentions)} lignes (au moins {MIN_LIGNES} attendues)")
    return intentions


def _remplacer(conn: psycopg.Connection, election: str, releve_id: int, intentions) -> None:
    conn.execute("DELETE FROM stat.sondage_intention WHERE election = %s", (election,))
    with conn.cursor().copy(
        "COPY stat.sondage_intention (election, releve_id, enquete, institut, commanditaire,"
        " terrain_debut, terrain_fin, echantillon, marge_erreur, hypothese, personne,"
        " intention_pct, notice_url) FROM STDIN"
    ) as copie:
        for i in intentions:
            copie.write_row(
                (
                    election,
                    releve_id,
                    i.enquete,
                    i.institut,
                    i.commanditaire,
                    i.terrain_debut,
                    i.terrain_fin,
                    i.echantillon,
                    i.marge_erreur,
                    i.hypothese,
                    i.personne,
                    i.intention_pct,
                    i.notice_url,
                )
            )


def relever(
    conn: psycopg.Connection,
    election: str,
    copies: Path,
    telecharger: Callable[[str, Path], Path] | None = None,
    lire_json: Callable[[str], object] | None = None,
) -> Releve:
    """Télécharge le fichier, le contrôle et remplace les intentions de l'élection."""
    telecharger = telecharger or telechargement.telecharger
    url, sha, intentions, message = JEU, None, None, None
    try:
        url = adresse_du_fichier(lire_json)
        fichier = telecharger(url, copies / ".en-cours")
        sha = telechargement.empreinte(fichier)
        try:
            intentions = lire(fichier.read_bytes().decode("utf-8"))
        except UnicodeDecodeError as erreur:
            raise FichierRefuse(f"fichier non UTF-8 : {erreur}") from erreur
        finally:
            cible = copies / election / f"intentions-{sha}.csv"
            cible.parent.mkdir(parents=True, exist_ok=True)
            if cible.exists():
                fichier.unlink()
            else:
                shutil.move(fichier, cible)
    except FichierRefuse as erreur:
        sha, message = None, f"fichier refusé : {erreur}"
    except (OSError, KeyError, TypeError, ValueError, telechargement.TelechargementRefuse) as e:
        sha, message = None, f"téléchargement impossible : {e}"
    lignes = None if sha is None else len(intentions)
    releve_id = conn.execute(
        "INSERT INTO ingest.sondage_releve (election, url, sha256, lignes, message)"
        " VALUES (%s, %s, %s, %s, %s) RETURNING releve_id",
        (election, url, sha, lignes, message),
    ).fetchone()["releve_id"]
    if intentions is not None and sha is not None:
        _remplacer(conn, election, releve_id, intentions)
    return Releve(url=url, sha256=sha, lignes=lignes, message=message)
