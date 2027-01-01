"""PROTOTYPE JETABLE : un modèle local peut-il remplacer Azure pour les avis critiques ?

Lit la base locale, n'y écrit jamais. Tout est produit dans out/ (ignoré par git).

    python banc.py choisir
    python banc.py preparer
    python banc.py generer --version v0 --lot reglage [--sans-raisonnement]
    python banc.py noter <run> | python banc.py noter azure --lot reglage

Modèle : LLM_BASE_URL (finit par /v1), LLM_API_KEY, LLM_MODEL dans .env.
"""

import argparse
import asyncio
import importlib
import json
import os
import random
import re
import sys
import time
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient


ICI = Path(__file__).parent
RACINE = ICI.parents[1]
OUT = ICI / "out"
sys.path[:0] = [str(RACINE / "src"), str(ICI)]
load_dotenv(RACINE / ".env")

from back_office_lmelp.services.avis_critiques_generation_service import (  # noqa: E402
    PHASE1_ATTEMPT_TEMPERATURES,
)
from back_office_lmelp.services.avis_critiques_generation_service import (  # noqa: E402
    avis_critiques_generation_service as service,
)
from back_office_lmelp.services.avis_extraction_service import (  # noqa: E402
    AvisExtractionService,
    cle_livre_cite,
)
from back_office_lmelp.utils.markdown_tables import ensure_table_separators  # noqa: E402
from back_office_lmelp.utils.text_utils import normalize_for_matching as norm  # noqa: E402


DIFFICILES = {"2017-04-09", "2015-06-28", "2024-07-21"}
MOIS = [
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
]
MAX_TOKENS = 24000  # le raisonnement compte dans la limite
extraction = AvisExtractionService()


def base():
    url = os.getenv("MONGODB_URL") or "mongodb://localhost:27017"
    return MongoClient(url, serverSelectionTimeoutMS=4000)["masque_et_la_plume"]


