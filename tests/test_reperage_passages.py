"""Repérage des Passages d'une émission (Issue #427).

Fonction pure : Segments horodatés + livres du résumé → Passages. Testée sur
de vrais témoins (whisper.cpp -oj --max-context 0 et résumé avis_critiques),
avec des bornes de référence indépendantes de l'algorithme : l'écoute du
15/11/2026 (#391) et, pour les autres témoins, la lecture de la transcription
(passation de parole). Objectif de la spec : ±10 s.
"""

import json
from functools import cache
from pathlib import Path

import pytest

from back_office_lmelp.utils.reperage_passages import (
    LivreDuResume,
    Section,
    Segment,
    est_appel,
    livres_du_resume,
    mentionne,
    phonetique,
    prononciation,
    reperer_passages,
)


FIXTURES = Path(__file__).parent / "fixtures" / "passages"
TOLERANCE_S = 10


def charger_temoin(date: str) -> tuple[list[Segment], list[LivreDuResume]]:
    data = json.loads((FIXTURES / f"temoin_{date}.json").read_text())
    segments = [Segment(debut, fin, texte) for debut, fin, texte in data["segments"]]
    livres = livres_du_resume(data["resume"], data["livres_ecartes"])
    return segments, livres


@cache
def debuts_par_titre(date: str) -> dict[str, int]:
    segments, livres = charger_temoin(date)
    reperage = reperer_passages(segments, livres)
    return {p.livre.titre: p.debut_ms // 1000 for p in reperage.passages}


def s(mmss: str) -> int:
    minutes, secondes = mmss.split(":")
    return int(minutes) * 60 + int(secondes)


# Référence à l'écoute (#391). « Je demande à en finir avec la vie » : l'écoute
# avait retenu le « enchaînons » d'après les applaudissements (43:04) ; le
# mainteneur a accepté l'appel du critique (« Anna. », 42:51) comme début, la
# règle de passation validée dans #391 (décision consignée dans #427).
REFERENCE_2026_11_15 = {
    "Le Fondateur": "07:32",
    "Paradisi Gloria": "13:24",
    "Dans les grandes lignes": "19:20",
    "Rouge Truite": "26:53",
    "Saint Lucky Luke": "33:45",
    "Le Livre des souterrains": "40:16",
    "Vivre après": "41:51",
    "Je demande à en finir avec la vie": "42:51",
    "Comment j'ai cessé d'être une petite fasciste": "44:43",
}


# Références lues dans la transcription : la passation de parole (transition
# du présentateur pour un débattu, appel du critique pour un coup de cœur).
REFERENCE_2026_10_04 = {
    "L'Éléphant": "03:56",  # « Et j'ouvre le programme du masque… »
    "Chronique d'un royaume perdu": "10:17",  # « après ce roman bref… »
    "Je change de nom": "17:59",  # « On continue avec… »
    "Décolorer sa fille": "25:37",  # « On va parler maintenant… »
    "Un diamant dans les gravats": "32:33",  # « On termine avec… »
    "Les Noms de Feliza": "39:13",  # « on commence avec toi, Ilana »
    "Abdallah superstar": "40:51",  # « Arnaud ? »
    "Sur la route du retour": "42:17",  # « Cécile ? »
    "La Maison d'été": "44:11",  # « on termine avec toi Philippe »
}

# Ancien format : sommaire et courrier des auditeurs avant le premier débat.
REFERENCE_2024_07_21 = {
    "L'Imposture": "04:49",  # « Le livre qui ouvre le masque du jour… »
    "Ni de lait ni de laine": "16:21",  # « Arrive maintenant une autrice… »
    "L'Oiseau des Français": "23:58",  # « On continue ce masque… »
    "Bungalow": "31:45",  # « Et on termine ce masque… »
    "Petit traité du geste: Pour la beauté du sport": "37:51",  # « Patricia, … »
    "Quiche ta": "38:52",  # « … Laurent ? »
    "Baise-moi": "39:50",  # « À toi, Nelly. »
    "Légende au pluriel : La mer à la campagne": "41:21",  # « je termine… »
    "Emmanuelle Arsan, biographie d'un pseudonyme": "42:56",  # « Arnaud »
}

# Ancien format (pap). Whisper écrit « Valènes-âmes » et « Gény » pour La nuit
# de Walenhammes d'Alexis Jenni. Les deux coups de cœur de Michel Crépu,
# présentés d'un seul tenant, ne sont pas référencés (laissés au ⚠️, #421).
REFERENCE_2015_06_28 = {
    "Vernon Subutex, tome 2": "04:23",  # « Six mois après l'incroyable succès… »
    "La nuit de Walenhammes": "15:34",  # « c'est La nuit des Valènes-âmes… »
    "Numéro zéro": "24:48",  # « alors numéro 0 »
    "Soudain, seuls": "32:14",  # « Allez, soudain… »
    "Perfidia": "41:30",  # « Rapidement… Père Fidia… »
    "Jours tranquilles, brèves rencontres": "49:15",  # « … celui de Nelly d'abord »
    "Ça aussi, ça passera": "51:11",  # « Le conseil d'Olivia ? »
    "Pour Roland Barthes": "52:16",  # « Arnaud ? »
}

CAS = [
    (date, titre, debut)
    for date, reference in (
        ("2026-11-15", REFERENCE_2026_11_15),
        ("2026-10-04", REFERENCE_2026_10_04),
        ("2024-07-21", REFERENCE_2024_07_21),
        ("2015-06-28", REFERENCE_2015_06_28),
    )
    for titre, debut in reference.items()
]


@pytest.mark.parametrize("date,titre,debut", CAS)
def test_le_passage_commence_a_la_passation_de_parole_a_10_s_pres(date, titre, debut):
    debuts = debuts_par_titre(date)

    assert titre in debuts, f"« {titre} » sans Passage"
    assert abs(debuts[titre] - s(debut)) <= TOLERANCE_S, (
        f"« {titre} » commence à {debuts[titre] // 60:02d}:{debuts[titre] % 60:02d},"
        f" attendu {debut}"
    )


# ------------------------------------------------------------ cas ciblés
JENNI = LivreDuResume(
    Section.DEBATTU, "La nuit de Walenhammes", "Alexis Jenni", "Gallimard"
)


def test_un_nom_propre_deforme_par_whisper_est_reconnu_a_la_prononciation():
    assert phonetique("Gény") == phonetique("Jenni")
    assert phonetique("Valenham") == phonetique("Walenhammes")
    assert mentionne("Le nouveau roman d'Alexis Gény,", JENNI)
    assert mentionne("c'est La nuit des Valènes-âmes, chez Gallimard.", JENNI)


def test_un_nom_corrige_par_le_llm_est_reconnu_dans_la_transcription_de_whisper():
    # 23/06/2024 : whisper entend « Godet », le résumé écrit « Gaudé »
    segments, livres = charger_temoin("2024-06-23")
    gaude = next(lv for lv in livres if lv.auteur == "Laurent Gaudé")
    segment = next(
        seg for seg in segments if seg.texte.startswith("Nous sommes le vendredi 13")
    )

    assert "Godet" in segment.texte
    assert mentionne(segment.texte, gaude)


# phrases réelles de la prod : la clé fine raccourcit les noms, elle se
# compare à l'identique pour ne pas les confondre avec des mots courants
@pytest.mark.parametrize(
    "texte,auteur",
    [
        ("le dernier film de Godard,", "Laurent Gaudé"),
        ("Il est beaucoup moins pratique, quand même.", "Olivier Maulin"),
        ("l'existence des séries télé pour faire ça", "Hervé Le Tellier"),
        ("parce que j'aurais aimé", "Marius Jauffret"),
        ("C'est pour ça que je me devais au moins d'en citer", "Nathan Devers"),
        ("a aimé dans le journal Le Tigre la rubrique L'Auto-", "Paul Léautaud"),
        ("que tout le monde devrait lire avant d'aller voter", "Antoine Wauters"),
    ],
)
def test_un_mot_qui_se_prononce_autrement_qu_un_nom_n_en_est_pas_une_mention(
    texte, auteur
):
    livre = LivreDuResume(Section.DEBATTU, "Un livre", auteur)

    assert not mentionne(texte, livre)


def test_une_finale_muette_ne_se_prononce_pas_e():
    assert prononciation("Gilles") != prononciation("Gillet")
    assert prononciation("Gaude") != prononciation("Gaudé")
    assert prononciation("Fautorino") == prononciation("Fottorino")


def test_un_mot_ordinaire_du_titre_n_est_pas_compare_a_la_prononciation():
    livre = LivreDuResume(
        Section.COUP_DE_COEUR, "Jours tranquilles, brèves rencontres", "Eve Babitz"
    )

    assert not mentionne("la rencontre a eu lieu hier soir", livre)


def test_la_ponctuation_collee_a_un_nom_ne_l_empeche_pas_d_etre_reconnu():
    livre = LivreDuResume(
        Section.DEBATTU, "Ni de lait ni de laine", "Emmanuelle Salasc"
    )

    assert mentionne(
        "avec les nouveaux livres de Zadie Smith, Emmanuel Salasque,", livre
    )


@pytest.mark.parametrize(
    "texte",
    ["Arnaud ?", "Aux éditions du sous-sol. Arnaud ?", "À toi, Arnaud."],
)
def test_le_presentateur_passe_la_parole_au_critique(texte):
    assert est_appel(texte, "Arnaud Viviant")


def test_l_appel_du_critique_en_fin_de_phrase_peut_finir_par_un_point():
    assert est_appel(
        "C'est un livre absolument formidable et bouleversant. Anna.",
        "Anna Sigalevitch",
    )


def test_le_prenom_du_critique_cite_en_plein_debat_n_est_pas_un_appel():
    assert not est_appel(
        "Laurent, je ne sais pas si toi tu l'as relu récemment,", "Laurent Chalumeau"
    )


def test_un_nom_d_auteur_court_ou_second_d_un_duo_compte_comme_mention():
    luz = LivreDuResume(Section.DEBATTU, "Un diamant dans les gravats", "Luz")
    duo = LivreDuResume(Section.COUP_DE_COEUR, "Saint Lucky Luke", "Jul et Achdé")

    assert mentionne("Luz raconte la reconstruction.", luz)
    assert not mentionne("La lumière tombe sur le port.", luz)
    assert mentionne("Le scénario de Jul est très drôle.", duo)


def test_une_remarque_du_llm_entre_parentheses_n_est_pas_un_coup_de_coeur():
    resume = (
        "## 1. LIVRES DISCUTÉS AU PROGRAMME\n\n"
        "| Auteur | Titre | Éditeur | Avis |\n|---|---|---|---|\n"
        "| Luz | Un diamant dans les gravats | Stock | … |\n\n"
        "## 2. COUPS DE CŒUR DES CRITIQUES\n\n"
        "| Auteur | Titre | Éditeur | Critique | Note |\n|---|---|---|---|---|\n"
        "| Luz | Un diamant dans les gravats | Stock | (Déjà dans le programme principal) | |\n"
        "| Franck Maubert | Sur la route du retour | Arléa | Cécile Ducommun | 9 |\n"
    )

    livres = livres_du_resume(resume)

    assert [(livre.section, livre.titre) for livre in livres] == [
        (Section.DEBATTU, "Un diamant dans les gravats"),
        (Section.COUP_DE_COEUR, "Sur la route du retour"),
    ]


def test_un_coup_de_coeur_au_critique_non_nomme_reste_un_livre():
    # Émission du 06/09/2026 : le coup de cœur de l'animateur, que le LLM n'a pas
    # su nommer, est un vrai livre (« Les Dissidents » manquait aux Passages).
    resume = (
        "## 2. COUPS DE CŒUR DES CRITIQUES\n\n"
        "| Auteur | Titre | Éditeur | Critique | Note |\n|---|---|---|---|---|\n"
        "| Derf Backderf | Les Dissidents | Ça et là | (Animateur, nom non précisé) | 8 |\n"
        "| Pénélope Bagieu | Incendie canadaire à la rescousse | Gallimard Jeunesse "
        "| Anna Sigalevitch | 8 |\n"
    )

    livres = livres_du_resume(resume)

    assert [(livre.titre, livre.critique) for livre in livres] == [
        ("Les Dissidents", ""),
        ("Incendie canadaire à la rescousse", "Anna Sigalevitch"),
    ]


def test_le_dernier_passage_finit_a_10_s_de_l_ecoute():
    segments, livres = charger_temoin("2026-11-15")
    dernier = reperer_passages(segments, livres).passages[-1]

    assert dernier.livre.titre == "Comment j'ai cessé d'être une petite fasciste"
    assert abs(dernier.fin_ms // 1000 - s("46:21")) <= TOLERANCE_S


def test_un_titre_ecarte_du_resume_n_a_pas_de_passage():
    resume = (
        "## 1. LIVRES DISCUTÉS AU PROGRAMME\n\n"
        "| Auteur | Titre | Éditeur | Avis |\n|---|---|---|---|\n"
        "| Luz | Un diamant dans les gravats | Stock | … |\n"
        "| Collectif | La Pléiade | Gallimard | … |\n"
    )

    livres = livres_du_resume(resume, [{"titre": "La Pléiade", "auteur": "Collectif"}])

    assert [livre.titre for livre in livres] == ["Un diamant dans les gravats"]


def _segments(*textes: str) -> list[Segment]:
    return [Segment(i * 3000, i * 3000 + 3000, t) for i, t in enumerate(textes)]


def test_le_debat_d_un_livre_non_reconnu_est_absorbe_par_le_livre_precedent():
    modiano = LivreDuResume(Section.DEBATTU, "L'Éléphant", "Patrick Modiano")
    luz = LivreDuResume(Section.DEBATTU, "Un diamant dans les gravats", "Luz")
    # débattu entre les deux, mais whisper a déformé titre et autrice
    absent = LivreDuResume(Section.DEBATTU, "Je change de nom", "Christine Angot")
    segments = _segments(
        "On commence avec L'Éléphant de Patrick Modiano.",
        "Modiano écrit encore sur Paris.",
        "On continue avec le nouveau roman de Christian Ingo.",
        "Ce récit sur la filiation est très dur.",
        "On termine avec Un diamant dans les gravats de Luz.",
        "Luz raconte la reconstruction.",
    )

    reperage = reperer_passages(segments, [modiano, luz, absent])

    premier, second = reperage.passages
    assert reperage.sans_passage == [absent]
    assert (premier.livre, second.livre) == (modiano, luz)
    # pas de trou : le débat non reconnu (6 à 12 s) reste dans L'Éléphant
    assert premier.fin_ms == second.debut_ms == 12000


@pytest.mark.parametrize("date", ["2026-10-04", "2024-07-21"])
def test_les_coups_de_coeur_se_suivent_sans_trou_ni_recouvrement(date):
    segments, livres = charger_temoin(date)
    coups = [
        p
        for p in reperer_passages(segments, livres).passages
        if p.livre.section == Section.COUP_DE_COEUR
    ]

    assert len(coups) >= 4
    for avant, apres in zip(coups, coups[1:], strict=False):
        assert avant.fin_ms == apres.debut_ms


def test_un_coup_de_coeur_cite_seulement_avant_les_debats_n_a_pas_de_passage():
    luz = LivreDuResume(Section.DEBATTU, "Un diamant dans les gravats", "Luz")
    coup = LivreDuResume(
        Section.COUP_DE_COEUR, "Les Noms de Feliza", "Juan Gabriel Vásquez", "", "Ilana"
    )
    # deux annonces séparées par un long Segment : la médiane de la grappe
    # (1 500 ms) ne tombe sur le début d'aucun Segment
    segments = [
        Segment(0, 1000, "Au sommaire, Les Noms de Feliza de Vásquez,"),
        Segment(3000, 4000, "et Les Noms de Feliza encore, en annonce."),
        Segment(4000, 10000, "Le programme est copieux ce soir à la tribune."),
        Segment(10000, 13000, "On commence avec Un diamant dans les gravats de Luz."),
        Segment(13000, 16000, "Luz parle du deuil."),
        Segment(16000, 19000, "Luz encore, et la reconstruction."),
    ]

    reperage = reperer_passages(segments, [luz, coup])

    # annoncé au sommaire mais jamais présenté : à placer, comme un livre
    # non reconnu ; le débat de Luz garde son Passage
    assert reperage.sans_passage == [coup]
    assert [p.livre for p in reperage.passages] == [luz]


# ------------------------------------------------- mots du titre qui se suivent
GAUDE = LivreDuResume(
    Section.DEBATTU,
    "Terrasses ou Notre long baiser si longtemps retardé",
    "Laurent Gaudé",
    "Actes Sud",
)


def test_un_titre_cite_avec_un_mot_en_moins_est_reconnu_par_ses_mots_qui_se_suivent():
    # Émission du 23/06/2024, Segment de 14:27 : « long » manque et « Terrasse »
    # perd son s ; la comparaison au titre entier donne 84,9 pour un seuil de 85.
    data = json.loads((FIXTURES / "temoin_2024-06-23.json").read_text())
    texte = next(t for debut, _, t in data["segments"] if debut == 867800)

    assert "Notre baiser si longtemps retardé" in texte
    assert mentionne(texte, GAUDE)


def test_une_suite_de_mots_vides_du_titre_n_est_pas_une_mention():
    livre = LivreDuResume(Section.DEBATTU, "Des fleurs et de la neige", "Ana Ruiz")

    assert not mentionne("Il parle de son père et de la guerre.", livre)


def test_une_suite_courte_et_banale_du_titre_n_est_pas_une_mention():
    livre = LivreDuResume(Section.DEBATTU, "Le goût de la mer", "Ana Ruiz")

    assert not mentionne("Elle habite au bord de la mer.", livre)
