"""Un lmelp d'essai : aucun essai ne contacte un vrai site."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from livres_inventes import reponse_de_lmelp


CHEMIN = "/api/applis/plugin-calibre/livres"
LIVRES = reponse_de_lmelp()


class FauxLmelp:
    """`codes` : réponse de chaque appel, la dernière se répète ; None : pas de réponse."""

    def __init__(self) -> None:
        self.codes: list[int | None] = [200]
        self.attente = 0.0
        self.appels: list[str] = []
        faux = self

        class Reponse(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                rang = len(faux.appels)
                faux.appels.append(self.path)
                time.sleep(faux.attente)
                code = faux.codes[min(rang, len(faux.codes) - 1)]
                if code is None:
                    return  # la connexion se ferme sans un mot
                corps = json.dumps({"livres": LIVRES}).encode()
                self.send_response(code if self.path == CHEMIN else 404)
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

            def log_message(self, *args: object) -> None:
                pass

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Reponse)
        self.adresse = f"http://127.0.0.1:{self.serveur.server_port}"
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()

    def arreter(self) -> None:
        self.serveur.shutdown()
        self.serveur.server_close()
