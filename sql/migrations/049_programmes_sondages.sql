-- Programmes (présidentielle 2027) : intentions de vote au premier tour.
-- Demande de Muthu (2 décembre 2026) : la règle « pas de sondages » du dossier de conception
-- est levée pour une page à part, /programmes/sondages, et un petit graphique par fiche.
--
-- Source : le relevé de Swipe Your President sur data.gouv.fr (Licence Ouverte 2.0), une
-- ligne par sondage, hypothèse de candidature et personne testée, avec la notice déposée à
-- la Commission des sondages. Chaque relevé remplace le précédent (le fichier contient tout
-- l'historique) ; la copie brute reste sur le disque du serveur. Le journal des relevés n'est
-- jamais effacé.

CREATE TABLE ingest.sondage_releve (
  releve_id   integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  election    text        NOT NULL CHECK (election ~ '^[0-9]{4}$'),
  url         text        NOT NULL CHECK (url LIKE 'https://%'),
  releve_le   timestamptz NOT NULL DEFAULT now(),
  -- Relevé réussi : empreinte et nombre de lignes ; échec : message, sans empreinte.
  sha256      char(64)    CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  lignes      integer     CHECK (lignes >= 0),
  message     text,
  CHECK ((sha256 IS NULL) = (lignes IS NULL))
);

COMMENT ON TABLE ingest.sondage_releve IS
  'Relevés hebdomadaires des intentions de vote (demo veiller sondages).';

CREATE TABLE stat.sondage_intention (
  election        text         NOT NULL CHECK (election ~ '^[0-9]{4}$'),
  releve_id       integer      NOT NULL REFERENCES ingest.sondage_releve,
  enquete         text         NOT NULL,  -- identifiant de l'enquête et de l'hypothèse
  institut        text         NOT NULL,
  commanditaire   text         NOT NULL,
  terrain_debut   date         NOT NULL,
  terrain_fin     date         NOT NULL CHECK (terrain_fin >= terrain_debut),
  echantillon     integer      NOT NULL CHECK (echantillon > 0),
  marge_erreur    text,                   -- telle que publiée
  hypothese       text,
  personne        text         NOT NULL,
  intention_pct   numeric(4,1) NOT NULL CHECK (intention_pct BETWEEN 0 AND 100),
  notice_url      text         NOT NULL CHECK (notice_url LIKE 'https://%'),
  PRIMARY KEY (election, enquete, personne)
);

COMMENT ON TABLE stat.sondage_intention IS
  'Intentions de vote au premier tour, en % des suffrages exprimés, une ligne par sondage, '
  'hypothèse et personne testée (dernier relevé réussi).';

GRANT SELECT, INSERT ON ingest.sondage_releve TO demo_import;
GRANT SELECT, INSERT, DELETE ON stat.sondage_intention TO demo_import;

CREATE VIEW api.sondage_intention AS
SELECT election, enquete, institut, commanditaire, terrain_debut, terrain_fin, echantillon,
       marge_erreur, hypothese, personne, intention_pct, notice_url
FROM stat.sondage_intention;

-- Dernier relevé (réussi ou non) et dernier relevé réussi, pour les pages et « Sources ».
CREATE VIEW api.sondage_releve AS
SELECT DISTINCT ON (election)
       election, url, releve_le, sha256, lignes, message,
       (SELECT max(r2.releve_le) FROM ingest.sondage_releve r2
        WHERE r2.election = r.election AND r2.sha256 IS NOT NULL) AS dernier_succes
FROM ingest.sondage_releve r
ORDER BY election, releve_le DESC;

GRANT SELECT ON api.sondage_intention, api.sondage_releve TO demo_lecture;