def lire(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def ecrire(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )


# ---------- échantillon ----------


def choisir(_args):
    """10 épisodes de réglage et 10 de verdict, étalés sur les années."""
    cible = OUT / "episodes.json"
    if cible.exists():
        sys.exit(f"{cible} existe déjà : on ne retire pas au sort par accident.")
    d = base()
    cache = defaultdict(list)
    for c in d.livresauteurs_cache.find({}, {"episode_oid": 1, "status": 1}):
        cache[str(c["episode_oid"])].append(c.get("status"))
    dispo = []
    for a in d.avis_critiques.find({}, {"episode_oid": 1}):
        oid = str(a["episode_oid"])
        e = d.episodes.find_one({"_id": ObjectId(oid)})
        if not e or len(e.get("transcription") or "") < 30000:
            continue
        if not cache[oid] or set(cache[oid]) != {"mongo"}:
            continue
        if not d.emissions.find_one({"episode_id": ObjectId(oid)}):
            continue
        dispo.append({"id": oid, "date": str(e["date"])[:10]})
    dispo.sort(key=lambda x: x["date"])
    dur = [x for x in dispo if x["date"] in DIFFICILES]
    reste = [x for x in dispo if x["date"] not in DIFFICILES]
    rng = random.Random(2027)
    # 17 tranches chronologiques, un tirage par tranche
    n = 20 - len(dur)
    tirage = [
        rng.choice(reste[i * len(reste) // n : (i + 1) * len(reste) // n])
        for i in range(n)
    ]
    rng.shuffle(tirage)
    k = 10 - len(dur)
    reglage = sorted(dur + tirage[:k], key=lambda x: x["date"])
    verdict = sorted(tirage[k:], key=lambda x: x["date"])
    ecrire(cible, {"reglage": reglage, "verdict": verdict})
    print(len(dispo), "disponibles")
    print("réglage", [x["date"] for x in reglage])
    print("verdict", [x["date"] for x in verdict])


# ---------- entrées figées ----------


async def _preparer():
    import aiohttp
    from bs4 import BeautifulSoup

    from back_office_lmelp.services.radiofrance_service import radiofrance_service as rf

    d = base()
    lots = lire(OUT / "episodes.json")
    critiques = list(d.critiques.find())
    async with aiohttp.ClientSession(headers=rf.http_headers) as session:
        for ep in lots["reglage"] + lots["verdict"]:
            cible = OUT / "entrees" / f"{ep['id']}.json"
            if cible.exists():
                continue
            e = d.episodes.find_one({"_id": ObjectId(ep["id"])})
            a = d.avis_critiques.find_one({"episode_oid": ep["id"]})
            em = d.emissions.find_one({"episode_id": ObjectId(ep["id"])})
            page, meta, erreur = "", {}, None
            try:
                async with session.get(
                    e["episode_page_url"], raise_for_status=True
                ) as r:
                    soup = BeautifulSoup(await r.text(), "html.parser")
                meta = rf._parse_json_ld_podcast_episode(soup)
                page = soup.get_text(separator="\n", strip=True)
            except Exception as ex:
                erreur = repr(ex)
            await asyncio.sleep(1)

            # Référence = livres rattachés à l'épisode, complétés par le cache (titres
            # du résumé, section) et les avis : le cache seul est parfois incomplet.
            livres = {
                str(lv["_id"]): {"titres": [lv["titre"]], "auteurs": [], "avis": []}
                for lv in d.livres.find({"episodes": ep["id"]})
            }
            for c in d.livresauteurs_cache.find({"episode_oid": ep["id"]}):
                f = livres.get(str(c.get("book_id")))
                if f is None:
                    print("  cache sans livre rattaché :", c.get("titre"))
                    continue
                if "programme" in c:
                    f["programme"] = bool(c["programme"])
                f["titres"].append(c.get("titre"))
                f["auteurs"].append(c.get("auteur"))
            noms = {str(c["_id"]): c["nom"] for c in critiques}
            for v in d.avis.find({"emission_oid": str(em["_id"])}):
                f = livres.get(str(v.get("livre_oid"))) or max(
                    livres.values(),
                    key=lambda x: max(
                        proche(v["livre_titre_extrait"], t) for t in x["titres"] if t
                    ),
                )
                f["titres"].append(v["livre_titre_extrait"])
                f["auteurs"].append(v["auteur_nom_extrait"])
                f.setdefault("programme", v["section"] == "programme")
                f["avis"].append(
                    {
                        "critique": noms.get(
                            str(v.get("critique_oid")), v["critique_nom_extrait"]
                        ),
                        "note": v.get("note"),
                        "section": v["section"],
                        "commentaire": v["commentaire"],
                    }
                )
            for f in livres.values():
                f.setdefault("programme", False)
            for lid, f in livres.items():
                lv = (
                    d.livres.find_one({"_id": ObjectId(lid)}) if lid != "None" else None
                )
                if lv:
                    au = d.auteurs.find_one({"_id": lv.get("auteur_id")}) or {}
                    f["titres"].insert(0, lv["titre"])
                    f["auteurs"].insert(0, au.get("nom"))
                f["titres"] = list(dict.fromkeys(t for t in f["titres"] if t))
                f["auteurs"] = list(dict.fromkeys(t for t in f["auteurs"] if t))
            ecrire(
                cible,
                {
                    **ep,
                    "transcription": e["transcription"],
                    "page": page,
                    "meta": meta,
                    "azure": a["summary"],
                    "livres": livres,
                    "critiques": [
                        [c["nom"], *(c.get("variantes") or [])] for c in critiques
                    ],
                },
            )
            print(
                ep["date"],
                f"page={len(page)} json-ld={bool(meta)}",
                f"critiques={len(meta.get('critiques', []))} livres={len(livres)}",
                f"avis={sum(len(f['avis']) for f in livres.values())}",
                erreur or "",
            )


def preparer(_args):
    asyncio.run(_preparer())


# ---------- génération ----------


def parasites(texte):
    """Lettres d'un alphabet autre que latin (chinois, cyrillique…)."""
    return [
        c
        for c in texte
        if c.isalpha()
        and not unicodedata.name(c, "").startswith(
            ("LATIN", "FEMININE", "MASCULINE", "MODIFIER")
        )
    ]


class Modele:
    def __init__(self, raisonnement):
        import openai

        for v in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            if not os.getenv(v):
                sys.exit(f"{v} manque dans .env")
        self.nom = os.environ["LLM_MODEL"]
        self.raisonnement = raisonnement
        self.client = openai.OpenAI(
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            timeout=3600,
            max_retries=0,
        )

    def appeler(self, messages, temperature, journal, etape):
        t = time.time()
        r = self.client.chat.completions.create(
            model=self.nom,
            messages=messages,
            temperature=temperature,
            max_tokens=MAX_TOKENS,
            extra_body={"chat_template_kwargs": {"enable_thinking": self.raisonnement}},
        )
        m = r.choices[0].message
        texte = m.content or ""
        pense = getattr(m, "reasoning_content", None) or ""
        journal.append(
            {
                "etape": etape,
                "temperature": temperature,
                "duree_s": round(time.time() - t),
                "fin": r.choices[0].finish_reason,
                "tokens_entree": r.usage.prompt_tokens,
                "tokens_sortie": r.usage.completion_tokens,
                "raisonnement_car": len(pense),
                "parasites": "".join(parasites(texte)),
                "brut": texte,
            }
        )
        return texte, r.choices[0].finish_reason


def metadonnees(modele, ent, journal):
    """Comme en production : JSON-LD, sinon extraction par le LLM."""
    if ent["meta"] or not ent["page"]:
        return ent["meta"]
    from back_office_lmelp.services.radiofrance_service import RadioFranceService

    class Faux:
        """Détourne l'appel Azure du service vers le modèle testé."""

        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(messages, temperature, **_):
                    from types import SimpleNamespace as S

                    txt, fin = modele.appeler(messages, temperature, journal, "meta")
                    return S(choices=[S(message=S(content=txt), finish_reason=fin)])

    rf = RadioFranceService()
    rf.client = Faux
    vrai = asyncio.wait_for
    asyncio.wait_for = lambda aw, timeout: vrai(aw, 3600)  # mesure sans couper
    try:
        return asyncio.run(rf._extract_metadata_with_llm(ent["page"]))
    finally:
        asyncio.wait_for = vrai


def generer_un(modele, prompts, ent):
    journal, res = [], {"id": ent["id"], "date": ent["date"]}
    an, mois, jour = map(int, ent["date"].split("-"))
    prompt = prompts.phase1(ent["transcription"], f" du {jour} {MOIS[mois - 1]} {an}")
    p1 = None
    for temp in PHASE1_ATTEMPT_TEMPERATURES:
        txt, fin = modele.appeler(
            [{"role": "user", "content": prompt}], temp, journal, "phase1"
        )
        txt = ensure_table_separators(txt)
        v = service._validate_markdown_format(txt)
        journal[-1]["erreurs"] = v["errors"] + (["tronqué"] if fin == "length" else [])
        if not journal[-1]["erreurs"]:
            p1 = txt
            break
    if p1 is None:
        return {**res, "statut": "echec_phase1", "journal": journal}
    meta = metadonnees(modele, ent, journal)
    res.update(phase1=p1, meta=meta, summary=p1, statut="sans_phase2")
    if meta.get("critiques"):
        txt, fin = modele.appeler(
            [
                {"role": "system", "content": prompts.PHASE2_SYSTEM},
                {"role": "user", "content": prompts.phase2(p1, meta, ent["page"])},
            ],
            0.1,
            journal,
            "phase2",
        )
        txt = ensure_table_separators(txt)
        err = service._validate_markdown_format(txt)["errors"]
        journal[-1]["erreurs"] = err + (["tronqué"] if fin == "length" else [])
        if journal[-1]["erreurs"]:
            res["statut"] = "phase2_rejetee"
        else:
            res.update(summary=txt, statut="ok")
    return {**res, "journal": journal}


def generer(args):
    modele = Modele(not args.sans_raisonnement)
    prompts = importlib.import_module(f"prompts.{args.version}")
    nom = re.sub(r"\W+", "-", modele.nom)
    run = f"{nom}_{args.version}_{'sans' if args.sans_raisonnement else 'avec'}_{args.lot}"
    eps = lire(OUT / "episodes.json")[args.lot][: args.limite]
    for ep in eps:
        cible = OUT / "runs" / run / f"{ep['date']}_{ep['id']}.json"
        if cible.exists():
            continue
        res = generer_un(modele, prompts, lire(OUT / "entrees" / f"{ep['id']}.json"))
        ecrire(cible, res)
        j = res["journal"]
        print(
            ep["date"],
            res["statut"],
            f"{sum(x['duree_s'] for x in j)}s",
            f"{len(j)} appels",
            [x.get("erreurs") for x in j if x.get("erreurs")],
            flush=True,
        )
    print("run :", run)


# ---------- mesures automatiques ----------


def proche(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) >= 5 and (a in b or b in a):
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def affinite(titre, auteur, ref):
    t = max((proche(titre, x) for x in ref["titres"]), default=0)
    a = max((proche(auteur, x) for x in ref["auteurs"]), default=0)
    if t >= 0.8 or (a >= 0.8 and t >= 0.45):
        return t + a
    return 0


def critique_canonique(nom, critiques):
    score, canon = max(
        (max(SequenceMatcher(None, norm(nom), norm(v)).ratio() for v in c), c[0])
        for c in critiques
    )
    return canon if score >= 0.8 else nom


def noter_un(ent, summary):
    avis = extraction.extract_avis_from_summary(summary, "x")
    gen = {}
    for a in avis:
        cle = cle_livre_cite(a["livre_titre_extrait"], a["auteur_nom_extrait"])
        g = gen.setdefault(
            cle,
            {
                "titre": a["livre_titre_extrait"],
                "auteur": a["auteur_nom_extrait"],
                "section": a["section"],
                "avis": {},
            },
        )
        g["avis"][critique_canonique(a["critique_nom_extrait"], ent["critiques"])] = a
    paires = sorted(
        (
            (affinite(g["titre"], g["auteur"], r), k, lid)
            for k, g in gen.items()
            for lid, r in ent["livres"].items()
        ),
        key=lambda x: -x[0],
    )
    lien, pris = {}, set()
    for s, k, lid in paires:
        if s and k not in lien and lid not in pris:
            lien[k] = lid
            pris.add(lid)
    # Un même livre sur deux lignes, à une lettre près : on réunit ses avis.
    for s_, k, lid in paires:
        if k not in lien and s_ >= 1.8:
            jumeau = next(j for j, x in lien.items() if x == lid)
            gen[jumeau]["avis"].update(gen.pop(k)["avis"])
            lien[k] = None
    lien = {k: lid for k, lid in lien.items() if lid}

    def lib(r):
        return f"{r['titres'][0]} ({(r['auteurs'] or ['?'])[0]})"

    out = {
        "livres_ref": len(ent["livres"]),
        "programme_absents": [
            lib(r) for i, r in ent["livres"].items() if i not in pris and r["programme"]
        ],
        "coups_absents": [
            lib(r)
            for i, r in ent["livres"].items()
            if i not in pris and not r["programme"]
        ],
        "en_plus": [
            f"{g['titre']} ({g['auteur']}) [{g['section']}]"
            for k, g in gen.items()
            if k not in lien
        ],
        "mauvaise_section": [],
        "notes_2pts": [],
        "avis_absents": [],
        "avis_en_plus": [],
        "avis_ref": 0,
        "avis_communs": 0,
        "ecart_notes": [],
        "parasites": "".join(parasites(summary)),
    }
    for k, lid in lien.items():
        g, r = gen[k], ent["livres"][lid]
        if (g["section"] == "programme") != r["programme"]:
            out["mauvaise_section"].append(lib(r))
        ref = {a["critique"]: a for a in r["avis"]}
        out["avis_ref"] += len(ref)
        for c, a in ref.items():
            b = g["avis"].get(c)
            if not b:
                out["avis_absents"].append(f"{c} / {lib(r)}")
                continue
            out["avis_communs"] += 1
            if a["note"] is None or b["note"] is None:
                continue
            e = b["note"] - a["note"]
            out["ecart_notes"].append(e)
            if abs(e) >= 2:
                out["notes_2pts"].append(
                    f"{c} / {lib(r)} : réf {a['note']}, modèle {b['note']}"
                )
        out["avis_en_plus"] += [f"{c} / {lib(r)}" for c in g["avis"] if c not in ref]
    return out


def noter(args):
    if args.run == "azure":
        res = [
            (e["date"], e["id"], lire(OUT / "entrees" / f"{e['id']}.json")["azure"], [])
            for e in lire(OUT / "episodes.json")[args.lot]
        ]
    else:
        res = []
        for p in sorted((OUT / "runs" / args.run).glob("*.json")):
            r = lire(p)
            res.append((r["date"], r["id"], r.get("summary"), r["journal"]))
    tout, total = {}, defaultdict(int)
    for date, oid, summary, journal in res:
        if not summary:
            total["echecs"] += 1
            print(f"\n== {date} ÉCHEC")
            continue
        n = noter_un(lire(OUT / "entrees" / f"{oid}.json"), summary)
        tout[date] = n
        print(
            f"\n== {date} livres réf {n['livres_ref']}, avis réf {n['avis_ref']}, "
            f"durée {sum(j['duree_s'] for j in journal)}s"
        )
        for k, v in n.items():
            if k == "ecart_notes":
                total["notes_comparees"] += len(v)
                total["somme_ecarts_abs"] += sum(map(abs, v))
            elif isinstance(v, int):
                total[k] += v
            else:
                total[k] += len(v)
                if v and args.detail:
                    print(f"  {k}: {v}")
        total["parasites_avant_reprise"] += sum(len(j["parasites"]) for j in journal)
    print("\nTOTAL", json.dumps(total, ensure_ascii=False, indent=1))
    ecrire(
        OUT / "notes" / f"{args.run}_{args.lot if args.run == 'azure' else ''}.json",
        {"total": total, "episodes": tout},
    )


p = argparse.ArgumentParser()
sp = p.add_subparsers(required=True)
sp.add_parser("choisir").set_defaults(f=choisir)
sp.add_parser("preparer").set_defaults(f=preparer)
g = sp.add_parser("generer")
g.add_argument("--version", default="v0")
g.add_argument("--lot", default="reglage")
g.add_argument("--sans-raisonnement", action="store_true")
g.add_argument("--limite", type=int)
g.set_defaults(f=generer)
n = sp.add_parser("noter")
n.add_argument("run")
n.add_argument("--lot", default="reglage")
n.add_argument("--detail", action="store_true")
n.set_defaults(f=noter)
if __name__ == "__main__":
    a = p.parse_args()
    a.f(a)
