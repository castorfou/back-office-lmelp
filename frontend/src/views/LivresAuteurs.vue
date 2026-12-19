<template>
  <div class="livres-auteurs">
    <!-- Navigation -->
    <Navigation pageTitle="Livres et Auteurs" />

    <main>
      <!-- Sélecteur d'épisode -->
      <section class="episode-selector-section">
        <div class="episode-selector card">
          <!-- État de chargement des épisodes -->
          <div v-if="episodesLoading" class="loading">
            Chargement des épisodes avec avis critiques...
          </div>

          <!-- Affichage d'erreur des épisodes -->
          <div v-if="episodesError" class="alert alert-error">
            {{ episodesError }}
            <button @click="loadEpisodesWithReviews" class="btn btn-primary" style="margin-left: 1rem;">
              Réessayer
            </button>
          </div>

          <!-- Sélecteur d'épisode -->
          <div v-if="!episodesLoading && !episodesError" class="form-group">
            <label for="episode-select" class="form-label">
              Choisir un épisode avec avis critiques ({{ episodesWithReviews?.length || 0 }} disponibles)
            </label>
            <div class="episode-select-wrapper">
              <button
                class="nav-episode-btn prev-btn"
                @click.prevent="selectPreviousEpisode"
                :disabled="!hasPreviousEpisode || validatingWithBabelio"
                aria-label="Épisode précédent"
                data-testid="prev-episode-button"
              >
                ◀️ Précédent
              </button>
              <EpisodeDropdown
                v-model="selectedEpisodeId"
                :episodes="episodesWithReviews || []"
                :disabled="validatingWithBabelio"
                @update:modelValue="onEpisodeChange"
              />
              <button
                class="nav-episode-btn next-btn"
                @click.prevent="selectNextEpisode"
                :disabled="!hasNextEpisode || validatingWithBabelio"
                aria-label="Épisode suivant"
                data-testid="next-episode-button"
              >
                Suivant ▶️
              </button>
            </div>
          </div>
        </div>

      <!-- Légende des statuts -->
      <section v-if="selectedEpisodeId && !loading && !error && books.length > 0" class="legend-section">
        <div class="legend-box">
          <h6>Statuts des épisodes :</h6>
          <ul class="legend-list">
            <li>
              <span class="badge bg-success">🟢</span>
              <strong>Mongo</strong>: Livre trouvé et stocké dans MongoDB
            </li>
            <li>
              <span class="badge bg-secondary">⚪</span>
              <strong>Gris</strong>: Épisode sans analyse (pas d'entrée dans livresauteurs_cache)
            </li>
            <li>
              <span class="badge bg-warning">🟠</span>
              <strong>Suggested</strong>: Livre suggéré par Babelio (à vérifier)
            </li>
            <li>
              <span class="badge bg-danger">🔴</span>
              <strong>Rouge</strong>: Analyse incomplète (certains livres pas au statut "mongo")
            </li>
          </ul>
        </div>
      </section>

        <!-- Détails de l'épisode (accordéon replié) -->
        <div v-if="selectedEpisode" class="episode-details-accordion">
          <button
            @click="showEpisodeDetails = !showEpisodeDetails"
            class="accordion-toggle"
            :aria-expanded="showEpisodeDetails"
          >
            <span class="toggle-icon">{{ showEpisodeDetails ? '▼' : '▶' }}</span>
            <span class="toggle-label">Détails de l'épisode (titre et description)</span>
          </button>
          <div v-if="showEpisodeDetails" class="accordion-content">
            <div class="episode-info-container">
              <!-- Logo RadioFrance cliquable à gauche -->
              <a
                v-if="selectedEpisodeFull && selectedEpisodeFull.episode_page_url"
                :href="selectedEpisodeFull.episode_page_url"
                target="_blank"
                rel="noopener noreferrer"
                class="episode-logo-link"
                title="Voir la page de l'épisode sur RadioFrance"
              >
                <img
                  src="@/assets/le-masque-et-la-plume-logo.jpg"
                  alt="Logo Le Masque et la Plume"
                  class="episode-logo"
                />
              </a>

              <!-- Informations de l'épisode à droite -->
              <div class="episode-info">
                <div class="info-section">
                  <strong>Titre :</strong>
                  <p class="episode-title">{{ episodeDisplayTitle }}</p>
                </div>
                <div class="info-section">
                  <strong>Description :</strong>
                  <p class="episode-description">{{ episodeDisplayDescription }}</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      <div v-if="deleteError" class="alert alert-error" data-testid="delete-error">
        {{ deleteError }}
      </div>

      <!-- Bloc Babelio : validation des livres, juste au-dessus de la liste -->
      <!-- Validation Babelio : seulement sur geste explicite (ses 403 se transforment en ban IP) -->
      <div v-if="selectedEpisodeId && !loading && (booksNeedValidation || validatingWithBabelio)" class="babelio-validate-bar">
        <span>Des livres de cet épisode ne sont pas encore validés avec Babelio.</span>
        <div class="babelio-validate-actions">
          <button
            @click="validateWithBabelio"
            :disabled="validatingWithBabelio || !babelioCookieUsable"
            :title="babelioCookieUsable ? null : babelioCookieMissingHint"
            class="btn-validate-babelio"
            data-test="validate-babelio-button"
          >
            {{ babelioValidationLabel }}
          </button>
          <button
            v-if="babelioValidationPaused"
            @click="stopBabelioValidation"
            class="btn-stop-babelio"
            data-test="stop-babelio-validation"
            title="Enregistrer les livres déjà validés et laisser les autres à valider"
          >
            ⏹ Arrêter
          </button>
        </div>
      </div>

      <!-- Alerte blocage Babelio : ban IP (connexion qui n'aboutit pas) ou 403 (cookie) -->
      <div v-if="babelioBlocked" class="babelio-blocked-banner" data-test="babelio-blocked-banner">
        <template v-if="babelioIpBanned">
          🚫 Babelio injoignable : IP bannie, inutile de changer le cookie. Le ban dure en général environ 24 h.
        </template>
        <template v-else-if="babelioCaptcha">
          🧩 Babelio demande une vérification humaine : connectez-vous à Babelio, puis collez un nouveau cookie ci-dessous. Un cookie copié sans être connecté au compte déclenche cette vérification.
        </template>
        <template v-else>
          ⚠️ Babelio a bloqué les requêtes (403). Le cookie Babelio est probablement expiré ou la session fermée — connectez-vous à babelio.com et collez un cookie frais ci-dessous.
        </template>
        <button @click="babelioBlocked = false" class="babelio-blocked-banner-close" aria-label="Fermer">✕</button>
      </div>

      <!-- Cookie Babelio : le serveur est la seule source du cookie -->
      <section v-if="selectedEpisodeId" class="babelio-cookie-section">
        <BabelioCookiePanel
          :status="babelioStatus"
          :open="cookiePanelOpen"
          @saved="onBabelioCookieSaved"
          @refresh="loadBabelioStatus"
          @cookie-state="babelioCookieState = $event"
          @cookie-remaining="babelioCookieRemaining = $event"
        >
          <template #actions>
            <!-- .prevent : dans le <summary>, le clic plierait aussi le panneau -->
            <button
              @click.prevent="refreshEpisodeCache"
              :disabled="validatingWithBabelio || !babelioCookieUsable"
              class="btn-refresh-validation"
              data-testid="refresh-cache-button"
              :title="babelioCookieUsable
                ? 'Vider le cache de l\'épisode, réextraire les livres et relancer la validation Babelio'
                : babelioCookieMissingHint"
            >
              🔄 Relancer la validation
            </button>
          </template>
        </BabelioCookiePanel>
      </section>

      </section>




      <!-- Section simplifiée : nombre de livres extraits seulement -->
      <section v-if="selectedEpisodeId && !loading && !error && books.length > 0" class="stats-section">
        <div class="simple-stats">
          <span class="books-count">{{ books.length }} livre(s) extrait(s)</span><span v-if="programBooksValidationStats.total > 0" class="validation-stats"> — au programme : {{ programBooksValidationStats.traites }} traités, {{ programBooksValidationStats.suggested }} suggested, {{ programBooksValidationStats.not_found }} not found<template v-if="programBooksValidationStats.a_valider > 0">, {{ programBooksValidationStats.a_valider }} à valider</template></span>
        </div>
      </section>

      <!-- Message d'aide si aucun épisode sélectionné -->
      <div v-if="!selectedEpisodeId && !episodesLoading && !episodesError" class="help-message card">
        <h3>👆 Sélectionnez un épisode pour commencer</h3>
        <p>
          Choisissez un épisode dans la liste déroulante ci-dessus pour voir les livres et auteurs
          extraits de ses avis critiques.
        </p>
        <div class="features">
          <h4>Fonctionnalités disponibles :</h4>
          <ul>
            <li>📚 Extraction des livres discutés au programme</li>
            <li>✍️ Identification des auteurs et éditeurs</li>
            <li>📋 Affichage en tableau simple et navigable</li>
            <li>🔄 Tri alphabétique par colonnes (cliquez sur les en-têtes)</li>
            <li>🔍 Recherche et filtrage des résultats</li>
          </ul>
        </div>
      </div>


      <!-- Filtre de recherche -->
      <section v-if="selectedEpisodeId && !loading && !error && books.length > 0" class="filter-section">
        <div class="filter-controls">
          <input
            v-model="searchFilter"
            type="text"
            placeholder="Filtrer par auteur, titre ou éditeur..."
            class="search-input"
          />
          <span class="search-help">💡 Cliquez sur les en-têtes du tableau pour trier</span>
        </div>
      </section>



      <!-- État de chargement -->
      <div v-if="selectedEpisodeId && loading" class="loading-state">
        <div class="loader"></div>
        <p>Chargement des livres et auteurs...</p>
      </div>

      <!-- État d'erreur -->
      <div v-if="selectedEpisodeId && error" class="error-state">
        <div class="error-icon">❌</div>
        <h3>Erreur de chargement</h3>
        <p>{{ error }}</p>
        <button @click="loadBooksForEpisode" class="retry-button">Réessayer</button>
      </div>

      <!-- État vide -->
      <div v-if="selectedEpisodeId && !loading && !error && books.length === 0" class="empty-state">
        <div class="empty-icon">📚</div>
        <h3>Aucun livre trouvé</h3>
        <p>Aucun livre n'a pu être extrait des avis critiques de cet épisode.</p>
      </div>

      <!-- Tableau des livres -->
      <section v-if="selectedEpisodeId && !loading && !error && filteredBooks.length > 0" class="books-section">
        <div class="table-container">
          <table class="books-table">
            <thead>
              <tr>
                <th class="status-header" @click="setSortOrder('status')" data-testid="status-header" role="columnheader" aria-sort="none" aria-label="Programme ou Coup de coeur">
                  <!-- Petite colonne d'état: programme / coup de coeur -->
                  <span class="status-header-icon" title="Cliquer pour trier" aria-hidden="true">
                    <!-- Outlined circle with transparent interior -->
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Statut">
                      <circle cx="12" cy="12" r="8" stroke="currentColor" stroke-width="2" fill="none" />
                    </svg>
                  </span>
                </th>
                <th v-if="ecoute.pret" class="sortable-header th-emission" @click="setSortOrder('emission')"
                  title="Ordre de l'émission : heure de début du Passage">
                  ⏱ Émission
                  <span class="sort-indicator" :class="getSortClass('emission')">↕</span>
                </th>
                <th class="sortable-header author-header" @click="setSortOrder('author')">
                  Auteur
                  <span class="sort-indicator" :class="getSortClass('author')">↕</span>
                </th>
                <th class="sortable-header title-header" @click="setSortOrder('title')">
                  Titre
                  <span class="sort-indicator" :class="getSortClass('title')">↕</span>
                </th>
                <th class="sortable-header publisher-header" @click="setSortOrder('publisher')">
                  Éditeur
                  <span class="sort-indicator" :class="getSortClass('publisher')">↕</span>
                </th>
                <th :class="['validation-header', { 'validation-header-expanded': !showYamlColumn }]">
                  Validation Biblio
                  <button
                    v-if="!showYamlColumn"
                    @click="toggleYamlColumn"
                    class="toggle-yaml-btn-inline"
                    title="Afficher la colonne YAML"
                  >
                    👁️‍🗨️
                  </button>
                </th>
                <th v-if="showYamlColumn" class="capture-header">
                  <button
                    @click="toggleYamlColumn"
                    class="toggle-yaml-btn-only"
                    title="Masquer la colonne YAML"
                  >
                    👁️
                  </button>
                </th>
                <th class="actions-header" data-testid="actions-header">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
                <tr v-for="book in filteredBooks" :key="`${book.episode_oid}-${book.auteur}-${book.titre}`" :class="['book-row', { 'mongo-book': book.status === 'mongo', 'la-ligne-active': ligneActive(book) }]" data-testid="book-item">
                <td class="status-cell" style="text-align:center" data-testid="status-cell-{{book.episode_oid}}">
                  <!-- Programme: blue/bold target icon -->
                  <span v-if="book.programme" class="status-icon programme" title="Au programme" role="img" aria-label="Programme">
                    <svg width="18" height="18" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none">
                      <circle cx="12" cy="12" r="8" fill="#0B5FFF" />
                      <circle cx="12" cy="12" r="4" fill="#FFFFFF" />
                    </svg>
                  </span>
                  <!-- Coup de coeur: red heart with high contrast -->
                  <span v-else-if="book.coup_de_coeur" class="status-icon coeur" title="Coup de coeur" role="img" aria-label="Coup de coeur">
                    <svg width="18" height="18" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none">
                      <path d="M12 21s-7.5-4.5-9.3-7.1C-0.4 9.8 3 5 7.4 7.1 9.1 8 10 9.6 12 11.3c2-1.7 2.9-3.3 4.6-4.2C21 5 24.4 9.8 21.3 13.9 19.5 16.5 12 21 12 21z" fill="#D93025" />
                    </svg>
                  </span>
                  <!-- Empty when no flag -->
                  <span v-else class="status-icon empty" aria-hidden="true"></span>
                </td>
                <td v-if="ecoute.pret" class="td-emission">
                  <span class="passage-heure">{{ passageDe(book) ? fmtPassage(passageDe(book).debut) : '—' }}</span>
                </td>
                <td class="author-cell">
                  <!-- Issue #96: Lien cliquable vers page auteur si ID disponible -->
                  <router-link
                    v-if="book.author_id"
                    :to="`/auteur/${book.author_id}`"
                    class="clickable-link"
                    data-test="author-link"
                  >
                    {{ getDisplayedAuthor(book) }}
                  </router-link>
                  <span v-else>{{ getDisplayedAuthor(book) }}</span>
                </td>
                <td class="title-cell">
                  <button v-if="ecoute.pret" type="button" :class="['la-rond', { absent: !passageDe(book) }]"
                    :aria-label="passageDe(book) ? 'Écouter le Passage' : 'Placer le livre dans la transcription'"
                    :title="passageDe(book) ? `Écouter le Passage (${fmtPassage(passageDe(book).fin - passageDe(book).debut)})` : 'Pas de Passage repéré pour ce titre : le placer dans la transcription'"
                    @click="ecouterLigne(book)">
                    <template v-if="passageDe(book)">{{ enLecture(book) ? '⏸' : '▶' }}</template>
                    <template v-else>○</template>
                  </button>
                  <!-- Issue #96: Lien cliquable vers page livre si ID disponible -->
                  <router-link
                    v-if="book.book_id"
                    :to="`/livre/${book.book_id}`"
                    class="clickable-link"
                    data-test="title-link"
                  >
                    {{ getDisplayedTitle(book) }}
                  </router-link>
                  <span v-else>{{ getDisplayedTitle(book) }}</span>
                </td>
                <td class="publisher-cell">
                  {{ getDisplayedPublisher(book) || '-' }}
                </td>
                <td :class="['validation-cell', { 'validation-cell-expanded': !showYamlColumn }]">
                  <BiblioValidationCell
                    v-if="book.status !== 'mongo'"
                    :author="book.auteur"
                    :title="book.titre"
                    :publisher="book.editeur || ''"
                    :episode-id="selectedEpisodeId"
                    :book-key="getBookKey(book)"
                    :stored-status="book.status || null"
                    :stored-suggestion="getStoredSuggestion(book)"
                    :validating="validatingBookKey === getBookKey(book)"
                    :babelio-usable="babelioCookieUsable"
                    :babelio-hint="babelioCookieMissingHint"
                    :before-validate="probeBabelioForRow"
                    @validation-status-change="handleValidationStatusChange"
                  />
                  <span v-else class="mongo-status">✅ Traité</span>
                </td>
                <td v-if="showYamlColumn" class="capture-cell">
                  <button
                    v-if="book.status !== 'mongo'"
                    @click="captureFixtures(book)"
                    class="btn-capture-fixtures"
                    title="Capturer les appels API pour les fixtures"
                    :data-testid="`capture-button-${book.episode_oid}-${book.auteur}-${book.titre}`"
                  >
                    🔄 YAML
                  </button>
                  <span v-else class="mongo-status">-</span>
                </td>
                <td class="actions-cell">
                  <!-- Action buttons hidden for mongo status -->
                  <template v-if="book.status !== 'mongo'">
                    <button
                      v-if="getValidationStatus(book) === 'verified' && !validatingWithBabelio"
                      @click="autoProcessVerified(book)"
                      class="btn btn-success btn-sm"
                      data-testid="auto-process-verified-btn"
                      title="Traiter automatiquement ce livre vérifié"
                    >
                      ✅ Traiter
                    </button>

                    <button
                      v-if="getValidationStatus(book) === 'corrected'"
                      @click="validateSuggestion(book)"
                      class="btn btn-warning btn-sm"
                      data-testid="validate-suggestion-btn"
                      title="Valider cette suggestion"
                    >
                      🔍 Valider
                    </button>

                    <button
                      v-if="getValidationStatus(book) === 'not_found'"
                      @click="addManualBook(book)"
                      class="btn btn-danger btn-sm"
                      data-testid="manual-add-btn"
                      title="Ajouter manuellement ce livre"
                    >
                      ➕ Ajouter
                    </button>

                    <button
                      @click="confirmDeleteCacheEntry(book)"
                      class="btn btn-outline-danger btn-sm"
                      data-testid="delete-cache-entry-btn"
                      title="Supprimer cette entrée détectée par erreur"
                    >
                      🗑️ Supprimer
                    </button>
                  </template>
                  <button
                    v-else-if="book.cache_id"
                    @click="rouvrirLivre(book)"
                    class="btn btn-outline-secondary btn-sm"
                    data-testid="reopen-book-btn"
                    title="Défaire la validation pour corriger ce livre"
                  >
                    ↩ Rouvrir
                  </button>
                  <span v-else class="mongo-status">-</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- Écouter l'émission : Passages et transcription (Issue #427) -->
      <section v-if="ecoute.pret && selectedEpisodeId && !loading && !error" ref="sectionEcoute"
        class="card section-ecoute" data-test="ecouter-emission">
        <h3 class="titre-ecoute">🎧 Écouter l'émission · Passages et transcription</h3>
        <EcouteEmission />
      </section>

      <!-- Message de filtrage -->
      <div v-if="selectedEpisodeId && !loading && !error && books.length > 0 && filteredBooks.length === 0" class="no-results">
        <div class="no-results-icon">🔍</div>
        <h3>Aucun résultat</h3>
        <p>Aucun livre ne correspond aux critères de recherche "{{ searchFilter }}"</p>
      </div>
    </main>

    <!-- ========== MODAUX POUR TÂCHE 3 ========== -->

    <!-- Modal de validation des suggestions -->
    <div
      v-if="showValidationModal"
      class="modal-overlay"
      data-testid="validation-modal"
      @click="closeValidationModal"
    >
      <div class="modal-content" @click.stop>
        <h3>Valider la suggestion</h3>

        <div v-if="currentBookToValidate" class="book-validation-info">
          <div class="original-info">
            <h4>Données originales :</h4>
            <p><strong>Auteur :</strong> {{ currentBookToValidate.auteur }}</p>
            <p><strong>Titre :</strong> {{ currentBookToValidate.titre }}</p>
          </div>

          <div class="suggested-info">
            <h4>Suggestions Babelio :</h4>
            <p><strong>Auteur :</strong> {{ getSuggestionForCurrentBook()?.author || 'N/A' }}</p>
            <p><strong>Titre :</strong> {{ getSuggestionForCurrentBook()?.title || 'N/A' }}</p>
          </div>

          <div class="editable-form">
            <h4>Validation finale (modifiable) :</h4>

            <!-- Issue #159: Champ URL Babelio pour auto-remplissage -->
            <div class="form-group babelio-url-group">
              <label for="validation-babelio-url-input">
                URL Babelio (optionnel) :
                <button
                  v-if="validationBabelioUrl && !validationExtractingFromUrl"
                  @click="extractFromBabelioUrl('validation')"
                  class="btn-extract-url"
                  type="button"
                  title="Extraire les informations depuis l'URL Babelio"
                >
                  🔄 Extraire
                </button>
                <span v-if="validationExtractingFromUrl" class="extracting-indicator">
                  ⏳ Extraction en cours...
                </span>
              </label>
              <input
                id="validation-babelio-url-input"
                v-model="validationBabelioUrl"
                type="text"
                class="form-control"
                data-testid="validation-babelio-url-input"
                placeholder="https://www.babelio.com/livres/..."
              />
              <div v-if="validationUrlError" class="url-error">{{ validationUrlError }}</div>
              <!-- Cookie Babelio : seulement avec une URL, seul cas où Babelio intervient -->
              <BabelioCookiePanel
                v-if="validationBabelioUrl"
                :status="babelioStatus"
                :open="!babelioCookieUsable || validationUrlBlocked"
                data-testid="validation-babelio-cookie-panel"
                @saved="onModalCookieSaved('validation')"
                @refresh="loadBabelioStatus"
                @cookie-state="babelioCookieState = $event"
              />
            </div>

            <div class="form-group">
              <label for="validation-author-input">Auteur :</label>
              <input
                id="validation-author-input"
                v-model="validationForm.author"
                type="text"
                class="form-control"
                data-testid="validation-author-input"
                placeholder="Nom de l'auteur"
              />
            </div>

            <div class="form-group">
              <label for="validation-title-input">Titre :</label>
              <input
                id="validation-title-input"
                v-model="validationForm.title"
                type="text"
                class="form-control"
                data-testid="validation-title-input"
                placeholder="Titre du livre"
              />
            </div>

            <div class="form-group">
              <label for="validation-publisher-input">Éditeur :</label>
              <input
                id="validation-publisher-input"
                v-model="validationForm.publisher"
                type="text"
                class="form-control"
                data-testid="validation-publisher-input"
                placeholder="Nom de l'éditeur"
              />
            </div>
          </div>
        </div>

        <div class="modal-actions">
          <button
            @click="confirmValidation"
            class="btn btn-success"
            data-testid="confirm-validation-btn"
          >
            ✅ Confirmer la validation
          </button>
          <button
            @click="closeValidationModal"
            class="btn btn-secondary"
            data-testid="cancel-modal-btn"
          >
            ❌ Annuler
          </button>
        </div>
      </div>
    </div>

    <!-- Modal d'ajout manuel -->
    <div
      v-if="showManualAddModal"
      class="modal-overlay"
      data-testid="manual-add-modal"
      @click="closeManualAddModal"
    >
      <div class="modal-content" @click.stop>
        <h3>Ajouter manuellement un livre</h3>

        <div class="manual-add-form">
          <!-- Issue #159: Champ URL Babelio pour auto-remplissage -->
          <div class="form-group babelio-url-group">
            <label for="manual-babelio-url-input">
              URL Babelio (optionnel) :
              <button
                v-if="manualBabelioUrl && !manualExtractingFromUrl"
                @click="extractFromBabelioUrl('manual')"
                class="btn-extract-url"
                type="button"
                title="Extraire les informations depuis l'URL Babelio"
              >
                🔄 Extraire
              </button>
              <span v-if="manualExtractingFromUrl" class="extracting-indicator">
                ⏳ Extraction en cours...
              </span>
            </label>
            <input
              id="manual-babelio-url-input"
              v-model="manualBabelioUrl"
              type="text"
              class="form-control"
              data-testid="manual-babelio-url-input"
              placeholder="https://www.babelio.com/livres/..."
              @keydown.stop
            />
            <div v-if="manualUrlError" class="url-error">{{ manualUrlError }}</div>
            <!-- Cookie Babelio : seulement avec une URL, seul cas où Babelio intervient -->
            <BabelioCookiePanel
              v-if="manualBabelioUrl"
              :status="babelioStatus"
              :open="!babelioCookieUsable || manualUrlBlocked"
              data-testid="manual-babelio-cookie-panel"
              @saved="onModalCookieSaved('manual')"
              @refresh="loadBabelioStatus"
              @cookie-state="babelioCookieState = $event"
            />
          </div>

          <div class="form-group">
            <label for="author-input">Auteur :</label>
            <input
              id="author-input"
              v-model="manualBookForm.author"
              type="text"
              class="form-control"
              data-testid="author-input"
              placeholder="Nom de l'auteur"
              @keydown.stop
            />
          </div>

          <div class="form-group">
            <label for="title-input">Titre :</label>
            <input
              id="title-input"
              v-model="manualBookForm.title"
              type="text"
              class="form-control"
              data-testid="title-input"
              placeholder="Titre du livre"
              @keydown.stop
            />
          </div>

          <div class="form-group">
            <label for="publisher-input">Éditeur :</label>
            <input
              id="publisher-input"
              v-model="manualBookForm.publisher"
              type="text"
              class="form-control"
              data-testid="publisher-input"
              placeholder="Nom de l'éditeur"
              @keydown.stop
            />
          </div>
        </div>

        <div class="modal-actions">
          <button
            @click="submitManualAdd"
            class="btn btn-primary"
            data-testid="submit-manual-add-btn"
            :disabled="!manualBookForm.author || !manualBookForm.title"
          >
            ➕ Ajouter le livre
          </button>
          <button
            @click="closeManualAddModal"
            class="btn btn-secondary"
            data-testid="cancel-modal-btn"
          >
            ❌ Annuler
          </button>
        </div>
      </div>
    </div>

    <!-- Modal de confirmation de suppression (Issue #303) -->
    <div
      v-if="showDeleteConfirmModal"
      class="modal-overlay"
      data-testid="delete-confirm-modal"
      @click="cancelDeleteCacheEntry"
    >
      <div class="modal-content" @click.stop>
        <h3>Supprimer cette entrée ?</h3>
        <p v-if="bookToDelete">
          Voulez-vous vraiment supprimer
          <strong>{{ bookToDelete.titre }}</strong>
          de <strong>{{ bookToDelete.auteur }}</strong> ?
        </p>
        <p class="warning-text">
          Le titre sera écarté durablement de cette émission : il ne produira plus
          ni avis ni livre. Il peut être rétabli depuis la page Émissions.
        </p>

        <div class="modal-actions">
          <button
            @click="deleteCacheEntry"
            class="btn btn-danger"
            data-testid="confirm-delete-btn"
          >
            🗑️ Supprimer définitivement
          </button>
          <button
            @click="cancelDeleteCacheEntry"
            class="btn btn-secondary"
            data-testid="cancel-modal-btn"
          >
            ❌ Annuler
          </button>
        </div>
      </div>
    </div>


  </div>
</template>

<script>
import { livresAuteursService, episodeService } from '../services/api.js';
import Navigation from '../components/Navigation.vue';
import BiblioValidationCell from '../components/BiblioValidationCell.vue';
import EpisodeDropdown from '../components/EpisodeDropdown.vue';
import BabelioCookiePanel from '../components/BabelioCookiePanel.vue';
import { fixtureCaptureService } from '../services/FixtureCaptureService.js';
import BiblioValidationService, { isCookieExpiredResult } from '../services/BiblioValidationService.js';
import { buildBookDataForBackend } from '../utils/buildBookDataForBackend.js';
import { toRowStatus, isTransientStatus, needsBabelioValidation } from '../utils/validationStatus.js';
import { selectEpisodeByBadgePriority } from '../utils/episodeSelection.js';
import debounce from 'lodash.debounce';
import axios from 'axios';
import EcouteEmission from '../components/correction-passages/EcouteEmission.vue';
import * as ecouteEmission from '../services/ecouteEmission.js';
import { fmt as fmtPassage } from '../services/correctionPassages.js';

// Pendant la pause de validation, rythme de relecture du cookie serveur
const PAUSE_POLL_MS = 15000;

export default {
  name: 'LivresAuteurs',

  components: {
    Navigation,
    BiblioValidationCell,
    EpisodeDropdown,
    BabelioCookiePanel,
    EcouteEmission,
  },

  data() {
    return {
      // Données pour les épisodes
      episodesWithReviews: [],
      episodesLoading: true,
      episodesError: null,
      selectedEpisodeId: '',

      // Données pour les livres
      books: [],
      loading: false,
      error: null,
      searchFilter: '',
      currentSortField: 'author',
      sortAscending: true,

      // ========== DONNÉES POUR TÂCHE 4: COMMUNICATION BIBLIOVALIADATIONCELL ==========
      // Map des statuts de validation par livre (clé: episode_oid-auteur-titre)
      validationStatuses: new Map(),
      validationSuggestions: new Map(),
      // Dernier résultat de validation Babelio par livre (sert à enregistrer
      // un livre du résumé qui n'a pas encore d'entrée de cache)
      validationResults: new Map(),
      // Validation Babelio au fil de l'eau (Issue #352) : livre en cours de
      // validation, boucle en cours, et statuts transitoires (blocked_403 /
      // error, jamais enregistrés) à réafficher après chaque rechargement
      validatingBookKey: null,
      autoValidating: false,
      transientStatuses: new Map(),
      // Protection contre le traitement automatique en boucle
      alreadyProcessedBooks: new Set(),

      // ========== DONNÉES POUR TÂCHE 3: MODAUX ==========

      // Modal de validation pour livres suggested
      showValidationModal: false,
      currentBookToValidate: null,
      validationForm: {
        author: '',
        title: '',
        publisher: ''
      },
      // Issue #159: URL Babelio pour auto-remplissage dans modal validation
      validationBabelioUrl: '',
      // Extraction refusée en 403 : ouvre le panneau cookie de la modale
      validationUrlBlocked: false,
      validationExtractingFromUrl: false,
      validationUrlError: null,

      // Modal d'ajout manuel pour livres not_found
      showManualAddModal: false,
      currentBookToAdd: null,
      manualBookForm: {
        author: '',
        title: '',
        publisher: ''
      },
      // Issue #159: URL Babelio pour auto-remplissage dans modal ajout manuel
      manualBabelioUrl: '',
      manualUrlBlocked: false,
      manualExtractingFromUrl: false,
      manualUrlError: null,

      // Modal de confirmation de suppression (Issue #303)
      showDeleteConfirmModal: false,
      bookToDelete: null,
      deleteError: null,

      // Contrôle d'affichage de la colonne YAML
      showYamlColumn: false,

  // Contrôle d'affichage des détails de l'épisode
  showEpisodeDetails: false,
  // Full episode details fetched on demand (may include description)
  selectedEpisodeFull: null,
  // Prevent re-entrant navigation while changing episode
  navLock: false,
  // Issue #85: Prevent double loadBooksForEpisode during refreshEpisodeCache
  isRefreshing: false,
  // Issue #160: Global lock to prevent race conditions during episode changes
  changeEpisodeLock: false,

  // Statut Babelio côté serveur (GET /api/babelio/status) : seule source de
  // l'état du cookie, le navigateur n'en garde aucun.
  babelioStatus: null,
  // État du cookie Babelio émis par BabelioCookiePanel : 'missing' | 'expired' | 'active'
  babelioCookieState: 'missing',
  validatingWithBabelio: false,
  // Pause de validation (Issue #352) : cookie expiré pendant « Valider avec
  // Babelio ». La boucle attend resumeBabelioValidation(true|false).
  babelioValidationPaused: false,
  // Temps restant du cookie émis par BabelioCookiePanel (« ~3 min », « < 1 min »)
  babelioCookieRemaining: null,
  // Avancement de « Valider avec Babelio » : null ou { index, total, titre }
  babelioValidationProgress: null,
  // Issue #251: feedback de blocage 403, confirmation de sauvegarde, expiration
  babelioBlocked: false,
  // Dernier essai TCP avant validation : Babelio injoignable (ban IP)
  babelioProbeUnreachable: false,
  // Issue #304: ouvre automatiquement le panneau cookie quand un blocage est détecté
  cookiePanelOpen: false,

    };
  },

  computed: {
    // Écoute des Passages de l'émission (Issue #427)
    ecoute: () => ecouteEmission.ecoute,
    // Passage de chaque ligne, calculé une fois par rendu du tableau
    passagesLignes() {
      return ecouteEmission.passagesDesLignes(this.books);
    },
    // ne change qu'en passant d'un Passage à l'autre : la lecture ne
    // redessine pas le tableau à chaque instant
    passageEnLecture: () => ecouteEmission.passageEnLecture(),
    aDesPassages: () => ecouteEmission.aDesPassages(),
    // Ban IP : essai TCP en échec, ou disjoncteur ouvert par un timeout de connexion
    babelioIpBanned() {
      return (
        this.babelioProbeUnreachable ||
        this.babelioStatus?.circuit_reason === 'connect_timeout'
      );
    },

    // 403 « Vérification de sécurité » : cookie copié sans être connecté au compte
    babelioCaptcha() {
      return this.babelioStatus?.circuit_reason === 'captcha';
    },

    // Sans cookie actif, toute requête Babelio échoue en 403 (voire expose au ban IP) :
    // on ne lance ni validation ni relance, qui viderait le cache pour rien
    babelioCookieUsable() {
      return this.babelioCookieState === 'active';
    },
    babelioCookieMissingHint() {
      return 'Collez d\'abord un cookie Babelio frais (ci-dessous)';
    },

    babelioValidationLabel() {
      const progress = this.babelioValidationProgress;
      if (!this.validatingWithBabelio) return '🔍 Valider avec Babelio';
      if (!progress) return '⏳ Validation…';
      if (this.babelioValidationPaused) {
        return `⏸ En pause — cookie expiré (${progress.index}/${progress.total})`;
      }
      const cookie = this.babelioCookieRemaining ? ` · cookie ${this.babelioCookieRemaining}` : '';
      return `⏳ Validation ${progress.index}/${progress.total} — ${progress.titre}${cookie}`;
    },
    booksNeedValidation() {
      return (this.books || []).some(needsBabelioValidation);
    },
    selectedEpisode() {
      if (!this.selectedEpisodeId) return null;
      return this.episodesWithReviews.find(ep => String(ep.id) === String(this.selectedEpisodeId));
    },


    // Display helpers for episode title/description to match backend fields
    episodeDisplayTitle() {
      const epFull = this.selectedEpisodeFull;
      const ep = epFull || this.selectedEpisode;
      if (!ep) return '';
      return ep.titre_corrige || ep.titre || ep.title || '';
    },

    episodeDisplayDescription() {
      const epFull = this.selectedEpisodeFull;
      const ep = epFull || this.selectedEpisode;
      if (!ep) return '';
      // prefer corrected description, then original description, then any summary field
      return ep.description || ep.description_origin || ep.resume || ep.excerpt || '';
    },

    // Navigation helpers
    currentEpisodeIndex() {
      if (!this.episodesWithReviews || !this.selectedEpisodeId) return -1;
      return this.episodesWithReviews.findIndex(ep => String(ep.id) === String(this.selectedEpisodeId));
    },

    // Note: episodes are sorted from most recent to oldest. "Previous" (left) should go to older
    // episodes (higher index). "Next" (right) goes to more recent (lower index).
    hasPreviousEpisode() {
      return this.currentEpisodeIndex >= 0 && this.currentEpisodeIndex < (this.episodesWithReviews.length - 1);
    },

    hasNextEpisode() {
      return this.currentEpisodeIndex > 0;
    },

    // Statistiques de validation des livres au programme
    programBooksValidationStats() {
      // "Au programme" = TOUS les livres (programme: true ET coup_de_coeur: true)
      const programBooks = this.books.filter(book => book.programme || book.coup_de_coeur);
      const stats = {
        traites: 0,
        suggested: 0,
        not_found: 0,
        a_valider: 0,
        total: programBooks.length
      };

      programBooks.forEach(book => {
        if (book.status === 'mongo') {
          // Livre traité (déjà en MongoDB)
          stats.traites++;
        } else if (!book.status) {
          // Pas encore vérifié sur Babelio (validation sur demande uniquement)
          stats.a_valider++;
        } else if (book.suggested_author || book.suggested_title) {
          // Livre avec suggestion Babelio (pas encore traité)
          stats.suggested++;
        } else {
          // Livre sans suggestion (not found)
          stats.not_found++;
        }
      });

      return stats;
    },

    filteredBooks() {
      let filtered = [...this.books];

      // Appliquer le filtre de recherche
      if (this.searchFilter.trim()) {
        const search = this.searchFilter.toLowerCase();
        filtered = filtered.filter(book =>
          book.auteur.toLowerCase().includes(search) ||
          book.titre.toLowerCase().includes(search) ||
          book.editeur.toLowerCase().includes(search)
        );
      }

      // Appliquer le tri par colonnes
      filtered.sort((a, b) => {
        let sortValue = 0;

        switch (this.currentSortField) {
          case 'status':
            // Prioritize programme (true) then coup_de_coeur then none
            const scoreA = (a.programme ? 2 : 0) + (a.coup_de_coeur ? 1 : 0);
            const scoreB = (b.programme ? 2 : 0) + (b.coup_de_coeur ? 1 : 0);
            sortValue = scoreA - scoreB;
            break;
          case 'emission': {
            // ordre de l'émission ; livres sans Passage à la fin, dans les deux sens
            const da = this.passageDe(a)?.debut ?? Infinity;
            const db = this.passageDe(b)?.debut ?? Infinity;
            if ((da === Infinity) !== (db === Infinity)) return da === Infinity ? 1 : -1;
            sortValue = da - db;
            break;
          }
          case 'author':
            sortValue = a.auteur.localeCompare(b.auteur, 'fr', { sensitivity: 'base' });
            break;
          case 'title':
            sortValue = a.titre.localeCompare(b.titre, 'fr', { sensitivity: 'base' });
            break;
          case 'publisher':
            const publisherA = a.editeur || '';
            const publisherB = b.editeur || '';
            sortValue = publisherA.localeCompare(publisherB, 'fr', { sensitivity: 'base' });
            break;
          default:
            sortValue = a.auteur.localeCompare(b.auteur, 'fr', { sensitivity: 'base' });
        }

        return this.sortAscending ? sortValue : -sortValue;
      });

      return filtered;
    }
  },

  watch: {
    // Passages et Segments de l'émission choisie (Issue #427)
    selectedEpisodeId: {
      immediate: true,
      handler(id) {
        ecouteEmission.chargerEpisode(id ? String(id) : null);
      },
    },
    // une validation recharge les livres : un titre validé retrouve son Passage
    books() {
      ecouteEmission.rafraichir();
    },
    // dès que les Passages sont là, le tableau suit l'ordre de l'émission
    aDesPassages(pret) {
      if (pret) {
        this.currentSortField = 'emission';
        this.sortAscending = true;
      } else if (this.currentSortField === 'emission') {
        this.currentSortField = 'author';
      }
    },
    // Issue #159: Auto-déclenchement extraction URL Babelio (modal validation)
    validationBabelioUrl: debounce(function(newUrl) {
      if (newUrl && this.isValidBabelioUrl(newUrl)) {
        this.extractFromBabelioUrl('validation');
      }
    }, 500),

    // Issue #159: Auto-déclenchement extraction URL Babelio (modal ajout manuel)
    manualBabelioUrl: debounce(function(newUrl) {
      if (newUrl && this.isValidBabelioUrl(newUrl)) {
        this.extractFromBabelioUrl('manual');
      }
    }, 500),

    // Pause de validation : reprendre dès que le cookie redevient actif (Issue #352)
    babelioCookieState(state) {
      if (this.babelioValidationPaused && state === 'active') {
        this.resumeBabelioValidation(true);
      }
    },

    // Issue #304: ouvrir automatiquement le panneau cookie quand un blocage est détecté
    // Un ban IP ne se règle pas avec un cookie : le panneau reste fermé.
    async babelioBlocked(isBlocked) {
      if (!isBlocked || this.babelioIpBanned) return;
      this.cookiePanelOpen = true;
      // Le motif du disjoncteur (403 ou ban IP) est lu sur le serveur
      await this.loadBabelioStatus();
      if (this.babelioIpBanned) {
        this.cookiePanelOpen = false;
      }
    },
  },

  async mounted() {
    // Lire l'état du cookie côté serveur, sans jamais le réécrire : renvoyer le
    // cookie du navigateur (souvent périmé) refermait le circuit breaker et
    // provoquait un 403 Babelio, que Babelio transforme en ban IP.
    this.loadBabelioStatus();

    await this.loadEpisodesWithReviews();

    // Issue #96: Support pour lien direct vers un épisode via ?episode=<id>
    const episodeIdFromUrl = this.$route?.query?.episode;
    if (episodeIdFromUrl && this.episodesWithReviews) {
      const episodeExists = this.episodesWithReviews.find(ep => ep.id === episodeIdFromUrl);
      if (episodeExists) {
        this.selectedEpisodeId = episodeIdFromUrl;
        await this.onEpisodeChange();
      }
    }

    // Issue #185: Auto-sélection par priorité de pastille (🔴 > ⚪ > 🟢)
    if (!this.selectedEpisodeId && this.episodesWithReviews?.length > 0) {
      const selected = selectEpisodeByBadgePriority(this.episodesWithReviews);
      if (selected) {
        this.selectedEpisodeId = selected.id;
        await this.onEpisodeChange();
      }
    }

    // Keyboard navigation for episode select (left / right)
    // prevent default browser navigation when using arrows and avoid races
    this._onKeydown = async (e) => {
      // Désactiver navigation si un modal est ouvert
      if (this.showValidationModal || this.showManualAddModal) return;

      if (!this.selectedEpisodeId) return;
      if (e.key === 'ArrowLeft') {
        // prevent the native select from changing the option and creating a race
        e.preventDefault();
        await this.selectPreviousEpisode();
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        await this.selectNextEpisode();
      }
    };
    // Use capture phase so we receive the keydown before the native <select> handler
    window.addEventListener('keydown', this._onKeydown, true);
  },

  beforeUnmount() {
    if (this._onKeydown) window.removeEventListener('keydown', this._onKeydown, true);
    // Arrêter la validation Babelio en cours (en pause ou non) sans rien
    // envoyer ni interroger Babelio pour une page quittée (Issue #352)
    this._leftPage = true;
    this.stopBabelioValidation();
    ecouteEmission.quitter();
  },

  methods: {
    // Écoute des Passages (Issue #427)
    passageDe(book) {
      return this.passagesLignes.get(ecouteEmission.cleDe(book)) || null;
    },
    enLecture(book) {
      const p = this.passageDe(book);
      return !!p && this.passageEnLecture === p.id;
    },
    fmtPassage,
    ligneActive(book) {
      return ecouteEmission.ecoute.ligne === ecouteEmission.cleDe(book);
    },
    ecouterLigne(book) {
      ecouteEmission.ecouterLigne(book);
      this.$nextTick(() => this.$refs.sectionEcoute?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    },
    // ========== MÉTHODES POUR TÂCHE 4: COMMUNICATION BIBLIOVALIADATIONCELL ==========

    /**
     * Génère une clé unique pour identifier un livre
     */
    getBookKey(book) {
      return `${book.episode_oid}-${book.auteur}-${book.titre}`;
    },

    /**
     * Retourne l'auteur à afficher selon le statut du livre
     * Pour les livres mongo : utilise suggested_author si disponible
     */
    getDisplayedAuthor(book) {
      if (book.status === 'mongo') {
        return book.suggested_author || book.auteur;
      }
      return book.auteur;
    },

    /**
     * Retourne le titre à afficher selon le statut du livre
     * Pour les livres mongo : utilise suggested_title si disponible
     */
    getDisplayedTitle(book) {
      if (book.status === 'mongo') {
        return book.suggested_title || book.titre;
      }
      return book.titre;
    },

    /**
     * Retourne l'éditeur à afficher selon le statut du livre
     * Pour les livres mongo : utilise babelio_publisher si disponible (enrichissement Issue #85)
     */
    getDisplayedPublisher(book) {
      if (book.status === 'mongo') {
        return book.babelio_publisher || book.editeur;
      }
      return book.editeur;
    },

    /**
     * Récupère le statut de validation pour un livre
     */
    getValidationStatus(book) {
      return this.validationStatuses.get(this.getBookKey(book)) || null;
    },

    /**
     * Toggle l'affichage de la colonne YAML
     */
    toggleYamlColumn() {
      this.showYamlColumn = !this.showYamlColumn;
    },

    /**
     * Handler appelé par BiblioValidationCell quand le statut change
     */
    handleValidationStatusChange(eventData) {
      const { bookKey, status, suggestion, validationResult } = eventData;
      if (validationResult) this.validationResults.set(bookKey, validationResult);

      // Pendant la boucle de « Valider avec Babelio » (Issue #352), la ligne
      // reflète un résultat pas encore enregistré (pas de cache_id) : ni
      // persistance unitaire ni traitement automatique, l'envoi groupé de fin
      // s'en charge.
      if (this.autoValidating) {
        this.validationStatuses.set(bookKey, status);
        if (suggestion) this.validationSuggestions.set(bookKey, suggestion);
        return;
      }

      // Issue #304: un retry réussi après un blocage 403 (ou une erreur
      // technique) doit être persisté pour CE livre uniquement, sinon le
      // livre resterait indéfiniment non traité en base malgré le retry.
      const previousStatus = this.validationStatuses.get(bookKey);
      const wasStuck = previousStatus === 'blocked_403' || previousStatus === 'error';
      const isNowStable = ['verified', 'corrected', 'not_found'].includes(status);

      // Stocker le statut de validation
      this.validationStatuses.set(bookKey, status);

      // Stocker les suggestions si disponibles
      if (suggestion) {
        this.validationSuggestions.set(bookKey, suggestion);
      }

      let persisted = false;
      if (wasStuck && isNowStable) {
        const book = this.books.find(b => this.getBookKey(b) === bookKey);
        if (book) {
          persisted = true;
          this.persistSingleBookValidation(book, validationResult, status);
        }
      }

      // Traitement automatique pour les livres verified (sauf si on vient de
      // l'enregistrer : le backend a déjà créé le livre en base)
      if (status === 'verified' && !persisted) {
        this.triggerAutoProcessIfPossible(bookKey);
      }
    },

    /**
     * Déclenche le traitement automatique si possible pour un livre verified
     */
    async triggerAutoProcessIfPossible(bookKey) {
      // Vérifier si le livre a déjà été traité pour éviter la boucle infinie
      if (this.alreadyProcessedBooks.has(bookKey)) {
        return;
      }

      // Marquer ce livre comme étant en cours de traitement
      this.alreadyProcessedBooks.add(bookKey);

      // Trouver le livre correspondant à la clé
      const book = this.books.find(b => this.getBookKey(b) === bookKey);
      if (book) {
        try {
          // Attendre un peu pour laisser l'UI se mettre à jour
          await this.$nextTick();
          // Déclencher le traitement automatique
          await this.autoProcessVerified(book);
        } catch (error) {
          console.error('Erreur lors du traitement automatique:', error);
          // En cas d'erreur, retirer le livre du Set pour permettre une nouvelle tentative
          this.alreadyProcessedBooks.delete(bookKey);
        }
      }
    },

    /**
     * Persiste le résultat de validation d'un seul livre (Issue #304).
     *
     * Utilisé quand un retry ciblé (depuis BiblioValidationCell) sort un
     * livre d'un état bloqué (403) ou en erreur — contrairement à
     * autoValidateAndSendResults() qui traite tout l'épisode, cette méthode
     * ne persiste que ce livre précis, sans toucher aux autres.
     */
    async persistSingleBookValidation(book, validationResult, status) {
      try {
        let backendStatus = status;
        if (backendStatus === 'corrected') {
          backendStatus = 'suggestion';
        }

        const bookForBackend = buildBookDataForBackend(book, validationResult, backendStatus);

        const selectedEpisode = this.episodesWithReviews?.find(
          ep => String(ep.id) === String(this.selectedEpisodeId)
        );
        const avis_critique_id = selectedEpisode?.avis_critique_id;

        await livresAuteursService.setValidationResults({
          episode_oid: this.selectedEpisodeId,
          avis_critique_id: avis_critique_id,
          books: [bookForBackend]
        });
      } catch (error) {
        console.error('Erreur lors de la persistance du retry pour ce livre:', error);
      }
    },

    /**
     * Traite automatiquement un livre vérifié
     */
    async autoProcessVerified(book) {
      try {
        // Un livre du résumé absent du cache n'a pas de cache_id : sans id,
        // l'endpoint traiterait « tous les livres verified » et pas celui-ci.
        // On l'enregistre (entrée de cache + livre en base) à la place.
        if (!book.cache_id) {
          await this.persistVerifiedBookWithoutCache(book);
          return;
        }
        // Issue #282: cibler ce livre précis via son cache_id (au lieu de
        // traiter tous les livres verified en masse à chaque clic)
        const result = await livresAuteursService.autoProcessVerifiedBooks(book.cache_id);

        // Issue #282: le backend retourne processed_count (jamais `success`,
        // qui était systématiquement undefined) — le rechargement après
        // traitement ne se déclenchait donc jamais.
        if (result.processed_count > 0) {
          // Actualiser les données après traitement
          await this.loadBooksForEpisode();
          await this.refreshEpisodeBadges();
        }
      } catch (error) {
        console.error('Erreur lors du traitement automatique:', error);
      }
    },

    /**
     * Enregistre un livre vérifié qui n'a pas d'entrée de cache : le backend
     * crée l'entrée et, pour un livre verified, l'auteur et le livre en base.
     */
    async persistVerifiedBookWithoutCache(book) {
      const validationResult =
        this.validationResults.get(this.getBookKey(book)) || {};
      const selectedEpisode = this.episodesWithReviews?.find(
        ep => String(ep.id) === String(this.selectedEpisodeId)
      );
      await livresAuteursService.setValidationResults({
        episode_oid: this.selectedEpisodeId,
        avis_critique_id: selectedEpisode?.avis_critique_id,
        books: [buildBookDataForBackend(book, validationResult, 'verified')]
      });
      await this.loadBooksForEpisode();
      await this.refreshEpisodeBadges();
    },

    // ========== MÉTHODES EXISTANTES ==========

    /**
     * Charge la liste des épisodes avec avis critiques
     */
    async loadEpisodesWithReviews() {
      try {
        this.episodesLoading = true;
        this.episodesError = null;
        this.episodesWithReviews = await livresAuteursService.getEpisodesWithReviews();
      } catch (error) {
        this.episodesError = error.message;
        console.error('Erreur lors du chargement des épisodes:', error);
      } finally {
        this.episodesLoading = false;
      }
    },

    /**
     * Relit la liste des épisodes pour que leur pastille suive un traitement
     * (Issue #449), sans masquer le sélecteur pendant la requête. En cas
     * d'erreur, la liste affichée reste celle d'avant.
     */
    async refreshEpisodeBadges() {
      try {
        this.episodesWithReviews = await livresAuteursService.getEpisodesWithReviews();
      } catch (error) {
        console.error('Erreur lors de la mise à jour des pastilles des épisodes:', error);
      }
    },

    renderStatusIcon(book) {
      // Return a small icon for programme or coup_de_coeur
      if (book.programme) return '🎯';
      if (book.coup_de_coeur) return '💖';
      return '';
    },

    /**
     * Charge les livres pour un épisode sélectionné
     */
    async loadBooksForEpisode() {
      if (!this.selectedEpisodeId) {
        this.books = [];
        return;
      }

      try {
        this.loading = true;
        this.error = null;

        // Récupérer SEULEMENT les livres de cet épisode (cache ou extraction)
        this.books = await livresAuteursService.getLivresAuteurs({ episode_oid: this.selectedEpisodeId });
        this.applyTransientStatuses();

        // Pas de validation Babelio automatique : elle se lance avec le bouton
        // « Valider avec Babelio » (validateWithBabelio).

        // Auto-processing automatique des livres verified en arrière-plan (non-bloquant)
        Promise.resolve().then(async () => {
          try {
            await livresAuteursService.autoProcessVerifiedBooks();
          } catch (error) {
            console.warn('Auto-processing failed in background:', error.message);
          }
        });
      } catch (error) {
        this.error = error.message;
        console.error('Erreur lors du chargement des livres/auteurs:', error);
      } finally {
        this.loading = false;
      }
    },

    /**
     * Suggestion enregistrée en cache pour un livre au statut « suggested ».
     */
    getStoredSuggestion(book) {
      if (!book.suggested_author && !book.suggested_title) return null;
      return {
        author: book.suggested_author || book.auteur,
        title: book.suggested_title || book.titre,
      };
    },

    /**
     * Valide avec Babelio les livres pas encore validés, puis recharge les statuts.
     * Seul point d'entrée de la validation Babelio sur cette page (geste explicite).
     */
    async validateWithBabelio() {
      if (!this.selectedEpisodeId || this.validatingWithBabelio || !this.babelioCookieUsable) return;
      this.validatingWithBabelio = true;
      this.clearTransientStatuses();
      try {
        // Essai TCP d'une seconde (sans HTTP) : si l'IP est bannie, arrêter
        // tout de suite plutôt qu'attendre le timeout de la première requête
        if (!(await this.probeBabelio())) {
          this.babelioProbeUnreachable = true;
          this.babelioBlocked = true;
          return;
        }
        this.babelioProbeUnreachable = false;
        // Une seule passe livre par livre : verify_book y fournit aussi l'URL
        // et l'éditeur Babelio (Issue #352, plus de phase d'enrichissement)
        await this.autoValidateAndSendResults();
        if (this._leftPage) return;
        // Recharger les livres depuis le cache avec les vrais statuts
        this.books = await livresAuteursService.getLivresAuteurs({ episode_oid: this.selectedEpisodeId });
        this.applyTransientStatuses();
        // Les lignes ont déjà leur statut : la cellule ne réémet rien au
        // rechargement, le traitement automatique des livres vérifiés (qui
        // ont maintenant un cache_id) part donc d'ici.
        for (const book of this.books) {
          if (book.status === 'verified') this.triggerAutoProcessIfPossible(this.getBookKey(book));
        }
        // Le backend a pu passer tous les livres en base sans aucune modale :
        // la pastille de l'épisode doit suivre (Issue #449)
        await this.refreshEpisodeBadges();
      } catch (error) {
        this.error = error.message;
        console.error('Erreur lors de la validation Babelio:', error);
      } finally {
        this.babelioValidationProgress = null;
        this.validatingWithBabelio = false;
      }
    },

    /**
     * Gère le changement d'épisode sélectionné
     */
    async onEpisodeChange() {
      // Issue #85: Ignorer l'événement si on est en train de rafraîchir le cache
      // pour éviter un double appel à loadBooksForEpisode()
      if (this.isRefreshing) {
        return;
      }

      // Issue #160: Protection contre les race conditions
      // Si un changement d'épisode est déjà en cours, ignorer ce nouvel appel
      if (this.changeEpisodeLock) {
        console.warn('[Issue #160] Changement d\'épisode déjà en cours, appel ignoré pour éviter une race condition');
        return;
      }

      try {
        // Verrouiller pour empêcher les changements concurrents
        this.changeEpisodeLock = true;

        // Les statuts transitoires appartiennent à l'épisode précédent
        this.transientStatuses.clear();

        // Réinitialiser les filtres
        this.searchFilter = '';
        this.sortOrder = 'rating_desc';

        // Reset any previously fetched full episode
        this.selectedEpisodeFull = null;

        // Issue #156: Inverser l'ordre pour afficher d'abord titre/description/lien
        // AVANT de charger les livres (opération lente)

        // 1. D'ABORD: Récupérer les détails complets de l'épisode (description, corrections)
        try {
          const ep = await episodeService.getEpisodeById(this.selectedEpisodeId);
          this.selectedEpisodeFull = ep || null;
        } catch (err) {
          // Ne pas bloquer l'UI si l'endpoint n'est pas disponible
          console.warn('Impossible de récupérer les détails complets de l\'épisode:', err.message || err);
        }

        // 2. ENSUITE: Fetch automatiquement l'URL de la page RadioFrance si elle n'existe pas encore
        // Issue #89: Cela permet d'afficher rapidement le lien avant le chargement des livres
        if (this.selectedEpisodeFull && !this.selectedEpisodeFull.episode_page_url) {
          try {
            const result = await episodeService.fetchEpisodePageUrl(this.selectedEpisodeId);
            if (result.success && result.episode_page_url) {
              // Mettre à jour l'épisode avec l'URL récupérée
              this.selectedEpisodeFull.episode_page_url = result.episode_page_url;
            }
          } catch (err) {
            // Ne pas bloquer l'UI si le fetch échoue (épisode non trouvé sur RadioFrance, etc.)
            console.warn('Impossible de récupérer l\'URL de la page RadioFrance:', err.message || err);
          }
        }

        // 3. ENFIN: Charger les livres pour le nouvel épisode (opération lente)
        await this.loadBooksForEpisode();
      } finally {
        // Issue #160: Toujours déverrouiller, même en cas d'erreur
        this.changeEpisodeLock = false;
      }
    },

    async selectPreviousEpisode() {
      if (this.navLock || this.validatingWithBabelio) return;
      // Move to older episode (to the right on timeline) => index + 1
      const idx = this.currentEpisodeIndex;
      if (idx >= 0 && idx < this.episodesWithReviews.length - 1) {
        this.navLock = true;
        try {
          const prev = this.episodesWithReviews[idx + 1];
          this.selectedEpisodeId = prev.id;
          // trigger change flow
          await this.onEpisodeChange();
        } finally {
          this.navLock = false;
        }
      }
    },

    async selectNextEpisode() {
      if (this.navLock || this.validatingWithBabelio) return;
      // Move to more recent episode (to the left on timeline) => index - 1
      const idx = this.currentEpisodeIndex;
      if (idx > 0) {
        this.navLock = true;
        try {
          const next = this.episodesWithReviews[idx - 1];
          this.selectedEpisodeId = next.id;
          // trigger change flow
          await this.onEpisodeChange();
        } finally {
          this.navLock = false;
        }
      }
    },

    /**
     * Rafraîchit le cache pour l'épisode sélectionné
     */
    async refreshEpisodeCache() {
      // Sans cookie utilisable, vider le cache effacerait les statuts sans pouvoir revalider
      if (!this.selectedEpisodeId || !this.babelioCookieUsable) return;

      try {
        // Issue #85: Bloquer onEpisodeChange pendant le refresh pour éviter double appel
        this.isRefreshing = true;

        await livresAuteursService.deleteCacheByEpisode(this.selectedEpisodeId);

        // Recharger les données après suppression du cache, puis revalider :
        // le bouton 🔄 « Relancer la validation Biblio » est un geste explicite
        await this.loadBooksForEpisode();
        if (this.booksNeedValidation) {
          await this.validateWithBabelio();
        }
      } catch (error) {
        console.error('Erreur lors de la suppression du cache:', error);
        this.error = 'Erreur lors du rafraîchissement du cache';
      } finally {
        // Issue #85: Débloquer onEpisodeChange après le refresh
        this.isRefreshing = false;
      }
    },

    /**
     * Centre la liste déroulante sur l'épisode sélectionné quand on l'ouvre
     * Issue #164: Améliorer UX en centrant sur l'épisode actuel
     */
    scrollToSelectedEpisode() {
      if (!this.selectedEpisodeId || !this.$refs.episodeSelect) return;

      this.$nextTick(() => {
        const selectElement = this.$refs.episodeSelect;
        const selectedOption = selectElement.querySelector(`option[value="${this.selectedEpisodeId}"]`);

        if (selectedOption) {
          // Calculer l'index de l'option sélectionnée (en comptant l'option par défaut)
          const selectedIndex = Array.from(selectElement.options).indexOf(selectedOption);

          // Définir selectedIndex pour que le navigateur scroll automatiquement
          selectElement.selectedIndex = selectedIndex;
        }
      });
    },

    /**
     * Formate l'affichage d'un épisode dans la liste
     * Issue #164: Utilise des pastilles de couleur pour les statuts
     */
    formatEpisodeOption(episode) {
      const date = new Date(episode.date).toLocaleDateString('fr-FR');
      const title = episode.titre_corrige || episode.titre;

      // 🔴 Pastille rouge pour les épisodes avec livres incomplets (livres à valider)
      if (episode.has_incomplete_books === true) {
        return `🔴 ${date} - ${title}`;
      }

      // 🟢 Pastille verte pour les épisodes déjà traités (tous validés)
      // ⚪ Pastille grise pour les épisodes non traités
      const prefix = episode.has_cached_books ? '🟢 ' : '⚪ ';
      return `${prefix}${date} - ${title}`;
    },

    /**
     * Retourne la classe CSS pour identifier les épisodes incomplets (livres non validés)
     */
    getEpisodeClass(episode) {
      // Épisodes avec livres non validés → couleur orange
      if (episode.has_incomplete_books === true) {
        return 'episode-incomplete';
      }
      return '';
    },

    setSortOrder(field) {
      if (this.currentSortField === field) {
        this.sortAscending = !this.sortAscending;
      } else {
        this.currentSortField = field;
        this.sortAscending = true;
      }
    },

    getSortClass(field) {
      if (this.currentSortField !== field) {
        return '';
      }
      return this.sortAscending ? 'sort-asc' : 'sort-desc';
    },

    /**
     * Capture les appels API pour génération de fixtures YAML
     */
    async captureFixtures(book) {

      // Démarrer la capture
      fixtureCaptureService.startCapture();

      try {
        // Rejouer la validation BiblioService avec capture activée
        await BiblioValidationService.validateBiblio(
          book.auteur,
          book.titre,
          book.editeur || '',
          this.selectedEpisodeId
        );

      } catch (error) {
        console.error('❌ Error during BiblioValidation:', error);
      } finally {
        // Envoyer les appels capturés au backend
        await fixtureCaptureService.stopCaptureAndSend();
      }
    },

    // ========== NOUVELLES MÉTHODES POUR TÂCHE 2: BOUTONS PAR LIGNE ==========

    /**
     * Ouvre le modal de validation pour une suggestion (validation_status: 'suggested')
     */
    validateSuggestion(book) {
      this.currentBookToValidate = book;

      // Pré-remplir le formulaire avec les suggestions (modifiables par l'utilisateur)
      const suggestion = this.validationSuggestions.get(this.getBookKey(book));

      // Issue #88: Utiliser suggestion en PRIORITÉ (même source que l'affichage "Suggestions Babelio")
      // puis book.suggested_* (enrichissement backend), puis fallback sur données originales
      this.validationForm = {
        author: suggestion?.author || book.suggested_author || book.auteur,
        title: suggestion?.title || book.suggested_title || book.titre,
        publisher: book.editeur || ''
      };

      // Issue #339: une suggestion n'a pas d'éditeur Babelio (scrapé seulement à
      // confiance >= 0.90). Pré-remplir l'URL déclenche extract-from-url (watcher),
      // qui remplit titre/auteur/éditeur depuis la page Babelio, déjà en cache disque.
      this.validationBabelioUrl = book.babelio_url || '';

      this.showValidationModal = true;
    },

    /**
     * Ouvre le modal d'ajout manuel pour un livre non trouvé (validation_status: 'not_found')
     */
    addManualBook(book) {
      this.currentBookToAdd = book;
      // Pré-remplir le formulaire avec les données existantes
      this.manualBookForm = {
        author: book.auteur,
        title: book.titre,
        publisher: book.editeur || ''
      };
      this.showManualAddModal = true;
    },

    // ========== NOUVELLES MÉTHODES POUR LES MODAUX ==========

    /**
     * Confirme la validation d'une suggestion
     */
    async confirmValidation() {
      try {
        const book = this.currentBookToValidate;

        // Récupérer les données de suggestion stockées
        const bookKey = this.getBookKey(book);
        const suggestion = this.validationSuggestions.get(bookKey);

        // Récupérer l'avis_critique_id depuis l'épisode sélectionné
  const selectedEpisode = this.episodesWithReviews?.find(ep => String(ep.id) === String(this.selectedEpisodeId));

        const validationData = {
          cache_id: book.cache_id, // Utiliser le cache_id du livre
          // livre tel qu'il est dans le résumé : titre de l'entrée de cache créée s'il n'en a pas (Issue #451)
          titre_resume: book.titre,
          auteur_resume: book.auteur,
          programme: book.programme,
          episode_oid: this.selectedEpisodeId,
          avis_critique_id: selectedEpisode?.avis_critique_id,
          // Issue #159: Utiliser les données validées par l'utilisateur au lieu des données d'origine
          auteur: this.validationForm.author,
          titre: this.validationForm.title,
          editeur: this.validationForm.publisher,
          user_validated_author: this.validationForm.author,
          user_validated_title: this.validationForm.title,
          user_validated_publisher: this.validationForm.publisher
        };

        // Issue #85/#339: URL Babelio (collée dans la modale ou issue de la suggestion)
        this.addBabelioFields(validationData, book, this.validationBabelioUrl);

        await livresAuteursService.validateSuggestion(validationData);

        // Fermer le modal et recharger les données
        this.closeValidationModal();
        await this.loadBooksForEpisode();
        // Relire les épisodes pour mettre à jour leur pastille (has_incomplete_books)
        await this.refreshEpisodeBadges();
      } catch (error) {
        console.error('❌ Erreur lors de la validation:', error);
        console.error('❌ Réponse du serveur:', error.response?.data);
        console.error('❌ Status:', error.response?.status);

        // Afficher un message user-friendly
        if (error.response?.status === 422) {
          alert(`Erreur de validation: ${error.response.data.detail || 'Données invalides'}`);
        }
      }
    },

    /**
     * Soumet l'ajout manuel d'un livre (unifié avec validateSuggestion)
     */
    async submitManualAdd() {
      try {
        const book = this.currentBookToAdd;

        // Utiliser directement validateSuggestion pour l'ajout manuel
        // Récupérer l'avis_critique_id depuis l'épisode sélectionné
  const selectedEpisode = this.episodesWithReviews?.find(ep => String(ep.id) === String(this.selectedEpisodeId));

        const validationData = {
          cache_id: book.cache_id,
          titre_resume: book.titre,
          auteur_resume: book.auteur,
          programme: book.programme,
          episode_oid: this.selectedEpisodeId,
          avis_critique_id: selectedEpisode?.avis_critique_id,
          // Issue #159: Utiliser les données saisies par l'utilisateur au lieu des données d'origine
          auteur: this.manualBookForm.author,
          titre: this.manualBookForm.title,
          editeur: this.manualBookForm.publisher || 'Éditeur inconnu',
          user_validated_author: this.manualBookForm.author,
          user_validated_title: this.manualBookForm.title,
          user_validated_publisher: this.manualBookForm.publisher || 'Éditeur inconnu',
          // Champs suggested pour l'affichage (corrections de l'utilisateur)
          suggested_author: this.manualBookForm.author,
          suggested_title: this.manualBookForm.title
        };

        // Issue #85/#339: URL Babelio (collée dans la modale ou issue de l'enrichissement)
        this.addBabelioFields(validationData, book, this.manualBabelioUrl);

        // Un seul appel unifié pour créer le livre ET mettre à jour le cache
        await livresAuteursService.validateSuggestion(validationData);

        // Fermer le modal et recharger les données
        this.closeManualAddModal();
        await this.loadBooksForEpisode();
        // Relire les épisodes pour mettre à jour leur pastille (has_incomplete_books)
        await this.refreshEpisodeBadges();
      } catch (error) {
        console.error('Erreur lors de l\'ajout manuel:', error);
      }
    },

    /**
     * Ajoute babelio_url / babelio_publisher aux données envoyées à validate-suggestion
     * (Issue #339). Le champ URL de la modale est la seule source : il est pré-rempli avec
     * l'URL de la suggestion, et l'utilisateur le vide pour l'écarter (Issue #447). Si l'URL
     * désigne un autre livre que la suggestion, l'éditeur Babelio de la suggestion ne
     * s'applique plus (l'éditeur extrait est déjà dans le formulaire).
     */
    addBabelioFields(validationData, book, fieldUrl) {
      const babelioUrl = this.isValidBabelioUrl(fieldUrl) ? fieldUrl.trim() : null;
      if (babelioUrl) {
        validationData.babelio_url = babelioUrl;
      }
      if (book.babelio_publisher && babelioUrl === book.babelio_url) {
        validationData.babelio_publisher = book.babelio_publisher;
      }
    },

    // ========== MÉTHODES POUR ISSUE #159: URL BABELIO AUTO-FILL ==========

    /**
     * Valide si une URL est une URL Babelio valide
     */
    isValidBabelioUrl(url) {
      return url && url.includes('babelio.com');
    },

    /**
     * Extrait les informations depuis une URL Babelio
     * @param {string} modalType - 'validation' ou 'manual'
     */
    async extractFromBabelioUrl(modalType) {
      const isValidation = modalType === 'validation';
      const url = isValidation ? this.validationBabelioUrl : this.manualBabelioUrl;

      // Validation de l'URL
      if (!this.isValidBabelioUrl(url)) {
        const error = 'URL Babelio invalide';
        if (isValidation) {
          this.validationUrlError = error;
        } else {
          this.manualUrlError = error;
        }
        return;
      }

      // Réinitialiser les erreurs
      if (isValidation) {
        this.validationUrlError = null;
        this.validationUrlBlocked = false;
        this.validationExtractingFromUrl = true;
      } else {
        this.manualUrlError = null;
        this.manualUrlBlocked = false;
        this.manualExtractingFromUrl = true;
      }

      try {
        // Appeler l'API backend pour extraire les données (Issue #159)
        // Le cookie Babelio est celui du serveur, jamais celui du navigateur
        const response = await axios.post('/api/babelio/extract-from-url', {
          babelio_url: url.trim(),
        });

        if (response.data.status === 'success' && response.data.data) {
          const data = response.data.data;

          // Remplir automatiquement les champs avec les données extraites
          const form = isValidation ? this.validationForm : this.manualBookForm;

          // Remplir le titre (priorité: titre extrait)
          if (data.titre) {
            form.title = data.titre;
          }

          // Remplir l'auteur (priorité: auteur extrait)
          if (data.auteur) {
            form.author = data.auteur;
          }

          // Remplir l'éditeur (priorité: éditeur extrait)
          if (data.editeur) {
            form.publisher = data.editeur;
          }

        } else {
          const error = response.data.message || 'Erreur lors de l\'extraction';
          if (isValidation) {
            this.validationUrlError = error;
          } else {
            this.manualUrlError = error;
          }
        }
      } catch (error) {
        const errorMsg = error.response?.data?.message || error.message || 'Erreur lors de l\'extraction';
        // Babelio bloqué (cookie périmé, 403, circuit ouvert) : ouvrir le panneau cookie
        if (error.response?.status === 403) {
          this.babelioBlocked = true;
          if (isValidation) {
            this.validationUrlBlocked = true;
          } else {
            this.manualUrlBlocked = true;
          }
        }
        if (isValidation) {
          this.validationUrlError = errorMsg;
        } else {
          this.manualUrlError = errorMsg;
        }
        console.error('Erreur extraction URL Babelio:', error);
      } finally {
        // Arrêter l'indicateur de chargement
        if (isValidation) {
          this.validationExtractingFromUrl = false;
        } else {
          this.manualExtractingFromUrl = false;
        }
      }
    },

    /**
     * Récupère les suggestions pour le livre actuellement en cours de validation
     */
    getSuggestionForCurrentBook() {
      if (!this.currentBookToValidate) return null;
      const bookKey = this.getBookKey(this.currentBookToValidate);
      return this.validationSuggestions.get(bookKey);
    },

    /**
     * Ferme le modal de validation
     */
    closeValidationModal() {
      this.showValidationModal = false;
      this.currentBookToValidate = null;
      this.validationForm = {
        author: '',
        title: '',
        publisher: ''
      };
      // Issue #159: Réinitialiser les champs URL Babelio
      this.validationBabelioUrl = '';
      this.validationUrlError = null;
      this.validationUrlBlocked = false;
      this.validationExtractingFromUrl = false;
    },

    /**
     * Ferme le modal d'ajout manuel
     */
    closeManualAddModal() {
      this.showManualAddModal = false;
      this.currentBookToAdd = null;
      this.manualBookForm = {
        author: '',
        title: '',
        publisher: ''
      };
      // Issue #159: Réinitialiser les champs URL Babelio
      this.manualBabelioUrl = '';
      this.manualUrlError = null;
      this.manualUrlBlocked = false;
      this.manualExtractingFromUrl = false;
    },

    /**
     * Défait la validation d'un livre « Traité » : le résumé retrouve sa ligne
     * d'origine et le livre repasse à traiter.
     */
    async rouvrirLivre(book) {
      if (!window.confirm(
        `Rouvrir « ${book.titre} » ? Le livre validé est détaché de l'émission et le résumé retrouve sa ligne d'origine.`
      )) return;
      this.deleteError = null;
      try {
        await livresAuteursService.rouvrirLivre(book.cache_id);
        await this.loadBooksForEpisode();
        await this.refreshEpisodeBadges();
      } catch (error) {
        this.deleteError = `Réouverture de « ${book.titre} » impossible : ${error.message}`;
      }
    },

    /**
     * Ouvre le modal de confirmation de suppression (Issue #303)
     */
    confirmDeleteCacheEntry(book) {
      this.bookToDelete = book;
      this.showDeleteConfirmModal = true;
    },

    /**
     * Ferme le modal de confirmation sans supprimer
     */
    cancelDeleteCacheEntry() {
      this.showDeleteConfirmModal = false;
      this.bookToDelete = null;
    },

    /**
     * Supprime définitivement l'entrée de cache après confirmation (Issue #303)
     */
    async deleteCacheEntry() {
      if (!this.bookToDelete) return;
      const book = this.bookToDelete;
      this.showDeleteConfirmModal = false;
      this.bookToDelete = null;
      this.deleteError = null;
      try {
        // Écarte le titre par épisode : marche aussi pour un livre tout juste
        // extrait, pas encore en cache (sans cache_id) — Issue #380
        await livresAuteursService.ecarterLivreEpisode(
          this.selectedEpisodeId, book.titre, book.auteur
        );
        await this.loadBooksForEpisode();
        await this.refreshEpisodeBadges();
      } catch (error) {
        this.deleteError = `Suppression de « ${book.titre} » impossible : ${error.message}`;
      }
    },


    // Lire l'état du cookie côté serveur, sans jamais le réécrire : renvoyer un
    // cookie du navigateur (souvent périmé) provoquait un 403 Babelio, que
    // Babelio transforme en ban IP.
    async loadBabelioStatus() {
      try {
        const response = await axios.get('/api/babelio/status');
        this.babelioStatus = response?.data || null;
      } catch {
        // Statut indisponible : le badge reste « non configuré »
      }
    },

    // Bouton Babelio d'une ligne : même essai TCP que « Valider avec Babelio »,
    // et même bandeau si l'IP est bannie (Issue #451)
    async probeBabelioForRow() {
      if (await this.probeBabelio()) {
        this.babelioProbeUnreachable = false;
        return true;
      }
      this.babelioProbeUnreachable = true;
      this.babelioBlocked = true;
      return false;
    },

    // Vrai si Babelio est joignable. Un échec de l'appel lui-même (backend
    // indisponible) ne bloque pas : la validation signalera l'erreur réelle.
    async probeBabelio() {
      try {
        const response = await axios.post('/api/babelio/probe');
        return response?.data?.reachable !== false;
      } catch {
        return true;
      }
    },

    /**
     * Cookie frais enregistré depuis le panneau d'une modale : relancer
     * l'extraction de l'URL déjà saisie, sans avoir à la recoller.
     * @param {string} modalType - 'validation' ou 'manual'
     */
    async onModalCookieSaved(modalType) {
      this.onBabelioCookieSaved();
      const url = modalType === 'validation' ? this.validationBabelioUrl : this.manualBabelioUrl;
      if (this.isValidBabelioUrl(url)) {
        await this.extractFromBabelioUrl(modalType);
      }
    },

    async onBabelioCookieSaved() {
      this.babelioBlocked = false;
      await this.loadBabelioStatus();
      // Laisser le panneau recalculer l'état du cookie, puis reprendre la
      // validation en pause si le nouveau cookie est actif (Issue #352)
      await this.$nextTick();
      if (this.babelioValidationPaused && this.babelioCookieUsable) {
        this.resumeBabelioValidation(true);
      }
    },

    /**
     * Auto-validation des livres et envoi des résultats au backend
     */
    async autoValidateAndSendResults() {
      if (!this.books || this.books.length === 0) return;

      this.autoValidating = true;
      try {
        const validatedBooks = [];

        // Valider avec BiblioValidationService les seuls livres sans statut
        // enregistré : un livre déjà en base ne repasse pas par Babelio
        const booksToValidate = this.books.filter(needsBabelioValidation);
        let index = 0;
        while (index < booksToValidate.length && !this._leftPage) {
          const book = booksToValidate[index];
          this.validatingBookKey = this.getBookKey(book);
          if (this.validatingWithBabelio) {
            this.babelioValidationProgress = {
              index: index + 1,
              total: booksToValidate.length,
              titre: book.titre,
            };
            // Cookie déjà expiré côté navigateur : pause sans rien envoyer
            if (!this.babelioCookieUsable) {
              if (await this.pauseBabelioValidation()) continue;
              break;
            }
          }
          try {
            const validationResult = await BiblioValidationService.validateBiblio(
              book.auteur,
              book.titre,
              book.editeur || '',
              this.selectedEpisodeId
            );

            // Refus du serveur pour cookie expiré (Issue #352) : ce résultat est
            // écarté, le livre sera revalidé entièrement après la pause
            if (this.validatingWithBabelio && isCookieExpiredResult(validationResult)) {
              if (await this.pauseBabelioValidation()) continue;
              break;
            }

            // Issue #251: Babelio a bloqué la requête (403) — signaler à l'utilisateur
            // qu'il doit rafraîchir son cookie, distinct d'un "not_found" légitime
            if (validationResult.status === 'blocked_403') {
              this.babelioBlocked = true;
            }

            // Convertir le résultat de validation au format backend
            let status = validationResult.status;

            // BiblioValidationService retourne 'corrected' mais backend attend 'suggestion'
            if (status === 'corrected') {
              status = 'suggestion';
            }

            // Issue #85: Utiliser buildBookDataForBackend pour construire l'objet
            // Cette fonction pure garantit que TOUS les champs sont transmis,
            // y compris babelio_url et babelio_publisher (enrichissement automatique)
            const bookForBackend = buildBookDataForBackend(book, validationResult, status);

            validatedBooks.push(bookForBackend);
            this.showLiveResult(book, status, validationResult);

          } catch (validationError) {
            console.warn(`⚠️ Erreur validation ${book.auteur}:`, validationError);
            // Issue #282: un échec technique (réseau, timeout) ne doit PAS être
            // confondu avec un vrai "not_found" (livre introuvable sur Babelio
            // après recherche aboutie) — le backend ne persiste pas d'entrée
            // cache figée pour 'error', le livre sera retenté au prochain
            // chargement de la page au lieu de rester bloqué indéfiniment.
            validatedBooks.push({
              auteur: book.auteur,
              titre: book.titre,
              editeur: book.editeur || '',
              programme: book.programme || false,
              validation_status: 'error'
            });
            this.showLiveResult(book, 'error');
          }
          index += 1;
        }
        this.validatingBookKey = null;
        // Page quittée : les résultats non envoyés sont abandonnés (Issue #352)
        if (this._leftPage) return;

        // Récupérer l'avis_critique_id depuis l'épisode sélectionné
  const selectedEpisode = this.episodesWithReviews?.find(ep => String(ep.id) === String(this.selectedEpisodeId));
        const avis_critique_id = selectedEpisode?.avis_critique_id;


        // Envoyer les résultats au backend via le service existant
        const result = await livresAuteursService.setValidationResults({
          episode_oid: this.selectedEpisodeId,
          avis_critique_id: avis_critique_id,
          books: validatedBooks
        });

      } catch (error) {
        console.error('❌ Erreur auto-validation:', error);
      } finally {
        this.validatingBookKey = null;
        this.autoValidating = false;
      }
    },

    /**
     * Affiche dans la ligne du livre le résultat de validation qui vient
     * d'arriver (Issue #352), sans attendre l'envoi groupé ni le rechargement.
     */
    showLiveResult(book, validationStatus, validationResult = null) {
      const rowStatus = toRowStatus(validationStatus);
      const suggested = validationResult?.data?.suggested;
      if (rowStatus === 'suggested' && suggested) {
        if (suggested.author) book.suggested_author = suggested.author;
        if (suggested.title) book.suggested_title = suggested.title;
      }
      book.status = rowStatus;
      const key = this.getBookKey(book);
      if (isTransientStatus(rowStatus)) {
        this.transientStatuses.set(key, rowStatus);
      } else {
        this.transientStatuses.delete(key);
      }
    },

    /**
     * Réaffiche les statuts transitoires (blocked_403, error) que le backend
     * n'enregistre pas, sur les livres restés sans statut après rechargement.
     */
    applyTransientStatuses() {
      if (this.transientStatuses.size === 0) return;
      for (const book of this.books || []) {
        const transient = this.transientStatuses.get(this.getBookKey(book));
        if (transient && !book.status) book.status = transient;
      }
    },

    /**
     * Efface les statuts transitoires avant une nouvelle validation : les
     * lignes concernées repassent « À valider ».
     */
    clearTransientStatuses() {
      for (const book of this.books || []) {
        const key = this.getBookKey(book);
        if (this.transientStatuses.has(key) && book.status === this.transientStatuses.get(key)) {
          book.status = null;
          this.validationStatuses.delete(key);
        }
      }
      this.transientStatuses.clear();
    },

    /**
     * Pause de validation (Issue #352) : ouvre le panneau cookie et attend.
     * Résout true pour reprendre (cookie actif enregistré), false pour arrêter.
     */
    async pauseBabelioValidation() {
      // Le relai a peut-être déjà renouvelé le cookie du serveur (Issue #527)
      await this.loadBabelioStatus();
      await this.$nextTick();
      if (this.babelioCookieUsable) return true;
      this.babelioValidationPaused = true;
      this.cookiePanelOpen = true;
      // Le relai peut envoyer un cookie pendant la pause : le guetter
      const poll = setInterval(() => this.loadBabelioStatus(), PAUSE_POLL_MS);
      return new Promise((resolve) => {
        this._resumeBabelioValidation = resolve;
      }).finally(() => {
        clearInterval(poll);
        this.babelioValidationPaused = false;
        this._resumeBabelioValidation = null;
      });
    },

    resumeBabelioValidation(proceed) {
      if (this._resumeBabelioValidation) this._resumeBabelioValidation(proceed);
    },

    /**
     * « Arrêter » : la boucle sort de la pause, envoie les résultats déjà
     * obtenus puis recharge le tableau ; les livres restants restent à valider.
     */
    stopBabelioValidation() {
      this.resumeBabelioValidation(false);
    }

  }
};
</script>

<style scoped>
/* Écoute des Passages (Issue #427, prototype #423 variante C) */
.la-rond { width: 1.7rem; height: 1.7rem; border-radius: 50%; border: none; background: #0d6efd; color: #fff;
  cursor: pointer; margin-right: .4rem; font-size: .75rem; vertical-align: middle; flex: none; }
.la-rond.absent { background: #fff; color: #999; border: 1.5px dashed #bbb; font-size: 1rem; line-height: 1; }
.la-rond:hover { filter: brightness(1.1); }
.td-emission { font-family: monospace; color: #555; white-space: nowrap; }
.th-emission { white-space: nowrap; }
.la-ligne-active > td { background: #eef4ff !important; }
.section-ecoute { height: 80vh; margin-top: 1rem; display: flex; flex-direction: column; padding: .8rem 1rem; margin-bottom: 1rem; }
.section-ecoute > .ee { flex: 1; min-height: 0; }
.titre-ecoute { margin: 0 0 .5rem; font-size: 1.05rem; }
.livres-auteurs {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

/* Styles supprimés car remplacés par le composant Navigation standardisé */

/* Contenu principal */
.content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2rem;
  max-width: 1200px;
  margin: 0 auto;
  width: 100%;
}

/* Status column styles */
.status-header {
  width: 40px;
  cursor: pointer; /* indicate clickable */
  text-align: center;
}
.status-header .status-header-icon svg {
  color: #6b7280; /* gray outline */
}
.status-cell .status-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.status-cell .status-icon svg {
  display: block;
}
.status-icon.programme svg {
  /* Blue filled outer, white inner - high contrast */
  filter: drop-shadow(0 0 0 rgba(0,0,0,0));
}
.status-icon.coeur svg {
  shape-rendering: geometricPrecision;
}
.status-header:hover,
.status-cell .status-icon:hover {
  transform: translateY(-1px);
}
.status-header[title] { position: relative; }
.status-header[title]:hover::after {
  content: attr(title);
  position: absolute;
  top: -28px;
  left: 50%;
  transform: translateX(-50%);
  background: #111827;
  color: #fff;
  padding: 4px 8px;
  font-size: 12px;
  border-radius: 4px;
  white-space: nowrap;
  z-index: 10;
}


/* Statistiques */
.simple-stats {
  margin-bottom: 1.5rem;
  text-align: center;
}

.books-count {
  font-size: 1.1rem;
  color: #666;
  font-weight: 500;
}

.validation-stats {
  font-size: 0.95rem;
  color: #888;
  margin-left: 0.5rem;
}

.validation-stats .stat-item {
  font-weight: 500;
  color: #555;
}

/* Filtres */
.filter-section {
  background: white;
  padding: 1.5rem;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.filter-controls {
  display: flex;
  gap: 1rem;
  flex-wrap: wrap;
}

.search-input, .sort-select {
  padding: 0.75rem;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 1rem;
}

.search-input {
  flex: 1;
  min-width: 250px;
}

.sort-select {
  min-width: 180px;
}

/* États */
.loading-state, .error-state, .empty-state, .no-results {
  text-align: center;
  padding: 3rem;
  background: white;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.loader {
  width: 40px;
  height: 40px;
  border: 4px solid #f3f3f3;
  border-top: 4px solid #667eea;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin: 0 auto 1rem;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.error-icon, .empty-icon, .no-results-icon {
  font-size: 3rem;
  margin-bottom: 1rem;
}

.retry-button {
  background: #667eea;
  color: white;
  border: none;
  padding: 0.75rem 1.5rem;
  border-radius: 8px;
  cursor: pointer;
  font-size: 1rem;
  margin-top: 1rem;
  transition: background-color 0.3s ease;
}

.retry-button:hover {
  background: #5a6fd8;
}

/* Tableau des livres */
.table-container {
  background: white;
  border-radius: 12px;
  overflow-x: auto;
  overflow-y: hidden;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.books-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

.books-table thead {
  background: #f8f9fa;
}

.books-table th {
  padding: 1rem;
  text-align: left;
  font-weight: 600;
  color: #333;
  border-bottom: 2px solid #eee;
}

.sortable-header {
  cursor: pointer;
  user-select: none;
  position: relative;
  transition: background-color 0.2s ease;
}

.sortable-header:hover {
  background: #e9ecef;
}

.sort-indicator {
  opacity: 0.5;
  margin-left: 0.5rem;
  font-size: 0.8rem;
  transition: opacity 0.2s ease;
}

.sort-asc .sort-indicator {
  opacity: 1;
  color: #667eea;
}

.sort-asc .sort-indicator::before {
  content: '↑';
}

.sort-desc .sort-indicator {
  opacity: 1;
  color: #667eea;
}

.sort-desc .sort-indicator::before {
  content: '↓';
}

.books-table tbody tr {
  border-bottom: 1px solid #eee;
  transition: background-color 0.2s ease;
}

.books-table tbody tr:hover {
  background: #f8f9fa;
}

/* Style pour les livres avec statut mongo */
.books-table tbody tr.mongo-book {
  background: #f3f4f6;
  opacity: 0.75;
  color: #6b7280;
}

.books-table tbody tr.mongo-book:hover {
  background: #e5e7eb;
}

.books-table tbody tr.mongo-book .author-cell,
.books-table tbody tr.mongo-book .title-cell {
  color: #4b5563;
  font-style: italic;
}

.mongo-status {
  color: #10b981;
  font-size: 0.875rem;
  font-weight: 500;
}

.books-table td {
  padding: 1rem;
  vertical-align: top;
}

.author-cell {
  font-weight: 500;
  color: #667eea;
}

.title-cell {
  font-weight: 600;
  color: #333;
}

/* Issue #96: Style pour les liens cliquables - inherit le style parent */
.clickable-link {
  color: inherit;
  text-decoration: none;
  cursor: pointer;
}

.clickable-link:hover {
  text-decoration: underline;
}

.publisher-cell {
  color: #666;
}

.validation-header {
  padding: 0.5rem;
  text-align: left;
  font-weight: 600;
  color: #333;
  border-bottom: 2px solid #eee;
  min-width: 180px;
  max-width: 240px;
  width: 240px;
}

.validation-header-expanded {
  max-width: 290px;
  width: 290px;
}

.validation-cell {
  padding: 0.5rem;
  vertical-align: top;
  min-width: 180px;
  max-width: 240px;
  width: 240px;
  word-wrap: break-word;
  overflow-wrap: break-word;
  font-size: 0.85rem;
  line-height: 1.3;
}

.validation-cell-expanded {
  max-width: 290px;
  width: 290px;
}

.capture-header {
  padding: 1rem;
  text-align: left;
  font-weight: 600;
  color: #333;
  border-bottom: 2px solid #eee;
  min-width: 120px;
}

.capture-cell {
  padding: 1rem;
  vertical-align: top;
  min-width: 120px;
  text-align: center;
}

.btn-capture-fixtures {
  background: #28a745;
  color: white;
  border: none;
  padding: 0.5rem 0.75rem;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.8rem;
  font-weight: 500;
  transition: background-color 0.2s ease, transform 0.1s ease;
  white-space: nowrap;
  min-width: 80px;
}

.btn-capture-fixtures:hover {
  background: #218838;
  transform: translateY(-1px);
}

.btn-capture-fixtures:active {
  transform: translateY(0);
}

/* Aide pour le tri */
.search-help {
  font-size: 0.85rem;
  color: #666;
  margin-left: 1rem;
  font-style: italic;
}

/* Section ratings et favorites supprimées - design simplifié */

/* Responsive */
@media (max-width: 768px) {
  .page-header {
    padding: 1.5rem 1rem;
    margin: -1rem -1rem 1.5rem -1rem;
  }

  .page-header h1 {
    font-size: 2rem;
  }

  .filter-controls {
    flex-direction: column;
    gap: 1rem;
  }

  .search-input {
    width: 100%;
  }

  .search-help {
    margin-left: 0;
    margin-top: 0.5rem;
    display: block;
  }

  .books-table th,
  .books-table td {
    padding: 0.75rem;
  }

  .table-container {
    margin: 0 -1rem;
    border-radius: 0;
  }

}

/* Styles pour le sélecteur d'épisodes (basés sur EpisodeSelector.vue) */
.episode-selector-section {
  margin-bottom: 2rem;
}

.episode-selector.card {
  background: white;
  border-radius: 12px;
  padding: 2rem;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  margin-bottom: 2rem;
}

.episode-selector h2 {
  margin-bottom: 1rem;
  color: #333;
}

.form-control {
  font-family: monospace;
  font-size: 0.9rem;
  width: 100%;
  padding: 0.75rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  transition: border-color 0.3s ease;
}

.form-control:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.loading {
  text-align: center;
  padding: 1rem;
  color: #666;
  font-style: italic;
}

.alert {
  padding: 1rem;
  border-radius: 6px;
  margin-bottom: 1rem;
}

.alert-error {
  background-color: #fee;
  color: #c33;
  border: 1px solid #fcc;
}

.btn {
  padding: 0.5rem 1rem;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
  transition: background-color 0.3s ease;
}

.btn-primary {
  background-color: #667eea;
  color: white;
}

.btn-primary:hover {
  background-color: #5a67d8;
}

/* Message d'aide (basé sur EpisodePage.vue) */
.help-message {
  text-align: center;
  padding: 3rem;
  background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
  border: none;
  border-radius: 12px;
  margin-bottom: 2rem;
}

.help-message h3 {
  color: #333;
  margin-bottom: 1rem;
  font-size: 1.3rem;
}

.help-message p {
  color: #666;
  margin-bottom: 2rem;
  font-size: 1.1rem;
  line-height: 1.6;
}

.features {
  text-align: left;
  max-width: 500px;
  margin: 0 auto;
}

.features h4 {
  color: #333;
  margin-bottom: 1rem;
  text-align: center;
}

.features ul {
  list-style: none;
  padding: 0;
}

.features li {
  padding: 0.5rem 0;
  font-size: 1rem;
  color: #555;
}

/* ========== STYLES POUR COLLECTIONS MANAGEMENT (ISSUE #66) ========== */

.collections-dashboard {
  margin-bottom: 2rem;
}

.collections-stats.card {
  background: white;
  border-radius: 12px;
  padding: 2rem;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  margin-bottom: 1.5rem;
}

.collections-stats h3 {
  margin-bottom: 1.5rem;
  color: #333;
  font-size: 1.4rem;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
  gap: 1rem;
  margin-bottom: 2rem;
}

.stat-item {
  display: flex;
  justify-content: space-between;
  padding: 0.75rem;
  background: #f8f9fa;
  border-radius: 8px;
  border-left: 4px solid #667eea;
}

.stat-label {
  font-weight: 500;
  color: #666;
}

.stat-value {
  font-weight: bold;
  color: #333;
  font-size: 1.1rem;
}

.collections-actions {
  display: flex;
  gap: 1rem;
  margin-bottom: 1.5rem;
  flex-wrap: wrap;
}

.process-results {
  background: #d4edda;
  border: 1px solid #c3e6cb;
  border-radius: 8px;
  padding: 1rem;
  margin-top: 1rem;
}

.process-results h4 {
  margin-bottom: 0.5rem;
  color: #155724;
}

.process-results ul {
  margin: 0;
  padding-left: 1.5rem;
}

.process-results li {
  color: #155724;
  margin-bottom: 0.25rem;
}

.manual-validation.card,
.manual-add.card,
.collections-management.card {
  background: white;
  border-radius: 12px;
  padding: 1.5rem;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  margin-bottom: 1.5rem;
}

.validation-item,
.add-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem;
  border: 1px solid #ddd;
  border-radius: 8px;
  margin-bottom: 1rem;
}

.book-info {
  flex: 1;
  margin-right: 1rem;
}

.original {
  display: block;
  font-weight: 500;
  color: #333;
  margin-bottom: 0.25rem;
}

.suggestion {
  display: block;
  color: #667eea;
  font-style: italic;
  font-size: 0.9rem;
}

.not-found {
  display: block;
  font-weight: 500;
  color: #dc3545;
}

.btn {
  padding: 0.5rem 1rem;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.9rem;
  font-weight: 500;
  transition: background-color 0.3s ease, transform 0.1s ease;
  white-space: nowrap;
}

.btn:hover {
  transform: translateY(-1px);
}

.btn:active {
  transform: translateY(0);
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

.btn-primary {
  background: #667eea;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #5a67d8;
}

.btn-secondary {
  background: #6c757d;
  color: white;
}

.btn-secondary:hover:not(:disabled) {
  background: #5a6268;
}

.btn-success {
  background: #28a745;
  color: white;
}

.btn-success:hover:not(:disabled) {
  background: #218838;
}

.btn-warning {
  background: #ffc107;
  color: #212529;
}

.btn-warning:hover:not(:disabled) {
  background: #e0a800;
}

.authors-list,
.books-list {
  margin-bottom: 1.5rem;
}

.authors-list h5,
.books-list h5 {
  margin-bottom: 1rem;
  color: #333;
  font-weight: 600;
}

.author-item,
.book-item {
  padding: 0.5rem;
  background: #f8f9fa;
  border-radius: 6px;
  margin-bottom: 0.5rem;
  color: #555;
}

/* Responsive adjustments */
@media (max-width: 768px) {
  .stats-grid {
    grid-template-columns: 1fr;
  }

  .collections-actions {
    flex-direction: column;
  }

  .validation-item,
  .add-item {
    flex-direction: column;
    align-items: stretch;
  }

  .book-info {
    margin-right: 0;
    margin-bottom: 1rem;
  }

  .btn {
    width: 100%;
  }
}

/* ========== STYLES POUR LES MODAUX (TÂCHE 3) ========== */

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background-color: rgba(0, 0, 0, 0.5);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
}

.modal-content {
  background: white;
  border-radius: 12px;
  padding: 2rem;
  max-width: 500px;
  width: 90%;
  max-height: 80vh;
  overflow-y: auto;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
}

.modal-content h3 {
  margin-bottom: 1.5rem;
  color: #333;
  text-align: center;
}

.book-validation-info {
  margin-bottom: 2rem;
}

.original-info, .suggested-info {
  background: #f8f9fa;
  padding: 1rem;
  border-radius: 8px;
  margin-bottom: 1rem;
}

.original-info h4 {
  color: #dc3545;
  margin-bottom: 0.5rem;
}

.suggested-info h4 {
  color: #28a745;
  margin-bottom: 0.5rem;
}

.manual-add-form {
  margin-bottom: 2rem;
}

.form-group {
  margin-bottom: 1rem;
}

.form-group label {
  display: block;
  margin-bottom: 0.25rem;
  font-weight: 500;
  color: #333;
}

.episode-select-wrapper {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.nav-episode-btn {
  background: #111827;
  color: #fff;
  border: 1px solid rgba(255,255,255,0.06);
  padding: 0.5rem 0.75rem;
  border-radius: 8px;
  cursor: pointer;
  font-weight: 600;
}

.nav-episode-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.prev-btn {
  margin-right: 0.25rem;
}

.next-btn {
  margin-left: 0.25rem;
}

.form-control {
  flex: 1;
  padding: 0.5rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 1rem;
  transition: border-color 0.3s ease;
}

.form-control:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.2);
}

/* Issue #164: Limiter la hauteur de la liste déroulante à 8 éléments */
#episode-select {
  max-height: 20em; /* Environ 8 lignes avec la taille de police actuelle */
  overflow-y: auto;
}

.btn-refresh-validation {
  padding: 0.2rem 0.6rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: white;
  font-size: 0.8rem;
  cursor: pointer;
  white-space: nowrap;
}

.btn-refresh-validation:hover:not(:disabled) {
  border-color: #667eea;
  background: #f8f9fa;
}

.btn-refresh-validation:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.modal-actions {
  display: flex;
  gap: 1rem;
  justify-content: center;
}

.modal-actions .btn {
  min-width: 120px;
}

.btn-sm {
  padding: 0.25rem 0.5rem;
  font-size: 0.8rem;
}

.btn-success {
  background: #28a745;
  color: white;
}

.btn-success:hover:not(:disabled) {
  background: #218838;
}

.btn-secondary {
  background: #6c757d;
  color: white;
}

.btn-secondary:hover:not(:disabled) {
  background: #5a6268;
}

.actions-cell {
  text-align: center;
  min-width: 150px;
}

.actions-header {
  text-align: center;
  min-width: 160px;
  width: 200px;
}

.actions-cell {
  width: 200px;
  padding: 0.5rem;
  text-align: center;
  vertical-align: middle;
}

.actions-cell .btn {
  margin: 0 auto;
  display: inline-block;
}

/* Largeurs fixes pour équilibrer le tableau */
.status-header {
  width: 50px;
}

/* par classe et non par position : la colonne « ⏱ Émission » s'insère avant l'auteur */
.author-cell,
.books-table th.author-header {
  width: 180px;
}

.title-cell,
.books-table th.title-header {
  width: 200px;
}

.publisher-cell,
.books-table th.publisher-header {
  width: 120px;
}

.books-table th.th-emission {
  width: 130px;
}

/* Colonne YAML visible */
.capture-header,
.capture-cell {
  width: 90px;
  padding: 0.5rem;
  text-align: center;
}

/* Colonne YAML cachée - espace réduit */
.capture-header-hidden {
  width: 40px;
  padding: 0.25rem;
  text-align: center;
  background: #f8f9fa;
}

/* En-tête YAML avec bouton toggle */
.capture-header-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.25rem;
}

/* Boutons toggle YAML */
.toggle-yaml-btn,
.toggle-yaml-btn-only,
.toggle-yaml-btn-show,
.toggle-yaml-btn-inline {
  background: none;
  border: none;
  cursor: pointer;
  padding: 0.25rem;
  border-radius: 4px;
  font-size: 0.8rem;
  transition: background-color 0.2s ease;
}

.toggle-yaml-btn:hover,
.toggle-yaml-btn-only:hover,
.toggle-yaml-btn-show:hover,
.toggle-yaml-btn-inline:hover {
  background: rgba(0, 0, 0, 0.1);
}

.toggle-yaml-btn-only {
  width: 100%;
  text-align: center;
  font-size: 1rem;
}

.toggle-yaml-btn-show {
  font-size: 0.7rem;
  color: #666;
  white-space: nowrap;
  width: 100%;
  text-align: center;
}

.toggle-yaml-btn-inline {
  float: right;
  margin-left: 0.5rem;
  font-size: 0.75rem;
  color: #666;
}

@media (max-width: 768px) {
  .modal-content {
    padding: 1rem;
    width: 95%;
  }

  .modal-actions {
    flex-direction: column;
  }

  .modal-actions .btn {
    width: 100%;
  }
}

/* Accordéon détails de l'épisode */
.episode-details-accordion {
  margin-top: 1rem;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
  background: #f9fafb;
}

.accordion-toggle {
  width: 100%;
  padding: 0.75rem 1rem;
  background: #f3f4f6;
  border: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.875rem;
  font-weight: 500;
  color: #374151;
  transition: background-color 0.2s;
}

.accordion-toggle:hover {
  background: #e5e7eb;
}

.toggle-icon {
  font-size: 0.75rem;
  color: #6b7280;
  transition: transform 0.2s;
}

.toggle-label {
  color: #4b5563;
}

.accordion-content {
  padding: 1rem;
  background: white;
  border-top: 1px solid #e5e7eb;
  animation: slideDown 0.2s ease-out;
}

@keyframes slideDown {
  from {
    opacity: 0;
    max-height: 0;
  }
  to {
    opacity: 1;
    max-height: 500px;
  }
}

/* Issue #89: Container pour logo + infos épisode en layout horizontal */
.episode-info-container {
  display: flex;
  gap: 1.5rem;
  align-items: center;
}

/* Issue #89: Logo RadioFrance cliquable */
.episode-logo-link {
  flex-shrink: 0;
  display: block;
  transition: transform 0.2s ease, opacity 0.2s ease;
}

.episode-logo-link:hover {
  transform: scale(1.05);
  opacity: 0.9;
}

.episode-logo {
  width: 80px;
  height: 80px;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  object-fit: cover;
}

.episode-info {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  flex: 1;
}

.info-section {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.info-section strong {
  color: #374151;
  font-size: 0.875rem;
}

.episode-title {
  margin: 0;
  padding: 0.5rem;
  background: #f9fafb;
  border-left: 3px solid #3b82f6;
  border-radius: 4px;
  font-size: 0.9rem;
  color: #1f2937;
}

.episode-description {
  margin: 0;
  padding: 0.75rem;
  background: #f9fafb;
  border-left: 3px solid #10b981;
  border-radius: 4px;
  font-size: 0.85rem;
  line-height: 1.6;
  color: #374151;
  max-height: 300px;
  overflow-y: auto;
}

.episode-description::-webkit-scrollbar {
  width: 6px;
}

.episode-description::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 3px;
}

.episode-description::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 3px;
}

.episode-description::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

/* Épisodes avec livres incomplets (non validés) - couleur orange */
.episode-incomplete {
  color: #f97316; /* orange-500 */
  font-weight: 500;
}

/* ========== STYLES POUR ISSUE #159: URL BABELIO AUTO-FILL ========== */

/* Groupe du champ URL Babelio */
/* Panneau cookie Babelio sous le champ URL des modales */
.babelio-url-group .babelio-cookie-panel {
  margin-top: 0.5rem;
}

.babelio-url-group {
  background: #f0f9ff;
  padding: 1rem;
  border-radius: 8px;
  border: 1px solid #bae6fd;
  margin-bottom: 1rem;
}

.babelio-url-group label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
  font-weight: 600;
  color: #0369a1;
}

/* Bouton d'extraction */
.btn-extract-url {
  background: #0284c7;
  color: white;
  border: none;
  padding: 0.25rem 0.75rem;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.85rem;
  font-weight: 500;
  transition: all 0.2s;
  margin-left: auto;
}

.btn-extract-url:hover {
  background: #0369a1;
  transform: translateY(-1px);
}

.btn-extract-url:active {
  transform: translateY(0);
}

/* Indicateur d'extraction en cours */
.extracting-indicator {
  font-size: 0.85rem;
  color: #0369a1;
  font-style: italic;
  margin-left: auto;
}

/* Message d'erreur URL */
.url-error {
  margin-top: 0.5rem;
  padding: 0.5rem;
  background: #fee2e2;
  border: 1px solid #fecaca;
  border-radius: 4px;
  color: #991b1b;
  font-size: 0.85rem;
}

/* Legend styles */
.legend-section {
  margin: 1rem 0;
}

.legend-box {
  background-color: #f8f9fa;
  border: 1px solid #dee2e6;
  border-radius: 0.375rem;
  padding: 1rem;
}

.legend-box h6 {
  font-weight: 600;
  margin-bottom: 0.5rem;
  color: #495057;
}

.legend-list {
  list-style: none;
  padding: 0;
  margin: 0.5rem 0;
}

.legend-list li {
  margin-bottom: 0.5rem;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.badge {
  display: inline-block;
  padding: 0.25rem 0.5rem;
  font-size: 0.875rem;
  font-weight: 500;
  line-height: 1;
  text-align: center;
  white-space: nowrap;
  vertical-align: baseline;
  border-radius: 0.25rem;
}

.badge.bg-success {
  background-color: #28a745;
  color: white;
}

.badge.bg-secondary {
  background-color: #6c757d;
  color: white;
}

.badge.bg-warning {
  background-color: #ffc107;
  color: #212529;
}

.badge.bg-danger {
  background-color: #dc3545;
  color: white;
}

/* Issue #247: Cookie Babelio section */
.babelio-validate-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin: 0.5rem 1rem;
  padding: 0.6rem 1rem;
  background: #fff8e1;
  border: 1px solid #ffe08a;
  border-radius: 6px;
  font-size: 0.9rem;
  color: #664d03;
}

.babelio-validate-actions {
  display: flex;
  gap: 0.5rem;
  flex-shrink: 0;
  max-width: 60%;
  min-width: 0;
}

.btn-validate-babelio {
  flex-shrink: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 6px 14px;
  background: #0d6efd;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.85rem;
}

.btn-validate-babelio:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-stop-babelio {
  flex-shrink: 0;
  padding: 6px 14px;
  background: white;
  color: #842029;
  border: 1px solid #f1aeb5;
  border-radius: 4px;
  cursor: pointer;
  font-size: 0.85rem;
}

.btn-stop-babelio:hover {
  background: #f8d7da;
}

@media (max-width: 600px) {
  .babelio-validate-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .babelio-validate-actions {
    max-width: 100%;
    flex-direction: column;
  }

  .btn-validate-babelio {
    white-space: normal;
  }
}

.babelio-cookie-section {
  margin: 0.5rem 1rem;
}

/* Issue #251: Bannière de blocage Babelio 403 */
.babelio-blocked-banner {
  margin: 0.5rem 1rem;
  padding: 0.75rem 1rem;
  background: #f8d7da;
  color: #721c24;
  border: 1px solid #f5c2c7;
  border-radius: 6px;
  font-size: 0.85rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.babelio-blocked-banner-close {
  background: none;
  border: none;
  color: #721c24;
  cursor: pointer;
  font-size: 1rem;
  line-height: 1;
}
</style>
