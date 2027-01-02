# CLAUDE.md

This file provides quick guidance to Claude Code (claude.ai/code) when working with code in this repository.

**📘 For detailed explanations, patterns, and best practices**, see [Claude AI Development Guide](docs/dev/claude-ai-guide.md).

## Project Overview

Full-stack application for managing database related to lmelp project. Its
user-visible name is **lmelp** (PWA, page titles, API title) — this repo replaces
the decommissioned Streamlit `lmelp` app; `back-office-lmelp` is only the repo name.
- **Backend**: Python FastAPI with MongoDB integration + Calibre SQLite (optional)
- **Frontend**: Vue.js 3 SPA with Vite build system
- **Environment**: VS Code devcontainers (Docker-based)
- **Dual toolchains**: uv (Python) + npm (Node.js)

## Environment Setup

**IMPORTANT**: Activate the Python virtual environment once per bash session:

```bash
source /tmp/venv/bin/activate
```

This enables direct use of tools like `ruff`, `mypy`, `pytest`, `mkdocs` without the `uv run` prefix.

**CRITICAL** : la version de `ruff` installée dans le venv peut différer de celle épinglée par pre-commit (`.pre-commit-config.yaml`) — un `ruff check` direct peut donc passer localement puis échouer au commit (ou l'inverse). Le hook mypy, lui, tourne dans le venv (`uv run --active mypy`, version de `uv.lock`) et vérifie tout le périmètre `[tool.mypy] files` (`src/` et `tests/`) quels que soient les fichiers passés ; `mypy` lancé seul vérifie le même périmètre. Avant de committer, déclencher les hooks **via pre-commit**, en ciblant le hook précis plutôt que toute la suite :

```bash
# Un hook précis (id exact dans .pre-commit-config.yaml : ruff, ruff-format, mypy)
pre-commit run mypy --files <fichier1> <fichier2> ...
pre-commit run ruff --files <fichier1> <fichier2> ...
pre-commit run ruff-format --files <fichier1> <fichier2> ...

# Tous les hooks sur des fichiers précis, ou sur tout le repo
pre-commit run --files <fichier1> <fichier2> ...
pre-commit run --all-files
```

## Essential Commands

### Backend Commands

```bash
# Install dependencies
uv pip install -e .
pre-commit install

# Add a new dependency (updates pyproject.toml AND installs simultaneously)
uv add --active <package-name>

# After editing pyproject.toml by hand: update and commit uv.lock
# (the devcontainer installs uv.lock untouched, CI checks it is up to date)
uv lock

# Run backend (automatic port selection)
PYTHONPATH=/workspaces/back-office-lmelp/src python -m back_office_lmelp.app

# Linting and formatting
ruff check . --output-format=github
ruff format .
mypy

# Tests
PYTHONPATH=/workspaces/back-office-lmelp/src pytest tests/ -v --cov=src --cov-report=term-missing

# Pre-commit hooks
pre-commit run --all-files
```

### Frontend Commands

**IMPORTANT**: Always use absolute paths to avoid directory confusion.

```bash
# Install dependencies
cd /workspaces/back-office-lmelp/frontend && npm ci

# Tests
cd /workspaces/back-office-lmelp/frontend && npm test -- --run

# Development server
cd /workspaces/back-office-lmelp/frontend && npm run dev

# Build for production
cd /workspaces/back-office-lmelp/frontend && npm run build
```

### Development Scripts

```bash
# Start both backend and frontend
./scripts/start-dev.sh
```

**CRITIQUE avant de démarrer un serveur pour tester une nouvelle fonctionnalité** : vérifier qu'aucune instance backend/frontend ne tourne déjà, et arrêter l'ancienne avant d'en relancer une nouvelle.

```bash
# Vérifier l'état actuel avant de lancer start-dev.sh
/workspaces/back-office-lmelp/.claude/get-services-info.sh
```

**Pourquoi c'est critique** : `vite.config.js` lit le fichier de découverte unifié (`.dev-ports.json`) pour configurer sa cible de proxy `/api` **une seule fois, au démarrage du process Vite** (pas à chaque requête). Si un ancien process backend tourne encore (démarré une session précédente, jamais arrêté) en même temps qu'un nouveau lancé par `start-dev.sh`, le frontend peut se retrouver avec un proxy pointant vers le mauvais port — symptôme typique : `curl` direct sur le backend répond `200` avec les bonnes données, mais le même appel via le frontend (`/api/...`) renvoie `404`, alors que `.dev-ports.json` contient pourtant le bon port. Un nouveau endpoint fraîchement ajouté au backend semble alors "ne pas exister" côté frontend alors qu'il fonctionne parfaitement en direct.

**Comment l'éviter** : avant `./scripts/start-dev.sh`, toujours vérifier qu'aucun ancien process n'est actif (`get-services-info.sh` ou `ps aux | grep back_office_lmelp.app`). Si un ancien process traîne, l'arrêter proprement (jamais `kill -9` à l'aveugle — identifier le PID exact via le script de découverte, puis `kill <PID>`) avant de relancer.

**Pour arrêter les services, utiliser `./scripts/start-dev.sh --stop`** (et `--restart` pour relancer) plutôt qu'un `kill` à la main : le script tue proprement les groupes de processus, alors qu'un `kill` sur les PID de `.dev-ports.json` laisse les processus `vite` enfants en vie (orphelins, ports décalés `54322`/`5174`). Ne pas non plus utiliser `pkill`/`pgrep -f` dont le motif figure dans la commande elle-même : le shell qui l'exécute se tue avant la fin du nettoyage. Lancer les services une seule fois, les laisser tourner pendant toutes les vérifications, les arrêter à la fin, et ne relancer que si le code backend a changé.

**Après un `kill` manuel, vérifier que le process est bien mort (`ps -p <PID>`) avant de considérer le nettoyage terminé** — ne pas se fier uniquement à l'absence d'erreur de la commande `kill`. Sur plusieurs cycles rapprochés de redémarrage manuel (arrêt → relance → arrêt → relance, typique d'une session de debug qui recharge le code à chaque fix), il est facile de perdre le fil de quel PID correspond à quel cycle : `start-dev.sh` supprime et recrée `.dev-ports.json` à chaque lancement (voir le script, section cleanup en début de fichier), donc le fichier reflète toujours le dernier cycle lancé — mais un process d'un cycle précédent qui n'aurait pas reçu son signal d'arrêt (ex: kill sur le mauvais PID, ou terminal fermé sans `Ctrl+C`) continue de tourner en arrière-plan, invisible dans le fichier de découverte mais bien vivant sur le port qu'il occupait. `ps aux | grep back_office_lmelp.app` (sans filtrer sur un PID précis) reste le moyen le plus fiable de repérer un orphelin de ce type.

**CRITIQUE : toujours lancer `start-dev.sh` avec `nohup ... & disown`, jamais un simple `&`, quand l'outil qui l'invoque (ex: l'outil Bash de Claude Code) termine son propre shell juste après avoir passé la commande** :

```bash
# ✅ CORRECT - survit à la fin du shell parent
nohup ./scripts/start-dev.sh > /tmp/start-dev.log 2>&1 &
disown

# ❌ RISQUÉ - tué par SIGHUP quand le shell parent (l'appel d'outil Bash) se termine
./scripts/start-dev.sh &
```

**Pourquoi c'est critique** (Issue #299) : un job d'arrière-plan non protégé (`nohup`) ni détaché (`disown`) reçoit `SIGHUP` quand le shell qui l'a lancé se termine — ce qui arrive systématiquement à la fin d'un appel d'outil Bash de Claude Code. Le script trape désormais aussi `SIGHUP` (en plus de `SIGINT`/`SIGTERM`) pour exécuter son `cleanup()` dans ce cas plutôt que d'être tué immédiatement sans nettoyage — mais `nohup ... & disown` reste la protection de premier niveau : elle évite que le signal n'atteigne le script, plutôt que de compter uniquement sur le trap pour réagir une fois le signal reçu.

**`.dev-ports.json` n'est volontairement PAS dans `.gitignore`** : le laisser apparaître dans `git status` permet de voir visuellement sa création/suppression par `start-dev.sh`, ce qui aide à détecter un cleanup qui ne s'est pas fait correctement (fichier resté présent après arrêt des services). Faire simplement attention à ne pas le commit par erreur (`git status` avant un `git add`/commit) — ce n'est pas dramatique si ça arrive, mais autant l'éviter.

### PWA Icons

The PNG/ICO icons in `frontend/public/` (favicons, `android-chrome-*`, `maskable-icon-*`)
are **generated** — never edit or replace them by hand:

```bash
python scripts/generate_favicons.py
```

It composes the mask + feather of `gimp_favicon/favicon.png` (green) with the database of
`gimp_favicon/favicon_back-office-lmelp.png` (pink) on a flat green background. Maskable
icons must stay fully opaque with the motif inside the central 80 % disc;
`tests/test_generate_favicons.py` checks both the generator and the committed files.
Keep scripts out of `frontend/public/`: everything there is copied as-is into the
published build.

### Documentation Commands

```bash
# Serve documentation locally (port 8000)
mkdocs serve

# Build documentation
mkdocs build --strict
```

## Project Structure

```
├── src/back_office_lmelp/      # Backend Python (FastAPI, services, models)
├── frontend/                   # Frontend Vue.js (components, views, tests)
├── tests/                      # Backend tests (pytest)
├── docs/                       # Documentation (MkDocs)
├── scripts/                    # Development scripts
├── .claude/                    # Auto-discovery scripts, commands, skills
├── docs/agents/                # Matt Pocock skills config (issues, labels, domain)
└── TEMPLATE_VERSION            # PyFoundry version (updated by cruft update)
```

## Code Quality Standards

### Backend (Python)
- **Linting**: Ruff (replaces flake8, black, isort)
- **Type Checking**: MyPy with progressive strictness
- **Line Length**: 88 characters maximum
- **Python Version**: 3.11+

### Frontend (Vue.js/TypeScript)
- **Testing**: Vitest with @vue/test-utils
- **Build**: Vite 5.0+
- **Node Version**: 18+

### Pre-commit Hooks
**CRITICAL**: Always run before committing:
```bash
pre-commit run --all-files
```

Pre-commit automatically blocks commits if:
- Ruff linting fails
- MyPy type checking fails
- Security issues detected (detect-secrets)
- File formatting is inconsistent

## Testing

### Backend Tests
```bash
PYTHONPATH=/workspaces/back-office-lmelp/src uv run pytest tests/ -v
```

### Frontend Tests
```bash
cd /workspaces/back-office-lmelp/frontend && TZ=UTC NODE_OPTIONS="--no-experimental-webstorage" npm test -- --run
```

**Why both variables** (the CI runs neither issue): Node 26 exposes a native,
experimental `localStorage` that shadows jsdom's — every component reading
`localStorage` then fails with `Cannot read properties of undefined (reading
'getItem')` (~180 failures, also on `main`). `TZ=UTC` matches the CI timezone,
which some date-formatting tests assume.

## Development Workflow

### Test-Driven Development (TDD)
**ALWAYS follow TDD for all code changes with INCREMENTAL approach**:

**CRITICAL - The Incremental TDD Cycle:**

1. **Start with ONE high-level test** that captures the real business problem
   - ❌ BAD: Writing all unit tests for non-existent functions (`_is_title_truncated`, `fetch_full_title_from_url`, etc.)
   - ✅ GOOD: Write ONE integration test showing `verify_book()` returns wrong title (business problem)

2. **Make it fail for the RIGHT reason**
   - First RED should be: "Expected 'Full Title' but got 'Truncated Title...'" (business failure)
   - NOT: "AttributeError: function doesn't exist" (technical failure)
   - Add minimal stub functions returning dummy values to see the real failure

3. **Implement incrementally, ONE function at a time**
   - Fix the high-level test by adding detection logic
   - When you need a helper function, write its test FIRST, then implement
   - Each cycle: ONE test → ONE minimal implementation → GREEN

4. **Example - Issue #88 (Truncated Titles):**
   ```python
   # Step 1: High-level test (integration)
   def test_verify_book_should_return_full_title_not_truncated():
       result = verify_book("Full Title", "Author")
       assert result["babelio_suggestion_title"] == "Full Title"
       # NOT: "Full Title..." ← This is the REAL problem to fix

   # Step 2: Run test → Fails because returns "Full Title..."
   # Step 3: Add stub: def _is_title_truncated(title): return False
   # Step 4: Test still fails (good! Real business problem visible)

   # Step 5: Write unit test for the helper
   def test_should_detect_truncated_title():
       assert _is_title_truncated("Title...") is True

   # Step 6: Run test → Fails (returns False)
   # Step 7: Implement _is_title_truncated() → GREEN
   # Step 8: Continue incrementally for scraping logic...
   ```

**Why this matters:**
- Writing all tests at once hides the real problem behind technical errors
- You can't verify each small step independently
- Harder to debug when multiple things are broken at once
- Violates the "minimal change" principle of TDD

**Never implement code without corresponding tests, and never write tests faster than you implement code.**

### Backend Testing - Key Rules

**CRITICAL Rules** (see [detailed guide](docs/dev/claude-ai-guide.md) for explanations):

1. **Mock external dependencies** (MongoDB, APIs, services) - NO real database connections in unit tests

2. **Create mocks from real API responses** - NEVER invent mock structures
   - ❌ BAD: `const mock = { _id: '123', user_name: 'John' }` (invented)
   - ✅ GOOD: First check real API/MongoDB, then copy exact structure
   - Example: `curl $API_URL/endpoint | jq '.[0]'` or `mcp__MongoDB__find --collection "..." --limit 1`
   - **Why critical**: Tests can pass with invented mocks but fail in production (see Issue #96, #148)
   - **Type handling**: MongoDB `distinct()` may return different types than `find()` - verify with real data

3. **CRITICAL: Use real data types in mocks** - Match exact types from source systems (Issue #150)
   - ❌ BAD: `mock_episode = {"date": "2022-04-24T00:00:00"}` (string, but MongoDB returns datetime)
   - ✅ GOOD: `mock_episode = {"date": datetime(2022, 4, 24)}` (actual MongoDB type)
   - **Why critical**: Type mismatches cause runtime errors that tests don't catch
   - **How to verify**: Use MCP tools or curl to inspect real data types BEFORE writing mocks
   - **Example error**: `"T" in episode_date` fails when `episode_date` is datetime, not string
   - **Prevention**: Always check `type(field_value)` on real data before mocking

4. **MANDATORY: Verify MongoDB field types with collection-schema BEFORE any implementation** (Issue #154)
   - **NEVER assume field types** - String vs ObjectId confusion causes production bugs
   - **Always run**: `mcp__MongoDB__collection-schema --database "masque_et_la_plume" --collection "collection_name"`
   - **Example**: `avis_critiques.episode_oid` is **String**, but `episodes._id` is **ObjectId** → requires conversion
   - ❌ BAD: `find({"_id": {"$in": distinct("episode_oid")}})` - Type mismatch! String ≠ ObjectId
   - ✅ GOOD: `find({"_id": {"$in": [ObjectId(id) for id in distinct("episode_oid")]}})` - Explicit conversion
   - **Critical fields to verify**:
     - `_id` fields (usually ObjectId, but check!)
     - Foreign key fields (`episode_oid`, `book_id`, etc.) - may be String or ObjectId
     - Date fields (Date vs String)
   - **When to check**: Before ANY new endpoint, query, or aggregation implementation
   - **Why mocks don't catch this**: Mocks return data directly without executing real MongoDB queries
     - ❌ `mock.find.return_value = [...]` bypasses type validation
     - ✅ Add explicit assertions in tests: `assert all(isinstance(id, ObjectId) for id in ids_list)`
     - See [test_api_critiques_endpoints.py:199-208](tests/test_api_critiques_endpoints.py#L199-L208) for example

5. **Use helper function pattern** for services with complex dependencies

6. **Patch singleton instances** directly when using local imports

7. **Verify database updates** with `mock_collection.update_one.assert_called_with(...)`

8. **Mock MongoDB cursors to match actual code patterns**:
   ```python
   # ❌ BAD - Mock doesn't match code usage
   mock_collection.find.return_value.sort.return_value.limit.return_value = data
   # Code does: list(collection.find().sort()) → .limit() never called

   # ✅ GOOD - Mock matches actual pattern
   mock_collection.find.return_value.sort.return_value = iter(data)
   # Code does: list(collection.find().sort()) → consumes iterator
   ```

9. **Skip tests conditionally for external services**:
   ```python
   skip_if_no_service = pytest.mark.skipif(
       os.getenv("SERVICE_ENDPOINT") is None,
       reason="Service non configuré (CI/CD)"
   )

   @skip_if_no_service
   def test_external_api_call(self):
       """Test s'exécute uniquement si SERVICE_ENDPOINT configuré."""
       # Test with real service credentials
   ```

10. **`pytest-timeout` est configuré globalement (`timeout = 15` dans `pyproject.toml`) comme garde-fou contre les mocks incomplets** (Issue #290) :
    - Un test qui mocke `verify_book()`/`search_episode_page_url()` (ou toute fonction qui enchaîne plusieurs appels HTTP internes) doit mocker **toutes** les méthodes de scraping réellement traversées par le chemin de code exercé, pas seulement celle qu'il prétend tester.
    - Exemple concret : `BabelioService.verify_book()` appelle `fetch_author_url_from_page()` **inconditionnellement** dès qu'un livre est trouvé (indépendamment du score de confiance) — un test qui ne mocke que `search()` déclenche un vrai GET HTTP invisible tant que le service externe répond vite, mais bloque le test ~10-30s (voire indéfiniment) dès que ce service est indisponible.
    - Si un test `FAILED ... Timeout (>15.0s)` apparaît, lire le log applicatif juste avant (`Erreur scraping éditeur/titre/auteur pour <url>: ...`) pour identifier précisément quelle méthode manque — ne pas deviner à partir du nom du test.
    - Un test légitimement plus lent que 15s (pas un mock manquant) doit utiliser `@pytest.mark.timeout(N)` dédié plutôt que d'augmenter le défaut global.

11. **`src.back_office_lmelp...` vs `back_office_lmelp...` — deux imports différents chargent DEUX copies distinctes du même module** (Issue #304) :
    - Quelques fichiers de test legacy (ex: `test_api_refactoring.py`) importent via `from src.back_office_lmelp.app import app`, alors que le reste de la suite utilise `from back_office_lmelp.app import app` (sans préfixe). Python traite ces deux chemins comme des modules **distincts** dans `sys.modules` — une classe définie dans ce module (ex: une exception custom) existe alors en DEUX exemplaires : même nom qualifié affiché dans les tracebacks, mais `isinstance()`/`is` renvoie `False` entre les deux.
    - **Symptôme caractéristique** : un test passe en isolation mais échoue selon la combinaison d'autres fichiers exécutés avant lui dans la même session pytest (non-déterministe par ordre de collecte, pas par timing) — typiquement un `except MonException:` qui ne catche pas alors que le code semble correct à la lecture.
    - **Diagnostic rapide** : comparer `id(ClasseAttendue)` vs `id(type(exception_reçue))`, ou `ClasseAttendue is type(exception_reçue)`, plutôt que de re-vérifier la logique métier qui est probablement correcte.
    - **Fix pragmatique** (sans toucher aux imports `src.` legacy, trop risqué à grande échelle) : dans le code de production qui catche l'exception, comparer par nom (`type(e).__name__ == "MonException"`) plutôt que `except MonException:` — inoffensif, une seule copie du module tourne réellement en production.

12. **Un test ne touche jamais au vrai `.dev-ports.json`** : le nettoyage de l'app (`signal_handler()`, fin de `main()`) supprime `PortDiscovery.get_unified_port_file_path()`, soit `Path.cwd() / ".dev-ports.json"` — le fichier des services de dev en cours quand pytest tourne depuis la racine du repo. Patcher ce chemin vers `tmp_path`. La fixture autouse `_protect_real_dev_ports_file` (`tests/conftest.py`) remet le fichier en place et fait échouer le test qui l'a modifié.

### Frontend Testing - Key Rules

1. **Reset mocks between tests**: Use `vi.resetAllMocks()` in `beforeEach`
2. **Prefer `mockResolvedValueOnce`** over persistent `mockImplementation`
3. **Watch for mock pollution**: Closures in `mockImplementation` persist across tests
4. **Direct method calls over button triggers** for reliable state access:
   ```javascript
   // ❌ AVOID - wrapper.vm.error may be null after trigger
   const button = wrapper.find('button');
   await button.trigger('click');
   expect(wrapper.vm.error).toBeTruthy();  // May fail

   // ✅ PREFER - Direct method call guarantees state synchronization
   wrapper.vm.selectedValue = 'test';
   await wrapper.vm.$nextTick();
   await wrapper.vm.methodUnderTest();
   expect(wrapper.vm.error).toBeTruthy();  // Reliable
   ```

### Vue.js UI Patterns et Charte Graphique

**Pour les patterns UI détaillés et les conventions visuelles**, voir [Charte graphique et patterns UI Vue.js](docs/dev/vue-ui-patterns.md).

**Règles critiques :**
- **Chargement parallèle** : Utiliser `Promise.all()` dans `mounted()` pour afficher toutes les stats simultanément
- **Propriétés calculées** : Retourner `null` si des composants sont encore en chargement
- **Pattern à 3 états** : loading → error → data → empty

### Axios - Pattern URLs Relatives

**TOUJOURS utiliser des URLs relatives** pour les appels API axios :

```javascript
// ✅ CORRECT - URL relative (fonctionne en dev et prod)
const response = await axios.get('/api/books/duplicates/statistics');
const result = await axios.post('/api/books/duplicates/merge', {
  url_babelio: url,
  book_ids: ids
});

// ❌ MAUVAIS - URL absolue (ne fonctionne qu'avec un serveur spécifique)
const response = await axios.get('http://localhost:8000/api/books/duplicates/statistics');
```

**Pourquoi :**
- Les URLs relatives fonctionnent automatiquement en dev (proxy Vite) et en prod
- Évite le hardcoding de l'URL du backend
- Compatible avec les déploiements multi-environnements
- Le proxy Vite (configuré dans `vite.config.js`) redirige automatiquement `/api/*` vers le backend

**Configuration du proxy** (déjà en place dans `frontend/vite.config.js`) :
```javascript
server: {
  proxy: {
    '/api': 'http://localhost:8000'
  }
}
```

### FastAPI Best Practices

**CRITICAL**: Two common patterns that cause production bugs:

1. **Route Order Matters** - Specific routes MUST come BEFORE parametric routes:
   ```python
   @app.get("/api/episodes/all")        # ✅ Specific FIRST
   @app.get("/api/episodes/{id}")       # ✅ Parametric AFTER
   ```
   ❌ Wrong order causes `/api/episodes/all` to match `{id}="all"` → 404 error

2. **REST Idempotence** - Use `matched_count` not `modified_count` for MongoDB updates:
   ```python
   result = collection.update_one({"_id": id}, {"$set": {"field": value}})
   return bool(result.matched_count > 0)  # ✅ Idempotent
   # NOT: result.modified_count > 0       # ❌ Fails if already in desired state
   ```

3. **Optional Pydantic body — a missing body is NOT the same as `{}`** (Issue #309):
   a route parameter typed as a Pydantic model, even with every field
   defaulted, still requires the request body to be *present* unless the
   **parameter itself** has a default instance:
   ```python
   class TriggerRequest(BaseModel):
       trigger: str = "manual"  # every field has a default…

   # ❌ WRONG - a POST with NO body at all still returns 422, despite the
   # model's own defaults — FastAPI distinguishes "body absent" from "body {}"
   @app.post("/api/x/start")
   async def start(request: TriggerRequest) -> JSONResponse: ...

   # ✅ CORRECT - default instance on the parameter makes the whole body optional
   _default_trigger_request = TriggerRequest()  # module-level singleton

   @app.post("/api/x/start")
   async def start(
       request: TriggerRequest = _default_trigger_request,
   ) -> JSONResponse: ...
   ```
   **Why not `TriggerRequest()` inline as the default**: ruff's `B008` rule
   forbids a function call in argument defaults (evaluated once at import
   time, a classic mutable-default footgun even though Pydantic models are
   normally safe here) — define the instance as a module-level singleton
   right after the class instead.
   **Regression test that actually catches this**: a client call with no
   `json=` kwarg at all (not `json={}`) asserting `200`, not `422` — a test
   that always passes `json={"trigger": "manual"}` never exercises the
   missing-body path and would miss this exact bug.

**Details**: See [FastAPI Route Patterns](docs/dev/claude-ai-guide.md#fastapi-route-patterns) in developer guide.

### A Book's Publisher Is Text or a Reference — Read Both

A book carries **either** a text `editeur` (older books) **or** an `editeur_id` (ObjectId,
collection `editeurs`) with no text field: every create or refresh `$unset`s the text.
Reading `livre.get("editeur")` alone shows nothing for recent books, and the UI then falls
back to `editeur_extrait` (the LLM summary's publisher), hiding the one the user validated.

- **Display**: call `mongodb_service.fill_editeur_names(livres)` on the fetched books
  (one batched query, text wins), then read `livre["editeur"]`. A `$project` must keep
  `editeur_id`.
- **Search by publisher**: match `editeur` **and** `editeur_id ∈` the ids of `editeurs`
  whose `nom` matches (`search_emissions` does both).
- **UI**: show `avis.editeur || avis.editeur_extrait`, never `editeur_extrait` alone.

### `livres.episodes` and `livres.avis_critiques` Hold Strings Only — MongoDB Enforces It

The backend sets a `$jsonSchema` validator on `livres` at startup
(`poser_validateur_livres()`, `moderate`): an ObjectId or `null` written to these lists
raises `WriteError`. Convert with `str()` before writing, including values copied from
another document. `mongomock` ignores validators: check such a write against a real
MongoDB (`tests/test_validateur_livres.py`).

### Livres avec Co-Auteurs - Limitation Modèle Actuel

**IMPORTANT** : Le modèle de données actuel ne supporte **qu'un seul auteur par livre** via le champ `auteur_id`.

**Modèle actuel** (collection `livres`) :
```python
{
  "_id": ObjectId(...),
  "titre": str,
  "auteur_id": ObjectId(...),  # ⚠️ UN SEUL auteur
  "url_babelio": str,
  "editeur_id": ObjectId(...),  # Réf. collection editeurs (Issue #189)
  "episodes": list[str],
  ...
}
```

**Conséquences pour les livres avec co-auteurs** :
- ❌ Les livres avec plusieurs auteurs ne peuvent être correctement représentés
- ⚠️ Lors de la détection de doublons : un livre avec co-auteurs pourrait avoir plusieurs entrées (une par auteur)
- ⚠️ La fusion de doublons vérifie que `auteur_id` est identique → rejette les fusions si auteurs différents

**Stratégie actuelle** :
- **Solution de contournement** : Choisir un auteur principal par livre
- **Données Babelio** : Le scraping récupère le nom complet depuis Babelio qui peut inclure plusieurs auteurs dans le champ `nom` de la collection `auteurs`

**Évolutions futures possibles** :
- Modèle avec `auteur_ids: list[ObjectId]` pour supporter plusieurs auteurs
- Nécessiterait la migration de toutes les données existantes
- Impact sur la validation bibliographique et la détection de doublons

## Auto-Discovery System

### Service Discovery Commands

```bash
# Get service overview
/workspaces/back-office-lmelp/.claude/get-services-info.sh

# Get backend URL (most common)
/workspaces/back-office-lmelp/.claude/get-backend-info.sh --url

# Get frontend URL
/workspaces/back-office-lmelp/.claude/get-frontend-info.sh --url

# Check backend status
/workspaces/back-office-lmelp/.claude/get-backend-info.sh --status

# Check backend freshness (needs restart?)
/workspaces/back-office-lmelp/.claude/check-backend-freshness.sh
```

### API Testing Workflow

**Pattern recommandé pour Claude Code** (bash -c avec point-virgule):

```bash
# Health check
bash -c 'BACKEND_URL=$(/workspaces/back-office-lmelp/.claude/get-backend-info.sh --url); curl "$BACKEND_URL/" 2>/dev/null'

# Get stats
bash -c 'BACKEND_URL=$(/workspaces/back-office-lmelp/.claude/get-backend-info.sh --url); curl "$BACKEND_URL/api/stats" 2>/dev/null | jq'

# API schema discovery
bash -c 'BACKEND_URL=$(/workspaces/back-office-lmelp/.claude/get-backend-info.sh --url); curl "$BACKEND_URL/openapi.json" 2>/dev/null | jq ".paths | keys[]"'
```

## Playwright MCP — Vérification visuelle

**Pour toute modification graphique/UI (CSS, layout, composants Vue)**, utiliser systématiquement Playwright MCP (`mcp__playwright__*`) pour vérifier visuellement le résultat avant de considérer la tâche terminée — ne pas se contenter de lire le code ou les tests unitaires (jsdom ne calcule pas de vrai layout CSS).

**Détails complets** : [Playwright MCP](docs/dev/playwright-mcp.md) (configuration, mode headless, installation).

**Règles d'usage** :

1. **Le frontend doit tourner** avant de naviguer (`./scripts/start-dev.sh`, ou vérifier via `.claude/get-frontend-info.sh --url`).
2. **Toujours attendre le chargement complet des données** avant une capture d'écran ou une lecture DOM — une capture prise trop tôt (juste après `browser_navigate`) peut figer un état transitoire de chargement (ex: valeurs `...`/`null` avant qu'un appel API asynchrone n'ait répondu), qui n'est pas représentatif du rendu final. Préférer `browser_snapshot` ou relire le DOM via `browser_evaluate` pour confirmer que les données attendues sont présentes avant `browser_take_screenshot`.
3. **Nettoyer les captures d'écran temporaires** après vérification (`rm` du fichier produit dans le repo, et du dossier `.playwright-mcp/`) — sauf si l'utilisateur demande explicitement à consulter le fichier, auquel cas le laisser en place jusqu'à confirmation de lecture.
4. **Comparer avant/après** pour un fix visuel : capture avant modification, capture après, pour documenter le changement (utile en commentaire de PR ou d'issue).
5. **Préférer les mesures DOM (`getBoundingClientRect`, `getComputedStyle`) aux captures d'écran** quand la vérification porte sur une valeur précise (largeur, alignement) — plus fiable et sans dépendre du rendu visuel des polices/icônes.
6. Le navigateur tourne en **mode headless** dans ce devcontainer (pas de serveur X) : aucune fenêtre visible côté utilisateur pendant la navigation de Claude Code.

## MongoDB Operations

### MCP MongoDB Tools

**Main Database**: `masque_et_la_plume`
**Collections**: `livres`, `auteurs`, `episodes`, `avis_critiques`, `editeurs`, `emissions`, `critiques`, `logs`, `pap_remises` (écrite par lmelp-pap, lue seulement ici ; une remise intégrée devient un épisode avec `pap_remise_id`), `episode_segments` (Segments horodatés whisper d'un épisode), `passages` (Passages audio d'un livre dans une émission, voir `docs/dev/database.md`), `parametres` (réglages, dont la clé d'écoute de lmelp-mobile), `signalements` (Passages signalés par les auditeurs)

**Common operations**:
```bash
# List collections
mcp__MongoDB__list-collections --database "masque_et_la_plume"

# Get schema
mcp__MongoDB__collection-schema --database "masque_et_la_plume" --collection "livres"

# Find documents
mcp__MongoDB__find --database "masque_et_la_plume" --collection "livres" --limit 10

# Count documents
mcp__MongoDB__count --database "masque_et_la_plume" --collection "episodes"

# Aggregation
mcp__MongoDB__aggregate --database "masque_et_la_plume" --collection "livres" --pipeline '[{"$group": {"_id": "$editeur", "count": {"$sum": 1}}}]'
```

## Critical Patterns and Anti-Patterns

### Legacy Field Schema Coexisting with Active One

**CRITICAL**: When a collection's status field was migrated to a new schema, grep for ALL read/write call sites before trusting any of them — a legacy read path can silently query a field nobody writes anymore.

```python
# ❌ WRONG - queries the legacy field, never populated by the active write path
def auto_process_verified_books(self):
    verified_books = self.mongodb_service.get_books_by_validation_status("verified")
    # get_books_by_validation_status() filters on validation_status/
    # biblio_verification_status — but create_cache_entry() only ever
    # writes the unified `status` field. This silently matches 0 documents.

# ✅ CORRECT - query the field the active write path actually populates
def auto_process_verified_books(self):
    verified_books = livres_auteurs_cache_service.get_books_by_status("verified")
```

**Why this is dangerous**: the query returns 0 or wrong results with **no error** — MongoDB doesn't complain about querying a field nobody sets. The bug surfaces as "the button does nothing" rather than a crash (Issue #282: `livresauteurs_cache` had a legacy `validation_status`/`biblio_verification_status` pair coexisting with the unified `status` field; one code path still read the legacy pair while every write went to `status`).

**How to verify**: for a collection with a status/state field, confirm the write side (`create_*`, `update_*`) and every read side (`get_*_by_*status*`) all reference the *same* field name before adding a new consumer.

### Titles Set Aside from a Summary — Every Extraction Reads the Registry

`avis_critiques.livres_ecartes` (`[{titre, auteur, ecarte_le}]`) lists summary lines that are
not books (e.g. a whole publisher's collection). The summary itself is never edited. Both
extractions skip these titles: `AvisExtractionService.extract_avis_from_summary(...,
livres_ecartes=)` and `BooksExtractionService.extract_books_from_reviews()`. **Any new code that
extracts titles from a summary must filter with `is_titre_ecarte()`**
(`utils/livres_ecartes.py`, exact match after `normalize_for_matching`, no fuzzy matching), or
a set-aside title silently comes back.

A book freshly extracted from the summary (empty or refreshed cache) has **no `cache_id`**:
act on it by episode + title (`POST /api/livres-auteurs/ecarter`), never by cache id.

**Summary tables are read by position**: split a row with
`AvisExtractionService._split_table_row()` (one pipe per edge), never by dropping empty
cells — a missing note or publisher would shift every following column. A Critique cell
between parentheses is an LLM remark (« (Déjà dans le programme principal…) »), never a
critic: the avis extraction and `critiques_extraction_service` both skip it.

**One book can fill several summary rows**: a coup de cœur of two critics is two rows,
sometimes cased differently (« La Déesse… » / « La déesse… »). Any code that counts or
dedups cited books keys them with `cle_titre_cite()` / `cle_livre_cite()`
(`avis_extraction_service.py`), never the raw `livre_titre_extrait`: a raw key counts the
book twice, and the second row finds no free book to match (« Sans match », red badge).

### A Cache Refresh Never Undoes a Book Already in the Database

Only saving a new summary (`save_avis_critique` → `delete_cache_by_episode()`) may clear the
`status: "mongo"` entries of an episode. « 🔄 Relancer la validation » uses
`delete_unvalidated_cache_by_episode()`, and the Babelio loop skips books with a settled
status (`needsBabelioValidation()`). Two consequences:

- `GET /api/livres-auteurs` completes a **partial** cache with the summary books that have
  no entry, but only when the summary has **more books than the cache**. Summary titles
  drift from cached ones (« Peau d'ours » / « Peau d'ourse »): an exact title comparison
  alone added false duplicates to 11 of 188 real episodes. Measure any change to this
  matching against every cached episode of the local database, not only against mocks.
- Avis matching takes its candidates from `livres.episodes` too, not only from the `mongo`
  cache entries: a book in the database stays a candidate whatever its cache status.
- A summary book with **no cache entry** is untreated, even if every cache entry of the
  episode is `mongo`. Anything that decides an episode is « traité » (L&A badge
  `has_incomplete_books`, dashboard tiles) must also call
  `books_extraction_service.books_missing_from_partial_cache()`, the same helper the page
  uses. Validating such a book (no `cache_id`) creates its cache entry under the
  **summary** title (`titre_resume`) in `handle_book_validation()`; otherwise the book
  comes back « à valider ».

**Saving a new summary detaches the episode's books; finishing the validation purges the
ones that did not come back.** `POST /api/avis-critiques/save` pulls the episode from every
book (`livres.episodes`, `livres.avis_critiques`) and records their ids in
`avis_critiques.livres_detaches`, deleting nothing: a book still cited is revalidated onto
the **same document** (`create_book_if_not_exists()` finds it by `url_babelio`, then by
normalized title), so it keeps its `_id` and the corrected Passages that point at it by
`livre_oid`. Deleting at save time would recreate every book under a new `_id` and lose
those corrections and the Babelio enrichment. The purge
(`mongodb_service.purger_livres_detaches()`) runs from
`CollectionsManagementService.purger_si_emission_traitee()`, which applies the « traité »
criterion above (every cache entry `mongo` and `books_missing_from_partial_cache()` empty).
**Every path that settles books must call it**: `handle_book_validation()`,
`auto_process_verified_books()` and `set_validation_results()`: a new validation path that
forgets it leaves orphans. A book still cited elsewhere is only unlinked.

### Calibre SQLite File: Retry on Open, Cache on mtime, Test on a Real File

The served Calibre library (`metadata.db`) is a file that Synology Drive can replace at any
moment (see `docs/adr/0001-lmelp-lit-la-copie-drive.md`, vocabulary in `CONTEXT.md`).

- **Retry the open, not the `connect`**: in `mode=ro`, `sqlite3.connect()` succeeds on a
  half-written file; the error only surfaces on the first query. `CalibreService._open_connection()`
  retries "connect + `SELECT 1 FROM books LIMIT 1`" on `sqlite3.DatabaseError`. Every path that
  opens the DB goes through it, **including `_check_availability()` at startup** (otherwise one
  unlucky startup disables Calibre until the next restart).
- **Key Calibre-derived caches on the file's mtime** (`CalibreService.get_metadata_mtime()`), not
  only on a TTL: `CalibreMatchingService._get_data()` reloads as soon as `metadata.db` changes and
  keeps its 5-min TTL only as a safety net for the MongoDB side.
- **Test with a real library on disk** when the file itself matters (mtime, replacement):
  `tests/fixtures/calibre_library.py` builds a minimal real `metadata.db` (Calibre's table DDL, no
  triggers). Writing to it changes its mtime: reset it with `set_mtime()` to simulate "nothing
  arrived". Mocking `sqlite3.connect` cannot catch these bugs.
- **Read books in batches, never one query per book**: `CalibreService._build_books_from_rows()`
  runs one `WHERE book IN (...)` query per relation for the whole page (chunks of `BATCH_SIZE`).
  `tests/test_calibre_books_batch.py` counts queries with `conn.set_trace_callback` on the real
  file, so a per-book query added later fails the test.
- **An endpoint whose body has no `await` is a `def`, not an `async def`**: FastAPI then runs it in
  its threadpool. `async def get_calibre_books()` ran SQLite + Mongo matching on the event loop and
  froze every other request meanwhile.

### MongoDB Cursor Handling

**CRITICAL**: Never mix sync cursors with async iteration

```python
# ❌ WRONG - Async iteration on sync cursor
authors = auteurs_collection.aggregate([...])  # Sync cursor
async for author in authors:  # ERROR: async iteration on sync cursor
    process(author)

# ✅ CORRECT - Materialize sync cursor first
authors = list(auteurs_collection.aggregate([...]))  # Materialize
for author in authors:  # Sync iteration
    await process(author)
```

### MongoDB Type Handling

**CRITICAL**: Verify data types from MongoDB operations - don't assume

```python
# ❌ WRONG - Assuming distinct() returns same type as find()
episode_ids_from_distinct = collection.distinct("episode_oid")  # Returns strings!
episode_ids_from_find = {ep["_id"] for ep in episodes.find()}    # Returns ObjectId!
intersection = set(episode_ids_from_distinct) & episode_ids_from_find  # Empty! str ≠ ObjectId

# ✅ CORRECT - Convert types explicitly based on real data inspection
from bson import ObjectId

episode_ids_from_distinct = {
    ObjectId(ep_id) if isinstance(ep_id, str) else ep_id
    for ep_id in collection.distinct("episode_oid")
    if ep_id is not None
}
episode_ids_from_find = {ep["_id"] for ep in episodes.find()}
intersection = episode_ids_from_distinct & episode_ids_from_find  # Works!
```

**Why**: MongoDB field types may differ from `_id` types (strings vs ObjectId). Always inspect real data with MCP tools before implementing set operations or comparisons.

### MongoDB `$lookup` Cross-Type Join — `$toString` Pattern

**CRITICAL**: When joining collections where `_id` (ObjectId) must match a String foreign key, use `$toString` in the `let` clause.

```python
# Context: critiques._id is ObjectId, avis.critique_oid is String
# ❌ WRONG - Direct $lookup fails silently (ObjectId ≠ String → 0 results, no error)
{"$lookup": {"from": "avis", "localField": "_id", "foreignField": "critique_oid", "as": "avis_list"}}

# ✅ CORRECT - Convert _id to String for matching
{"$lookup": {
    "from": "avis",
    "let": {"cid": {"$toString": "$_id"}},
    "pipeline": [{"$match": {"$expr": {"$eq": ["$critique_oid", "$$cid"]}}}],
    "as": "avis_list",
}}
```

**Why it fails silently**: MongoDB does not raise an error on type mismatch in `$lookup` — it returns 0 results, making the bug hard to diagnose.

**When to use**: Any aggregation `$lookup` where the join involves an ObjectId `_id` matched against a String foreign key.

### MongoDB DateTime vs String Handling

**CRITICAL**: MongoDB returns `datetime` objects, but string operations expect `str`

```python
# ❌ WRONG - Assumes date is always string
async def search_by_date(episode_date: str | None) -> str | None:
    if episode_date and episode_date.startswith("2024"):  # Crash if datetime!
        return url

# ✅ CORRECT - Accept both types and convert
from datetime import datetime

async def search_by_date(episode_date: str | datetime | None) -> str | None:
    """Accept both string and datetime from MongoDB."""
    # Convert datetime to string if necessary
    if episode_date and not isinstance(episode_date, str):
        episode_date = episode_date.strftime("%Y-%m-%d")

    # Now safe to use string operations
    if episode_date and episode_date.startswith("2024"):
        return url
```

**Why this matters**:
- MongoDB `find()` returns `datetime` objects for date fields
- String operations like `startswith()`, `split()`, `in` fail on datetime
- **Error**: `TypeError: startswith first arg must be str, not datetime.datetime`

**Pattern**: Always convert at function entry, update type hints accordingly

### Vue.js Lifecycle Cleanup

**CRITICAL**: Always clean up timers/intervals in `beforeUnmount()`

```javascript
// ✅ CORRECT
data() {
  return { pollInterval: null }
},

beforeUnmount() {
  if (this.pollInterval) {
    clearInterval(this.pollInterval);
    this.pollInterval = null;
  }
}
```

**Why**: Prevents memory leaks and continued execution after component destruction.

### Polling vs Server-Sent Events

**Prefer simple conditional polling over EventSource (SSE):**

```javascript
// ❌ AVOID - EventSource with infinite reconnection
this.eventSource = new EventSource(url);
this.eventSource.onerror = () => {
  setTimeout(() => this.connectToProgressStream(), 5000); // Infinite loop
};

// ✅ PREFER - Conditional polling with cleanup
startPolling() {
  if (this.pollInterval) return;
  this.pollInterval = setInterval(async () => {
    await this.checkProgress();
  }, 2000);
}

stopPolling() {
  if (this.pollInterval) {
    clearInterval(this.pollInterval);
    this.pollInterval = null;
  }
}
```

**Advantages**: More control, proper cleanup, no infinite reconnection.

### RadioFrance JSON-LD Structure

**CRITICAL**: RadioFrance JSON-LD uses non-standard fields — always verify before implementing:

- **Duration**: in `RadioEpisode.mainEntity.duration` (NOT `timeRequired` which is absent)
- **Date**: in `RadioEpisode.dateCreated` (NOT `datePublished` which belongs to `NewsArticle`)
- **Duration format**: `P0Y0M0DT0H47M40S` (full ISO 8601, not short `PT47M25S`)
- **Publication delay**: full episodes are published 1-2 days after broadcast date

```python
# Structure réelle RadioFrance (deux scripts JSON-LD sur la même page) :
# Script 1 - NewsArticle: {"@type": "NewsArticle", "datePublished": "2026-02-15T..."}
# Script 2 - RadioEpisode: {
#   "@type": "RadioEpisode",
#   "dateCreated": "2026-02-15T09:12:30.000Z",   ← date à utiliser
#   "mainEntity": {
#     "@type": "AudioObject",
#     "duration": "P0Y0M0DT0H47M40S"             ← durée à utiliser
#   }
# }
```

**Distinguishing full episodes from book clips** (same search results page):
- Full episode: ~47 min (`duration >= 1800s`), `dateCreated` = broadcast Sunday + 2 days
- Book clip: ~9 min (`duration < 600s`), `dateCreated` = exact broadcast date

**Correct filter**: `duration >= min_duration_seconds AND |page_date - episode_date| <= 7 days`
- ❌ Date-only filter: accepts clips (same date) and rejects full episode (published 2 days later)
- ❌ Duration-only filter: accepts other weeks' full episodes (no date bound)
- ✅ Combined filter: accepts only the right week's full episode

### External API Pagination with Guard Rails

**When searching external APIs that paginate results:**

```python
async def search_with_pagination(query: str, target_date: str) -> str | None:
    """Search external API with pagination support.

    Guard rails:
    1. Max pages limit (prevent infinite loops)
    2. Stop on empty results (detect end of pagination)
    3. Timeout per page (prevent hanging)
    """
    max_pages = 10  # Guard rail 1: Prevent infinite loops
    page = 1

    while page <= max_pages:
        # Build paginated URL (?p=2, ?p=3, etc.)
        url = f"{base_url}?q={query}" if page == 1 else f"{base_url}?q={query}&p={page}"

        # Guard rail 3: Timeout per page request
        async with session.get(url, timeout=10) as response:
            if response.status != 200:
                logger.warning(f"Page {page} returned {response.status}, stopping")
                break

            results = parse_results(await response.text())

            # Guard rail 2: Stop if no results (end of pagination)
            if not results:
                logger.warning(f"Page {page} has no results, stopping pagination")
                break

            # Check each result for match
            for result in results:
                if matches_criteria(result, target_date):
                    logger.info(f"✅ Found match on page {page}")
                    return result

        page += 1

    return None  # Not found after all pages
```

**Why guard rails are critical**:
- ❌ Without max_pages: Infinite loop if item doesn't exist
- ❌ Without empty check: Unnecessary requests beyond last page
- ❌ Without timeout: Hanging requests can block entire process

### Downloading a File to Disk — Status, Temp File, Real Server in Tests

`RssSyncService.download_audio()` (shared by the RSS sync and the manual episode
addition) skips any file already on disk. That makes two mistakes silent and permanent:

- **Check the HTTP status** (`session.get(url, raise_for_status=True)`): otherwise a
  404 page is saved under the audio name.
- **Stream into `<name>.part`, then `os.replace()`**, removing the `.part` in a
  `finally`: a download cut halfway must never leave a file under the final name, or
  the next attempt takes it as "already downloaded". Stream with `iter_chunked()`
  rather than `read()`: a full episode is ~70 MB.

**Test against a real local server** (`aiohttp.test_utils.TestServer`), not a mocked
`response.read()`: a mock sees neither the status, nor the chunked reads, nor a
connection dropped mid-body (`StreamResponse` with a larger `content_length`, then
`request.transport.close()`). Example: `TestDownloadAudio` in
`tests/test_rss_sync_service.py` (Issue #334).

### Retry Scheduling as a Wrapper, Never a Reimplementation of the Loop It Retries

**CRITICAL**: When adding automatic retry to an existing sequential
processing loop (e.g. a singleton runner that processes a queue one item
at a time), the retry must be a thin scheduling layer *around* the
existing loop's failure point — never a second implementation of the loop
itself.

```python
# ❌ WRONG - a new "retry runner" duplicates the whole episode-processing
# pipeline (send, wait, fetch, write to Mongo) just to add a sleep+retry
# around the reachability check
async def _run_with_retry(self):
    while not await pgx_service.wait_for_pgx_reachable(host):
        await asyncio.sleep(interval)
    for episode_id in self.episode_ids:
        ...  # re-implements everything _run() already does

# ✅ CORRECT - the retry only wraps the reachability gate; once reachable,
# control returns into the SAME for-loop, at the SAME index, that already
# existed before retry was added
for index, episode_id in enumerate(self.episode_ids):
    if not pgx_reachability_checked:
        if not await pgx_service.wait_for_pgx_reachable(host):
            if trigger == "api":
                if not await self._wait_for_reachable_with_retry(host):
                    break  # cap exceeded, abandon — loop unchanged otherwise
            else:
                return  # manual: unchanged immediate-abort behavior
        pgx_reachability_checked = True
    # ... existing send/wait/fetch pipeline, completely untouched
```

**Why this matters**: a queue-processing singleton (cf. `MigrationRunner`,
`PgxTranscriptionRunner`) accumulates real business logic over time (local
caching, per-item error isolation, progress tracking). A "retry runner"
built alongside it as a separate component inevitably drifts out of sync
with that logic — every future fix to the main loop needs a matching fix
in the retry copy, and nobody remembers to do both.

**How to keep the existing lock/concurrency guard valid for free**: if the
running-state flag (`is_running`) is already set before the loop starts
and only cleared in a `finally` after the loop ends, a retry `await
asyncio.sleep(...)` *inside* that loop keeps the flag `True` for the whole
wait — the existing "already running" guard on the entry point then also
covers "a retry is currently pending", with zero new locking code.

**The same flag blocks the UI's start button for the whole wait**: give the
user a way to wake the wait instead of a second run. The runner races
`asyncio.sleep(interval)` against an `asyncio.Event` (`_wait_for_next_attempt()`),
and `POST /api/pgx/transcription/retry-now` sets it. That endpoint is an
`async def` with no `await`: `asyncio.Event.set()` is not thread-safe, and a
plain `def` endpoint runs in FastAPI's threadpool.

**Testability**: mock `asyncio.sleep` so the wait is instant, but do NOT
assume that alone makes a real-wall-clock deadline (`datetime.now(UTC) <
retry_deadline`) converge quickly — the real clock still advances by
whatever the test actually takes to run, which can be seconds per
iteration if the mocked-away sleep was hiding real work per loop pass. Use
fractional-hour settings small enough that the deadline is reached within
a handful of iterations (e.g. `retry_interval_hours=0.0001`), rather than
mocking `datetime.now` itself (fragile — easy to undercount how many times
`datetime.now()` is actually called per iteration across logging,
state-tracking, and the loop condition itself).

**Example**: `src/back_office_lmelp/utils/pgx_transcription_runner.py`
(Issue #309) — `_wait_for_reachable_with_retry()` wraps the single
reachability check already used by the unmodified per-episode `for` loop.

### Business Logic First

**CRITICAL**: Understand domain logic before implementing

```python
# ❌ WRONG - Assuming author doesn't exist if books not found
if all_books_not_found:
    author.babelio_not_found = True  # INCORRECT assumption

# ✅ CORRECT - Business logic: author may exist even if books don't
if all_books_not_found:
    add_to_problematic_cases(author)  # Manual review required
    # Author may have other works on Babelio we don't know about
```

**Example**: Patrice Delbourg's book isn't on Babelio, but author may have other works there.

### Rate Limiting for External APIs

**CRITICAL**: Always respect external API limits

```python
# ✅ Add delays between requests
await asyncio.sleep(5)  # 5 seconds between Babelio requests
```

**Why**: Prevents ban/throttling from external services.

### Text Normalization for Accent and Typographic Insensitivity

**Trois fonctions disponibles** dans `text_utils.py` :

1. **`create_accent_insensitive_regex(term)`** : Produit un pattern regex pour les recherches MongoDB `$regex`
2. **`normalize_for_matching(text)`** : Produit un plain text normalisé pour les comparaisons d'égalité et containment
3. **`normalize_for_cover_title_matching(text)`** : Étend `normalize_for_matching` avec suppression de ponctuation (`, . : ( ) « »`) et normalisation des tirets en espaces — pour valider les titres de pages Babelio lors du scraping de couvertures

**Quand utiliser chacune** :
- `create_accent_insensitive_regex()` : recherches textuelles MongoDB, filtrage utilisateur
- `normalize_for_matching()` : matching titre/auteur, construction de tags Calibre, index de lookup, déduplication de livres à la création (`create_book_if_not_exists`)
- `normalize_for_cover_title_matching()` : validation titre page Babelio vs titre attendu (cover scraping)

**Piège déduplication MongoDB** : ne jamais dédupliquer par égalité stricte (`find_one({"titre": ..., "auteur_id": ...})`) sur un champ texte scrapé. Un re-scraping Babelio peut renvoyer un titre à la casse légèrement différente (`L'affaire` vs `L'Affaire`), ce qui crée un doublon non détecté — et son URL Babelio hérite de la même casse différente, empêchant aussi la détection ultérieure des doublons par égalité stricte sur `url_babelio`. Toujours comparer via `normalize_for_matching()` après récupération des candidats (`find()`, pas `find_one()`), et grouper les agrégations MongoDB de détection de doublons avec `{"$toLower": "$champ"}` plutôt qu'une égalité brute (Issue #267).

**Auteur créé par son nom, puis URL Babelio** : `create_author_if_not_exists(nom)` ne connaît pas encore l'URL de l'auteur ; deux noms différents (« Patrick J. Rogers » / « Patrick Roegiers ») peuvent désigner la même fiche Babelio. Tout code qui pose l'URL d'un auteur appelle ensuite `_merge_if_author_url_taken()` (`app.py`), qui réutilise `merge_duplicate_authors()` si un autre auteur porte déjà cette URL. D'où la règle : ne jamais prendre l'URL auteur d'une page livre sans avoir vérifié que la page affiche le livre attendu (`_enrich_livre_from_babelio_page()` s'arrête sur `TITLE_MISMATCH`) ; une page d'un autre livre fusionnerait notre auteur dans le sien. Côté livres, `create_book_if_not_exists()` cherche d'abord un livre de même `url_babelio` (insensible à la casse) avant de comparer les titres : Babelio renvoie parfois un titre plus complet que celui en base (« … : Lettres à Pierre Boncenne »), qui ne correspond plus au titre normalisé.

**Normalisations automatiques** (les deux fonctions) :
- **Accents**: é ↔ e, à ↔ a, ô ↔ o, etc.
- **Ligatures**: œ ↔ oe, æ ↔ ae
- **Tirets**: – (cadratin U+2013) ↔ - (simple U+002D)
- **Apostrophes**: ' (typographique U+2019) ↔ ' (simple U+0027)
- **Espace après une apostrophe** (`normalize_for_matching` seulement) : « d' Ormesson » ↔ « d'Ormesson »

**Backend (Python) - Recherche MongoDB** :
```python
from ..utils.text_utils import create_accent_insensitive_regex

# Créer un pattern regex insensible aux accents et caractères typographiques
regex_pattern = create_accent_insensitive_regex(search_term)

# Utiliser avec MongoDB $regex
search_query = {"field": {"$regex": regex_pattern, "$options": "i"}}
```

**Backend (Python) - Matching et comparaisons** :
```python
from ..utils.text_utils import normalize_for_matching

# Comparer des titres (égalité ou containment)
norm_mongo = normalize_for_matching(mongo_title)
norm_calibre = normalize_for_matching(calibre_title)
if norm_mongo == norm_calibre:  # exact match
    ...
if shorter in longer:  # containment match
    ...

# Construire des tags ASCII-safe
tag = "lmelp_" + normalize_for_matching(critic_name).replace(" ", "_")
# "Nelly Kapriélian" → "lmelp_nelly_kaprielian"
```

**Frontend (JavaScript) - Filtrage/recherche** :
```javascript
import { removeAccents } from '@/utils/textUtils';

// Normaliser pour comparaison simple
const normalized = removeAccents(searchText.toLowerCase());
const match = removeAccents(data.toLowerCase()).includes(normalized);
```

**Frontend (JavaScript) - Tri de tableaux** :

**CRITIQUE** : Ne jamais utiliser `<`/`>` ou `.toLowerCase()` pour trier du texte français — `À` (U+00C0) se retrouve après `Z` !

```javascript
// ❌ MAUVAIS - "À prendre" apparaît en DERNIER (après "Zola")
sorted.sort((a, b) => {
  const valA = (a.titre || '').toLowerCase();
  const valB = (b.titre || '').toLowerCase();
  if (valA < valB) return -1;  // Comparaison Unicode brute : À > Z !
  return valA > valB ? 1 : 0;
});

// ✅ CORRECT - localeCompare avec locale française
sorted.sort((a, b) => {
  const strA = a.titre || '';
  const strB = b.titre || '';
  const cmp = strA.localeCompare(strB, 'fr', { sensitivity: 'base' });
  return sortDir === 'asc' ? cmp : -cmp;
});
// { sensitivity: 'base' } traite à/a/A/À comme équivalents pour le tri
```

**Exemples concrets**:
- Recherche `"oeuvre"` trouve `"L'Œuvre au noir"` (ligature œ)
- Recherche `"Marie-Claire"` trouve `"Marie–Claire Blais"` (tiret cadratin)
- Recherche `"l'ami"` trouve `"L'ami retrouvé"` (apostrophe typographique)
- Recherche `"carrere"` trouve `"Carrère"` (accents)

### Separation of Concerns - MongoDB Collections

**Use separate collections for different concerns:**

```python
# ✅ CORRECT - Separate collections
babelio_problematic_cases  # Manual review needed
livres                     # Normal data with babelio_not_found flag
auteurs                    # Normal data with babelio_not_found flag

# ❌ WRONG - Mixing concerns in one collection with type field
all_cases  # {type: "problematic" | "not_found" | "normal"}
```

**Why**: Clearer queries, better performance, easier maintenance.

### Fallback Strategies

**Implement graceful degradation:**

```python
# ✅ CORRECT - Try specific search, fallback to broader
result = search_title_and_author(title, author)
if not result:
    result = search_author_only(author)  # Broader search
    if result:
        result = scrape_from_author_page(result)
```

### Babelio HTTP — One Gateway, a Firefox Fingerprint

**CRITICAL**: every request to babelio.com goes through `BabelioService._fetch_page()`
(pages) or `search()` (AJAX), which both end in `_send()`, the single HTTP exit.
Never reach babelio.com with `aiohttp`, `httpx` or a raw `curl_cffi` session elsewhere,
even for "just a quick 200 check".

```python
# ❌ WRONG - bypasses rate limiting, cookie age check, circuit breaker and cache,
#    and presents a Python TLS fingerprint
async with aiohttp.ClientSession() as session:
    async with session.get(babelio_url) as response: ...

# ✅ CORRECT
html = await babelio_service._fetch_page(babelio_url)
if html is None:
    return None
```

**Why**: Babelio's anti-bot checks the client's identity, not only its rate. A 403
turns into a ~24 h firewall ban of the IP, and one request whose fingerprint differs
from the browser that supplied the cookie is enough. `_send()` uses `curl_cffi`
with `impersonate=IMPERSONATE_BROWSER` (Firefox TLS/JA4 + HTTP/2) and the browser's
own `User-Agent` / `Accept-Language`, captured from the `POST /api/babelio/cookie`
request (`set_cookie(..., user_agent=, accept_language=)`). aiohttp speaks HTTP/1.1
with an OpenSSL fingerprint: distinguishable before any header is read.

**The cookie comes from the server only**: requests carry `self._stored_cookie`, set
through `POST /api/babelio/cookie`, which checks its shape (`normalize_cookie_header()`)
and dates it on receipt. Never accept a cookie in a request body, and never keep one in
`localStorage`/`sessionStorage`: an old cookie sent back looks fresh to the server,
escapes `BABELIO_COOKIE_MAX_AGE_SEC`, and earns a 403. The UI reads the cookie's state
from `GET /api/babelio/status` (`cookie_age_sec`, `cookie_expired`), through the shared
`BabelioCookiePanel.vue`.

**Diagnose a ban with a TCP probe, never with HTTP**: an IP ban is a firewall drop (the
TCP connection never completes, no 403). `BabelioService.probe_reachability()` opens a
connection to `www.babelio.com:443` and closes it at once (no TLS, no `_send()`, no rate
limiter), so Babelio's HTTP logs see nothing. It backs « Rafraîchir »
(`/api/babelio/status?live_check=true`), `POST /api/babelio/probe` and the 1 s check before
« Valider avec Babelio » and the migration. The circuit breaker records why it opened
(`get_circuit_reason()`: `http_403`, `captcha` or `connect_timeout`): a successful probe
closes a `connect_timeout` circuit, only a fresh cookie closes an `http_403` or `captcha` one.
`captcha` is a 403 whose body is the « Vérification de sécurité » page (`_reason_for_403()`):
the cookie was copied while logged out of Babelio, so a fresh cookie only helps after logging
in. A logout from Babelio's menu removes `id_user`/`bbac` (`PHPSESSID` keeps its value), but
their presence does not prove the session is still alive. Re-sending the refused session
(same `PHPSESSID`, `id_user`, `bbac`) refreshes the cookie's date without closing an `http_403`
or `captcha` circuit: the Firefox cookie relay (`tools/babelio-cookie-relay/`, ADR 0004) posts
every 10 minutes and would otherwise earn a second 403. The relay identifies itself with
`source: "relay"` in the body, never with its own `User-Agent`. Any code that starts
a Babelio job must run the probe first. In tests, the autouse fixture `babelio_reachable`
(`tests/conftest.py`) patches the probe on every loaded `babelio_service` singleton: a
real probe succeeds locally but times out in CI. The fixture must never import a module:
importing `migration_runner` early pins the singleton from before `test_babelio_service.py`
reloads `babelio_service`.

**A page that reads Babelio on demand gets the same guard**: `babelioCookieGuardMixin`
(`frontend/src/utils/babelioCookieGuard.js`) + `BabelioCookiePanel`, the action disabled
while `babelioCookieActive` is false, `probeBabelio()` before the call, and the status
reloaded after a failure. Used by Gestion des doublons, the book page (« Ré-extraire ») and
Recherche Babelio. The page calls `loadBabelioServiceStatus()` in its own `mounted`, after
its data: a mixin `mounted` would run first.

**Find every occurrence**: grep for `babelio.com` and `ClientSession` together; each
bypass was added independently by a feature reaching for "a quick way to hit this URL"
(`fetch_author_name_from_url()` was one).

**Testing**: mock `_send()` (it returns a `BabelioResponse(status, body)`; encode
real fixtures in `cp1252` like Babelio does), never `aiohttp.ClientSession`: such a
patch no longer intercepts anything and the test silently opens a real connection
(slow, and harmful from a banned IP). Check the headers actually sent against a real
local server (`aiohttp.test_utils.TestServer`), as `tests/test_babelio_browser_identity.py`
does.

### Subprocess Calls to External System Tools — asyncio, Never Blocking

**CRITICAL**: When a service needs to shell out to an external system tool
(ssh, scp, ssh-keygen, or any CLI), use `asyncio.create_subprocess_exec` +
`await process.communicate()`, never `subprocess.run()`/`subprocess.Popen()`
directly inside a coroutine.

```python
# ❌ WRONG - blocks the entire asyncio event loop while the subprocess runs
async def send_audio_to_pgx(local_path: str, remote_dir: str, ...) -> None:
    subprocess.run(["scp", "-i", key_path, local_path, f"{user}@{host}:{remote_dir}/"])

# ✅ CORRECT - yields control back to the event loop while waiting
async def send_audio_to_pgx(local_path: str, remote_dir: str, ...) -> None:
    process = await asyncio.create_subprocess_exec(
        "scp", "-i", key_path, local_path, f"{user}@{host}:{remote_dir}/",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_s)
```

**Why this matters**: this backend runs a single asyncio event loop serving
all HTTP requests. A blocking `subprocess.run()` inside a coroutine (even
one awaited from a `asyncio.create_task()`-based background runner, cf.
`MigrationRunner`/`PgxTranscriptionRunner`) freezes every other request —
dashboard stats, other endpoints, everything — for the full duration of the
external command (an `scp` of an audio file, or an `ssh` poll that legitimately
takes seconds).

**Same reasoning for TCP reachability checks**: use `asyncio.open_connection()`
wrapped in `asyncio.wait_for()`, not a blocking `socket.create_connection()`.

**Never leave a remote command unbounded** (Issue #337): `wait_for(..., timeout=None)`
waits forever. An `ssh` whose connection dies mid-command (PGX switching networks)
never returns, so a poll loop never re-checks its own deadline and a runner's
`is_running` stays `True` until the backend restarts. `pgx_service._run_command()`
therefore bounds every command by default (`SSH_COMMAND_TIMEOUT_S`, `unbounded=True`
only for the audio `scp`), passes `BatchMode=yes`, `ConnectTimeout` and
`ServerAliveInterval` to ssh/scp, and gives the subprocess `stdin=DEVNULL`.

**Example**: `src/back_office_lmelp/services/pgx_service.py` (Issue #302) —
first service in this backend to talk to an external system tool (ssh/scp
for the PGX transcription pipeline); ported from a synchronous
`subprocess.run()`-based module in `castorfou/lmelp` (`nbs/pgx.py`), adapted
to asyncio throughout since it now runs inside this backend's shared event
loop rather than a standalone Streamlit process.

**CRITICAL — the Docker runtime image must actually install the binary**:
`asyncio.create_subprocess_exec("ssh", ...)` raises
`FileNotFoundError: [Errno 2] No such file or directory` if the binary
isn't installed in the container — indistinguishable in the traceback from
a wrong path. A devcontainer or local machine already has `ssh` installed
system-wide, and the pytest suite mocks every subprocess call, so this gap
is invisible until a real deployment. When porting a service that shells
out to a system tool, grep the target Dockerfile's `apt-get install` line
(e.g. `docker/build/backend/Dockerfile`) and confirm the package providing
that binary (`openssh-client` for ssh/scp/ssh-keygen) is actually there —
don't assume it's covered by an existing `curl`/`gosu`-only install line.
Issue #310: `pgx_service.py` shipped in #302 without this, so the entire
PGX pipeline failed with this exact error on first NAS deployment.

### nginx Frontend Proxy — Dynamic Backend Resolution

**CRITICAL**: in `docker/build/frontend/nginx.conf`, never write a static hostname in
`proxy_pass` (`proxy_pass http://backend:8000/api/;`). nginx resolves it **once, at
startup**; when the `backend` container is recreated (Watchtower, NAS reboot) with a new
IP, nginx keeps hitting the old one → 502 until the frontend restarts.

```nginx
resolver 127.0.0.11 valid=10s ipv6=off;   # Docker embedded DNS
set $backend backend:8000;

location /api/      { proxy_pass http://$backend; }   # ✅ no path: original URI kept
location = /api     { proxy_pass http://$backend/; }  # exact match: /api → /
# ❌ proxy_pass http://$backend/api/;  → with a variable, a path REPLACES the whole URI
```

**Guard**: the frontend `Dockerfile` runs `nginx -t`, which fails on a static hostname not
resolvable at build time (`host not found in upstream`). `tests/test_docker_frontend_config.py`
checks the config statically (Issue #318).

### Dynamic URL Configuration with Health Checks

**Pattern**: Multi-tier fallback for external service URLs that change frequently.

**Use case**: External services (Anna's Archive, mirrors, CDNs) change domains often due to blocks/migrations.

**Implementation** (3-tier strategy):

```python
class DynamicUrlService:
    """Service for dynamic URL configuration with health checks."""

    def __init__(self, settings, cache_service):
        self.settings = settings
        self.cache_service = cache_service
        self.hardcoded_default = "https://default.example.com"
        self._debug_log_enabled = os.getenv("SERVICE_DEBUG_LOG", "0") in ("1", "true")

    async def get_url(self) -> str:
        """Get current URL with 3-tier fallback."""
        # Priority 1: Environment variable + health check
        if self.settings.service_url:
            if await self._health_check_url(self.settings.service_url):
                return self.settings.service_url

        # Priority 2: Cached Wikipedia URL + health check
        cached = self.cache_service.get_cached("wikipedia_url", "service_name")
        if cached and (cached_url := cached.get("data")):
            if await self._health_check_url(cached_url):
                return cached_url

        # Re-scrape if cache expired or unhealthy
        scraped_url = await self._scrape_wikipedia_url()
        if scraped_url:
            self.cache_service.set_cached("wikipedia_url", scraped_url, "service_name")
            return scraped_url

        # Priority 3: Hardcoded default
        return self.hardcoded_default

    async def _health_check_url(self, url: str, timeout: int = 2) -> bool:
        """Health check with short timeout to detect dead URLs."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.head(url, timeout=timeout, allow_redirects=True):
                    return True
        except (TimeoutError, aiohttp.ClientError):
            return False
```

**Key principles**:

1. **Health checks**: Always verify URLs are accessible before using (2s timeout recommended)
2. **Cache with TTL**: Use 24h cache for scraped URLs to reduce Wikipedia requests
3. **Graceful degradation**: Multiple fallback levels ensure service continues even if primary sources fail
4. **Debug logging**: Control via env var for troubleshooting health check failures

**Benefits**:
- ✅ Resilience: Service continues even if Wikipedia is down
- ✅ Performance: 24h cache minimizes external requests
- ✅ Flexibility: Override via env var for specific deployments
- ✅ Automatic updates: URLs refresh from Wikipedia when cache expires

**Example**: `src/back_office_lmelp/services/annas_archive_url_service.py` (Issue #188)

### lmelp-mobile Releases — "Latest" Is Data, Not the App

`castorfou/lmelp-mobile` mixes `data-vN` (marked "Latest"), `app-preview` and `vX.Y.Z`
releases. Never use `releases/latest` for the APK: `applis_service.derniere_version_mobile()`
filters on `vX.Y.Z` with an `.apk`, compares versions as numbers and remembers the answer for
an hour (GitHub allows 60 anonymous calls per hour). A tool page of the « Applis et
extensions » zone is built on `frontend/src/components/PageAppli.vue`; the dashboard only
shows a card for a tool that has its page.

### Calibre Plugin — Pure Rules, Thin Adapter, Version Bump

`tools/calibre-plugin/plugin/` is shipped as a ZIP built on demand by
`plugin_calibre_service.py`. Decisions go in `regles/` (standard library only, tested by
pytest without Calibre); `adaptateur/` holds everything that imports Calibre or Qt. Guards
raise exceptions, never `assert`. **Any change in that folder must increase `version`** in its
`__init__.py`: the CI job `version-plugin` rejects the PR otherwise. The
workflow `essai-calibre.yml` runs the ZIP in a real Calibre (cases in
`tools/calibre-plugin/essais/`); it is outside `quality-gate`, so check it before merging.
A crashing plugin leaves Calibre's exit code at 0: only a Python traceback in its output tells.
**What the plugin receives is never an empty list on failure**: its endpoint uses
`CalibreMatchingService.associations()` and `RecommendationService.calculer_scores()`, which raise
`DonneesIndisponiblesError` (→ 503), not `match_all()` / `get_recommendations()` / `get_all_books()`,
which swallow read errors into `[]`. Adding a field to the response is safe, removing one breaks
installed plugins.
**The « Mes recommandations » view borrows Calibre's real book list and must give everything back**
(columns, sort, marks, search, selection, highlight mode): anything new it changes is noted in
`entrer()`, restored in `sortir()` and added to `photo()` (`essais/pilote/outils.py`), which the
trials compare before and after. Details: [docs/dev/plugin-calibre.md](docs/dev/plugin-calibre.md).

### Cache Invalidation Without a Write Abstraction Layer

**Problem**: A TTL cache over aggregated stats needs invalidating whenever relevant MongoDB collections change — but this backend has no single abstraction for writes. Collections are accessed directly (`mongodb_service.livres_collection.update_one(...)`) from dozens of call sites across `app.py` and multiple services.

**Solution**: Register a `pymongo.monitoring.CommandListener` once on the `MongoClient` (in `mongodb_service.connect()`) instead of patching every write call site:

```python
from pymongo import monitoring

class DashboardStatsInvalidationListener(monitoring.CommandListener):
    def __init__(self, invalidate_fn):
        self._invalidate_fn = invalidate_fn

    def started(self, event):
        if event.command_name not in {"insert", "update", "delete", "findAndModify", "bulkWrite"}:
            return
        collection_name = event.command.get(event.command_name)
        if collection_name in WATCHED_COLLECTIONS:
            self._invalidate_fn()

    def succeeded(self, event): ...  # no-op, invalidation already done in started()
    def failed(self, event): ...     # no-op

# In MongoDBService.connect():
self.client = MongoClient(self.mongo_url, event_listeners=[listener])
```

**Why this works**: the listener sits below the pymongo driver itself, so it intercepts every write regardless of which application code path (or future code) triggered it — no risk of forgetting to invalidate at a new call site.

**Why not patch each call site**: this project has ~59 direct write call sites across 5 files (no `MongoDBService` method wraps them all). Patching each one is fragile and doesn't cover code added later.

**mypy**: pymongo is typed (`py.typed`) and mypy runs in the project venv, so `CommandListener` subclasses cleanly — no `# type: ignore` needed (an unused one fails the hook with `warn_unused_ignores`).

**Example**: `src/back_office_lmelp/services/dashboard_stats_invalidation_listener.py` (Issue #279) — full details in [docs/dev/dashboard-stats-cache.md](docs/dev/dashboard-stats-cache.md)

**Exception — metrics whose writes happen outside this MongoClient**: the `CommandListener` above only sees writes issued through this backend's own `MongoClient`. A metric whose source data is written by an *external* app cannot be invalidated by that listener — the write is invisible to it. Don't force such a metric into the shared 5-minute dashboard cache; expose it via its own **uncached** endpoint instead, loaded by a separate frontend call rather than folded into `collections_statistics`. (Historical example, no longer applicable: `episodes_without_transcription` used this pattern via `GET /api/episodes/without-transcription/count` while the PGX transcription pipeline still ran from the legacy lmelp Streamlit app — Issue #298. Since Issue #302 ported that pipeline into this backend's own `MongoClient`, the write is no longer external, and the metric was folded back into the standard cached `collections_statistics` payload.)

**Trade-off, not an absolute rule**: when the metric is expensive or noisy to recompute (disk I/O on a mounted volume, a warning logged per anomaly), staying stale up to 5 minutes can be the better deal. `pap_remises_a_integrer_count` (fiches `pap_remises` written by lmelp-pap, minus those already integrated into `episodes`, each remaining one checked against a file on disk) lives in the cached payload on purpose: the user chose up to 5 minutes of delay (or « Actualiser ») over re-testing every file and re-logging every missing one on each home page visit. Its computation runs through `asyncio.to_thread()` inside `_compute_dashboard_stats()`'s `gather`, wrapped so a failure only nulls its own tile.

**Isolate each metric's own failure inside a multi-metric aggregator**: a single unguarded metric computation (e.g. one `count_documents()` call among a dozen in `StatsService.get_cache_statistics()`) that raises breaks the *entire* payload, not just its own field — the exception propagates through `asyncio.gather()` in `_compute_dashboard_stats()` and turns all 14 dashboard tiles into a 500, not just the one tied to the failing metric. Wrap each metric call in a small helper that catches, logs, and returns `None` on failure:

```python
def _safe(self, metric_name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as e:
        logger.error(f"Erreur lors du calcul de la métrique '{metric_name}': {e}")
        return None

stats["episodes_without_transcription_count"] = self._safe(
    "episodes_without_transcription_count", self._count_episodes_without_transcription
)
```

On the frontend, make sure the error-path fallback object (e.g. `Dashboard.vue`'s `catch` block in `loadDashboardStats()`) lists **every** key the template reads, explicitly set to `null` — an *absent* key looks identical to `null` at first render (`v-if="... !== 0"` lets `undefined` through, same as `null`), but a template that also checks `!= null` before showing a value stays stuck on a loading placeholder (`'...'`) forever, even after a later successful reload overwrites the object, if that key was never part of the fallback shape to begin with (Issue #310).

### Validation - Double Layer Pattern

**For critical operations (LLM saves, payments, data modifications):**

```python
# BACKEND - Security validation (app.py)
def _validate_summary(summary: str) -> tuple[bool, str | None]:
    """Validate LLM-generated summary."""
    if not summary or not summary.strip():
        return False, "Le résumé est vide"
    if len(summary) > 50000:
        return False, "Résumé anormalement long (malformé)"
    if re.search(r' {100,}', summary):
        return False, "Trop d'espaces consécutifs (bug LLM)"
    if "SECTION_REQUISE" not in summary:
        return False, "Section requise manquante"
    return True, None

@app.post("/api/save")
async def save(data: dict):
    is_valid, error = _validate_summary(data["summary"])
    if not is_valid:
        raise HTTPException(status_code=400, detail=error)
    db.save(data)  # Save only if valid
```

```javascript
// FRONTEND - UX validation (Component.vue)
async saveSummary() {
  // Same validation criteria as backend
  const validation = this.validateSummary(this.summary);
  if (!validation.isValid) {
    this.error = validation.error;  // Show error immediately
    return;  // Stop before API call
  }

  // Call API only if frontend validation passes
  await axios.post('/api/save', { summary: this.summary });
}
```

**Benefits**:
- ✅ Frontend: Immediate feedback (no network wait)
- ✅ Backend: Security (validation enforced server-side)
- ✅ Consistency: Same validation logic both sides
- ✅ UX: Clear error messages with HTTP 400

### LLM Output — Check `finish_reason` and the Downstream Parser

**CRITICAL**: a valid-looking LLM response is not proof of a usable one.

```python
# ❌ WRONG - a response cut off by max_tokens is often well-formed markdown
summary = response.choices[0].message.content
if self._validate_markdown_format(summary)["valid"]:
    return summary

# ✅ CORRECT - reject truncation before validating the format
if response.choices[0].finish_reason == "length":
    raise ValueError("Réponse LLM tronquée: ...")
```

**A retry needs a different request**: at low temperature, resending the same request reproduces the same failure (`PHASE1_ATTEMPT_TEMPERATURES`).

**Measure a generation parameter or prompt change against the consumer, not only the validator**: `frequency_penalty` stopped the space runaway and passed `_validate_markdown_format`, but turned `**Nom**:` into `**Nom** :`, which `AvisExtractionService` ignores — about half the reviews lost, with no error. Count extracted reviews on real output before keeping such a change (Issue #322).

**Repair purely syntactic drift before validating, don't reject it**: Phase 2 sometimes drops the `|---|` line under table headers (the table then renders as plain text). `ensure_table_separators()` (`utils/markdown_tables.py`) reinserts it on both phases' output before `_validate_markdown_format()`, so Phase 2 keeps its name corrections. To find which phase broke a saved summary, compare `summary` with `summary_phase1` in MongoDB (Issue #347).

**Validate with the consumer's own parser, not a second regex**: `_validate_markdown_format()` calls `AvisExtractionService.find_unparsable_section1_entries()`, so the validator cannot drift from what extraction really reads.

**Real Azure calls in tests**: pytest loads `.env`, so `skip_if_no_azure` does not skip locally and `test_generate_summary_episode_2017_04_09_should_succeed` makes a billed call. Exclude it with `-k "not 2017_04_09"` when budget matters.

**Example**: `src/back_office_lmelp/services/avis_critiques_generation_service.py` — full details in [docs/dev/llm-avis-critiques-generation.md](docs/dev/llm-avis-critiques-generation.md)

### Debug Logging Strategy

**Pattern recommandé** : Conserver les logs debug dans le code et les contrôler via variables d'environnement.

**❌ MAUVAISE approche** (ancienne) :
```python
# Ajouter des logs debug pendant le développement
logger.info(f"🔍 [DEBUG] verify_book: search_term='{search_term}'")

# Les supprimer avant commit
# ❌ Perte d'informations de diagnostic pour le futur
```

**✅ BONNE approche** (actuelle) :
```python
# 1. Ajouter un flag de contrôle dans __init__
self._debug_log_enabled = os.getenv("FEATURE_DEBUG_LOG", "0").lower() in ("1", "true")

# 2. Garder les logs conditionnels dans le code
if self._debug_log_enabled:
    logger.info(f"🔍 [DEBUG] verify_book: search_term='{search_term}'")
    logger.info(f"🔍 [DEBUG] _find_best_book_match: {len(books)} livre(s)")

# 3. Pour contenus volumineux : écrire dans des fichiers (évite saturation terminal)
if self._debug_log_enabled:
    from pathlib import Path
    from datetime import datetime

    debug_dir = Path("/tmp/feature_debug")
    debug_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    debug_file = debug_dir / f"output_{timestamp}.txt"
    debug_file.write_text(large_content, encoding="utf-8")

    logger.info(f"📁 Fichier debug: {debug_file}")
```

**Avantages** :
- ✅ Logs disponibles pour diagnostic futur (activation via env var)
- ✅ Pas de pollution en production (désactivé par défaut)
- ✅ Facilite le debugging des problèmes complexes (matching, scraping, etc.)
- ✅ Historique conservé pour comprendre les décisions passées
- ✅ Fichiers debug partageables dans issues GitHub (diagnostics post-mortem)
- ✅ Pas de saturation terminal avec contenus volumineux (>1MB)

**Convention de nommage** :
- Pattern : `{FEATURE}_DEBUG_LOG` (ex: `AVIS_CRITIQUES_DEBUG_LOG`, `BABELIO_DEBUG_LOG`)
- Valeurs : `0` (défaut, désactivé) ou `1`/`true` (activé)
- Scope : Une variable par feature/service majeur
- Répertoire debug : `/tmp/{feature}_debug/` pour fichiers temporaires

**Configuration développement** :
```bash
# scripts/start-dev.sh active automatiquement les logs debug pertinents
export BABELIO_DEBUG_LOG=1
export AVIS_CRITIQUES_DEBUG_LOG=1

# En production : toujours désactivé (valeur par défaut)
```

**Exemples de logs debug utiles** :
- Comparaisons de similarité (matching auteur/titre)
- Étapes de scraping et parsing
- Décisions de fallback
- Résultats intermédiaires de traitements complexes
- Sorties brutes de LLM (génération de contenu)
- Contenu rejeté par validation (diagnostics d'échec)

**Documentation** :
- Variables disponibles : Voir `docs/user/debug-logging.md`
- Configuration Docker : Voir docker-lmelp issue #38
- Variables d'environnement dev : Voir `docs/dev/environment-variables.md`

## Écosystème lmelp : schéma à tenir à jour

La page [Écosystème lmelp](https://castorfou.github.io/lmelp-mobile/ecosysteme/) de
lmelp-mobile (`docs/ecosysteme.md` dans `castorfou/lmelp-mobile`) décrit les flux de toute
la stack (« Mise à jour des données », « Mise à jour du code ») et ce qui déclenche chacun.
Toute modification d'un de ces flux faite ici doit s'accompagner d'une issue dans
`castorfou/lmelp-mobile` pour mettre la page à jour, avec le changement et la PR concernée
(`gh issue create --repo castorfou/lmelp-mobile`).

Changements concernés côté back-office-lmelp :

- nouvel endpoint appelé par Automatisch, ou changement de `POST /api/rss/sync` /
  `POST /api/pgx/transcription/start` ;
- changement du réessai PGX (`pgx_transcription_retry_interval_hours`, toutes les heures),
  du rythme des requêtes Babelio (`BABELIO_FAIR_SEC`) ou de la durée de validité du cookie
  Babelio (`BABELIO_COOKIE_MAX_AGE_SEC`) ;
- nouvelle notification ntfy, ou notification modifiée (`utils/ntfy.py`) ;
- changement de la lecture de la copie Calibre (`metadata.db`) ;
- workflow CI qui publie les images (`.github/workflows/docker-publish.yml`).

La même consigne figure dans le `CLAUDE.md` de lmelp-mobile.

## Documentation Guidelines

### Writing Documentation
- ✅ Describe **current state** (what it does now)
- ✅ Technical specifications and usage examples
- ❌ NO historical references ("Issue #X improved this...")
- ❌ NO evolution narratives ("we first implemented X, then Y...")
- ❌ NO test counts in documentation

**See [detailed guide](docs/dev/claude-ai-guide.md#documentation-guidelines) for examples.**

## Dependencies

### Backend
- FastAPI, MongoDB (motor/pymongo)
- pandas, numpy
- beautifulsoup4, html5lib
- pytest, ruff, mypy, pre-commit

### Frontend
- Vue.js 3, Vite 5.0+
- Axios, lodash.debounce
- Vitest, @vue/test-utils, jsdom

## Quick Fix Commands

```bash
# Fix formatting automatically
ruff format .

# Check linting issues
ruff check . --output-format=github

# Fix specific file
ruff format path/to/file.py
ruff check path/to/file.py --fix

# Reinstall pre-commit hooks (after adding type stubs)
pre-commit clean
pre-commit install
```

## CI/CD Pipeline

- **Backend tests**: Python 3.11 and 3.12 matrix
- **Frontend tests**: Node.js 18 with npm cache
- **Documentation**: MkDocs build and GitHub Pages deployment
- **Security scan**: detect-secrets on all files
- **Quality gate**: All test suites must pass before deployment

**Versions des actions GitHub** : chaque action des workflows doit tourner sous Node 24. `tests/test_github_actions.py` impose une majeure minimale par action (`MIN_MAJOR`) et refuse une action absente de cette table. Pour ajouter ou monter une action, lire le `runs.using` de son `action.yml` au tag visé (`gh api "repos/<owner>/<action>/contents/action.yml?ref=<tag>"`), puis compléter `MIN_MAJOR`. `astral-sh/setup-uv` ne publie plus de tag flottant : tag exact `vX.Y.Z`. Dans un bloc `tags: |` de `docker/metadata-action` (v6+), un `# ...` en fin de ligne fait partie de la valeur : pas de `# pragma` dans ces lignes. Pas de Dependabot : une PR sur `docs.yml` (fichier du template) créerait des rejets au `cruft update` suivant.

**GitHub Pages** : la source doit rester « GitHub Actions » (`gh api "repos/{owner}/{repo}/pages" --jq .build_type` affiche `workflow`). Sur un dépôt public dont on est admin, `.devcontainer/scripts/enable_pages.sh` l'active tout seul à l'ouverture d'un terminal (une fois `gh` authentifié) ; sinon il affiche une ligne et le réglage se fait à la main (`docs/cheatsheets/mkdocs.md`, section « Activer GitHub Pages »). `docs.yml` se lance aussi depuis une autre branche (`gh workflow run docs.yml --ref <branche>`) si elle est autorisée dans l'environnement `github-pages` ; la doc publiée remplace alors celle de `main` jusqu'au prochain déploiement depuis `main` (voir `docs/cheatsheets/mkdocs.md`).

## Template Update

La skill `/cruft-update` (`.claude/skills/cruft-update/`) applique les évolutions de PyFoundry : `cruft update`, lecture du CHANGELOG et des migrations, résolution des rejets (`.rej`, marqueurs de conflit) selon le propriétaire de chaque fichier, vérifications, commit. Elle vient du template : ne la modifie pas ici, la prochaine mise à jour l'écraserait.

## Agent Skills

Le plugin [mattpocock-skills](https://github.com/mattpocock/skills) est activé dans `.claude/settings.json`. Ce réglage ne le télécharge pas : chaque utilisateur l'installe une fois sur sa machine (`/plugins` → **Plugins** → `mattpocock-skills` → **Install for this project**).

- **Issue tracker** : GitHub Issues (`castorfou/back-office-lmelp`), via `gh`. See `docs/agents/issue-tracker.md`.
- **Triage labels** : `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.
- **Domain docs** : contexte unique, `CONTEXT.md` et `docs/adr/` à la racine, créés au besoin. See `docs/agents/domain.md`.

## Git Best Practices

- ✅ Use separate commits instead of amending pushed commits
- ❌ AVOID `git commit --amend` on branches already pushed to remote
- ✅ Use descriptive commit messages
- ❌ NEVER force push to main/master

## Additional Resources

- **Production Documentation**: https://castorfou.github.io/back-office-lmelp/
- **Detailed Development Guide**: [docs/dev/claude-ai-guide.md](docs/dev/claude-ai-guide.md)
- **API Documentation**: Start backend and visit `/docs` endpoint
- **OpenAPI Specification**: `/openapi.json` endpoint
