<template>
  <div class="dashboard">
    <!-- Bandeau d'en-tête -->
    <header class="page-header">
      <h1>lmelp</h1>
      <p class="subtitle">
        Gestion et correction des épisodes du Masque et la Plume
      </p>
    </header>

    <!-- Zone de recherche globale -->
    <section class="search-section">
      <TextSearchEngine :limit="10" />
    </section>

    <main class="dashboard-content">
      <!-- Section Statistiques -->
      <section class="statistics-section">
        <div class="statistics-header">
          <h2>Informations générales</h2>
          <span class="cache-info">Mise en cache 5 min</span>
          <button
            class="refresh-btn"
            data-test="dashboard-refresh-button"
            :disabled="refreshing"
            @click="refreshDashboardStats"
          >{{ refreshing ? 'Actualisation…' : 'Actualiser' }}</button>
        </div>
        <div class="stats-grid">
          <div
            class="stat-card clickable-stat"
            @click="navigateToRssMonitoring"
            :title="tooltips.lastUpdate"
          >
            <div class="stat-value">{{ formattedLastUpdate || '...' }}</div>
            <div class="stat-label">Dernière mise à jour</div>
          </div>
          <div
            v-if="papRemisesCount !== 0"
            class="stat-card clickable-stat"
            data-test="pap-remises-card"
            @click="navigateToRemisesPap"
            :title="tooltips.papRemises"
          >
            <div class="stat-value">{{ papRemisesCount !== null ? papRemisesCount : '...' }}</div>
            <div class="stat-label">Émissions anciennes à intégrer</div>
          </div>
          <div
            v-if="calibreEcartsCount !== 0"
            class="stat-card clickable-stat"
            data-test="calibre-ecarts-card"
            @click="navigateToCalibreEcarts"
            :title="tooltips.calibreEcarts"
          >
            <div class="stat-value">{{ calibreEcartsCount !== null ? calibreEcartsCount : '...' }}</div>
            <div class="stat-label">Écarts Calibre</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.episodes_without_transcription_count !== 0"
            class="stat-card clickable-stat"
            @click="navigateToPgxTranscription"
            :title="tooltips.episodesSansTranscription"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.episodes_without_transcription_count != null) ? collectionsStatistics.episodes_without_transcription_count : '...' }}</div>
            <div class="stat-label">Épisodes sans transcription</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.passages_a_traiter_count !== 0"
            class="stat-card clickable-stat"
            data-test="passages-a-traiter-card"
            @click="navigateToCorrectionPassages"
            :title="tooltips.passagesATraiter"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.passages_a_traiter_count != null) ? collectionsStatistics.passages_a_traiter_count : '...' }}</div>
            <div class="stat-label">Passages à traiter</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.emissions_sans_segment_count !== 0"
            class="stat-card clickable-stat"
            data-test="sans-segment-card"
            @click="navigateToPgxTranscription"
            :title="tooltips.sansSegment"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.emissions_sans_segment_count != null) ? collectionsStatistics.emissions_sans_segment_count : '...' }}</div>
            <div class="stat-label">Sans segment</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.emissions_sans_avis !== 0"
            class="stat-card clickable-stat"
            @click="navigateToEmissions"
            :title="tooltips.emissionsSansAvis"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.emissions_sans_avis != null) ? collectionsStatistics.emissions_sans_avis : '...' }}</div>
            <div class="stat-label">Émissions sans avis</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.emissions_with_problems !== 0"
            class="stat-card clickable-stat"
            @click="navigateToEmissions"
            :title="tooltips.emissionsWithProblems"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.emissions_with_problems != null) ? collectionsStatistics.emissions_with_problems : '...' }}</div>
            <div class="stat-label">Émissions avec problème</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.episodes_without_avis_critiques !== 0"
            class="stat-card clickable-stat"
            @click="navigateToGenerationAvis"
            :title="tooltips.episodesSansAvis"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.episodes_without_avis_critiques != null) ? collectionsStatistics.episodes_without_avis_critiques : '...' }}</div>
            <div class="stat-label">Épisodes sans avis critiques</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.avis_critiques_without_analysis !== 0"
            class="stat-card clickable-stat"
            @click="navigateToLivresAuteurs"
            :title="tooltips.avisSansAnalyse"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.avis_critiques_without_analysis != null) ? collectionsStatistics.avis_critiques_without_analysis : '...' }}</div>
            <div class="stat-label">Avis critiques sans analyse</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.couples_suggested_pas_en_base !== 0"
            class="stat-card clickable-stat"
            @click="navigateToLivresAuteurs"
            :title="tooltips.livresSuggeres"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.couples_suggested_pas_en_base !== null) ? collectionsStatistics.couples_suggested_pas_en_base : '...' }}</div>
            <div class="stat-label">Livres suggérés</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.couples_not_found_pas_en_base !== 0"
            class="stat-card clickable-stat"
            @click="navigateToLivresAuteurs"
            :title="tooltips.livresNonTrouves"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.couples_not_found_pas_en_base !== null) ? collectionsStatistics.couples_not_found_pas_en_base : '...' }}</div>
            <div class="stat-label">Livres non trouvés</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.books_without_url_babelio !== 0"
            class="stat-card clickable-stat"
            @click="navigateToBabelioMigration"
            :title="tooltips.livresSansLienBabelio"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.books_without_url_babelio != null) ? collectionsStatistics.books_without_url_babelio : '...' }}</div>
            <div class="stat-label">Livres sans lien Babelio</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.authors_without_url_babelio !== 0"
            class="stat-card clickable-stat"
            @click="navigateToBabelioMigration"
            :title="tooltips.auteursSansLienBabelio"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.authors_without_url_babelio != null) ? collectionsStatistics.authors_without_url_babelio : '...' }}</div>
            <div class="stat-label">Auteurs sans lien Babelio</div>
          </div>
          <div
            v-if="collectionsStatistics && collectionsStatistics.books_without_cover !== 0"
            class="stat-card clickable-stat"
            @click="navigateToBabelioCovers"
            :title="tooltips.livresSansCouverture"
          >
            <div class="stat-value">{{ (collectionsStatistics && collectionsStatistics.books_without_cover != null) ? collectionsStatistics.books_without_cover : '...' }}</div>
            <div class="stat-label">Livres sans couverture</div>
          </div>
          <div
            v-if="critiquesManquantsCount !== 0"
            class="stat-card clickable-stat"
            @click="navigateToIdentificationCritiques"
            :title="tooltips.critiquesManquants"
          >
            <div class="stat-value">{{ critiquesManquantsCount !== null ? critiquesManquantsCount : '...' }}</div>
            <div class="stat-label">Critiques manquants</div>
          </div>
          <div
            v-if="episodesSansEmissionCount !== 0"
            class="stat-card clickable-stat"
            @click="navigateToEmissions"
            :title="tooltips.episodesSansEmission"
          >
            <div class="stat-value">{{ episodesSansEmissionCount !== null ? episodesSansEmissionCount : '...' }}</div>
            <div class="stat-label">Épisodes sans émission</div>
          </div>
          <div
            v-if="totalDuplicatesCount !== 0"
            class="stat-card clickable-stat"
            @click="navigateToDuplicates"
            :title="tooltips.doublons"
          >
            <div class="stat-value">{{ totalDuplicatesCount !== null ? totalDuplicatesCount : '...' }}</div>
            <div class="stat-label">Doublons</div>
          </div>
          <div
            v-if="orphanedAvisCount !== 0"
            class="stat-card clickable-stat"
            @click="navigateToOrphanedAvis"
            :title="tooltips.avisOrphelins"
          >
            <div class="stat-value">{{ orphanedAvisCount !== null ? orphanedAvisCount : '...' }}</div>
            <div class="stat-label">Avis orphelins</div>
          </div>
          <div
            v-if="signalementsOuverts !== 0"
            class="stat-card clickable-stat"
            data-testid="signalements-card"
            @click="navigateToSignalements"
            :title="tooltips.signalements"
          >
            <div class="stat-value">{{ signalementsOuverts !== null ? signalementsOuverts : '...' }}</div>
            <div class="stat-label">Passages signalés</div>
          </div>
        </div>
      </section>

      <!-- Section Consultation -->
      <section class="functions-section">
        <h2>Consultation</h2>
        <div class="functions-grid">
          <div
            class="function-card clickable"
            data-testid="function-emissions"
            @click="navigateToEmissions"
          >
            <div class="function-icon">📺</div>
            <h3>Émissions</h3>
            <p>Affichage structuré des émissions avec livres discutés et critiques présents</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-palmares"
            @click="navigateToPalmares"
          >
            <div class="function-icon">🏆</div>
            <h3>Palmarès</h3>
            <p>Classement des livres par note décroissante</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-onkindle"
            @click="navigateToOnKindle"
          >
            <div class="function-icon">📱</div>
            <h3>OnKindle</h3>
            <p>Livres Calibre sur la liseuse avec notes et liens Babelio</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-advanced-search"
            @click="navigateToAdvancedSearch"
          >
            <div class="function-icon">🔎</div>
            <h3>Recherche avancée</h3>
            <p>Recherche avec filtres et critères spécifiques</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-calibre-library"
            @click="navigateToCalibre"
          >
            <div class="function-icon">
              <img :src="calibreIcon" alt="Calibre" class="function-icon-img" />
            </div>
            <h3>Bibliothèque Calibre</h3>
            <p>Consultation et gestion de la bibliothèque personnelle</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-critiques"
            @click="navigateToCritiques"
          >
            <div class="function-icon">🎙️</div>
            <h3>Critiques</h3>
            <p>Liste de tous les critiques avec accès direct à leur fiche</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-recommendations"
            @click="navigateToRecommendations"
          >
            <div class="function-icon">⭐</div>
            <h3>Mes Recommandations</h3>
            <p>Livres recommandés par collaborative filtering SVD (expérimental)</p>
            <div class="function-arrow">→</div>
          </div>
        </div>
      </section>

      <!-- Section Correction de la base -->
      <section class="functions-section">
        <h2>Correction de la base</h2>
        <div class="functions-grid">
          <div
            class="function-card clickable"
            data-testid="function-generation-avis"
            @click="navigateToGenerationAvis"
          >
            <div class="function-icon">🤖</div>
            <h3>Génération Avis Critiques (LLM)</h3>
            <p>Génération automatique 2 phases depuis transcriptions</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-livres-auteurs"
            @click="navigateToLivresAuteurs"
          >
            <div class="function-icon">📚</div>
            <h3>Livres et Auteurs</h3>
            <p>Extraction des informations bibliographiques depuis les avis critiques</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-identification-critiques"
            @click="navigateToIdentificationCritiques"
          >
            <div class="function-icon">👥</div>
            <h3>Identification des Critiques</h3>
            <p>Gestion et identification automatique des critiques littéraires</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-babelio-migration"
            @click="navigateToBabelioMigration"
          >
            <div class="function-icon">
              <img :src="babelioIconLiaison" alt="BabelioLiaison" class="function-icon-img" />
            </div>
            <h3>Liaison Babelio</h3>
            <p>Lier Auteurs et Livres aux pages Babelio</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-emissions-correction"
            @click="navigateToEmissions"
          >
            <div class="function-icon">📺</div>
            <h3>Émissions</h3>
            <p>Vérification et correction des émissions (badge statut, liens)</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-correction-passages"
            @click="navigateToCorrectionPassages"
          >
            <div class="function-icon">🎧</div>
            <h3>Correction des passages</h3>
            <p>Bornes des Passages audio de chaque livre, sur la transcription horodatée</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-episode-edit"
            @click="navigateToEpisodes"
          >
            <div class="function-icon">📝</div>
            <h3>Episode - Modification Titre/Description</h3>
            <p>Sélectionnez un épisode pour modifier son titre et sa description</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-babelio-test"
            @click="navigateToBabelioTest"
          >
            <div class="function-icon">
              <img :src="babelioIcon" alt="Babelio" class="function-icon-img" />
            </div>
            <h3>Recherche Babelio</h3>
            <p>Vérification orthographique des auteurs, livres et éditeurs via Babelio</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-duplicates"
            @click="navigateToDuplicates"
          >
            <div class="function-icon">🔗</div>
            <h3>Gestion des Doublons</h3>
            <p>Détection et fusion des livres en doublon (même URL Babelio)</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-masquer-episodes"
            @click="navigateToMasquerEpisodes"
          >
            <div class="function-icon">🙈</div>
            <h3>Masquer les Épisodes</h3>
            <p>Gérer la visibilité des épisodes (masquer/afficher)</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-calibre-ecarts"
            @click="navigateToCalibreEcarts"
          >
            <div class="function-icon">
              <img :src="calibreIcon" alt="Calibre" class="function-icon-img" />
            </div>
            <h3>Écarts Calibre</h3>
            <p>Liaison MongoDB-Calibre : écarts d'auteur, de titre et de tags</p>
            <div class="function-arrow">→</div>
          </div>
        </div>
      </section>

      <!-- Section Contrôle Babelio -->
      <section class="functions-section">
        <h2>Contrôle Babelio</h2>
        <div class="functions-grid functions-grid--single">
          <div
            class="function-card clickable"
            data-testid="function-babelio-control"
            @click="navigateToBabelioControl"
          >
            <div class="function-icon">
              <img :src="babelioIcon" alt="Babelio" class="function-icon-img" />
            </div>
            <h3>Contrôle Babelio</h3>
            <p>Statut du service, gestion du cookie, cache et journal des requêtes</p>
            <div class="function-arrow">→</div>
          </div>
        </div>
      </section>

      <!-- Section Podcast Masque Et La Plume (Issue #295, renommée Issue #302) -->
      <section class="functions-section">
        <h2>Podcast Masque Et La Plume</h2>
        <div class="functions-grid">
          <div
            class="function-card clickable"
            data-testid="function-rss-monitoring"
            @click="navigateToRssMonitoring"
          >
            <div class="function-icon">📡</div>
            <h3>Monitoring Downloads</h3>
            <p>Historique des synchronisations RSS et téléchargements d'épisodes</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-ajout-emission"
            @click="navigateToAjoutEmission"
          >
            <div class="function-icon">➕</div>
            <h3>Ajouter une émission</h3>
            <p>Ajouter une émission absente du flux RSS à partir de sa page radiofrance.fr</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-emissions-anciennes"
            @click="navigateToRemisesPap"
          >
            <div class="function-icon">📼</div>
            <h3>Émissions anciennes</h3>
            <p>Intégrer les émissions anciennes (1955-2016) retrouvées par lmelp-pap</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-pgx-transcription"
            @click="navigateToPgxTranscription"
          >
            <div class="function-icon">🖥️</div>
            <h3>Transcriptions PGX</h3>
            <p>Diagnostic et lancement de la transcription automatisée via la station GPU PGX</p>
            <div class="function-arrow">→</div>
          </div>
        </div>
      </section>

      <!-- Section Applis et extensions (Issue #557) -->
      <section class="functions-section" data-testid="zone-applis">
        <h2>Applis et extensions</h2>
        <div class="functions-grid">
          <div
            class="function-card clickable"
            data-testid="function-appli-mobile"
            @click="navigateToAppliMobile"
          >
            <div class="function-icon">📲</div>
            <h3>lmelp-mobile</h3>
            <p>L'application Android : l'installer, et la configurer par QR code pour écouter les Passages</p>
            <div class="function-arrow">→</div>
          </div>

          <div
            class="function-card clickable"
            data-testid="function-plugin-calibre"
            @click="navigateToPluginCalibre"
          >
            <div class="function-icon">📚</div>
            <h3>Plugin Calibre</h3>
            <p>Le bouton « lmelp » de Calibre : le télécharger et l'installer</p>
            <div class="function-arrow">→</div>
          </div>
        </div>
      </section>
    </main>

    <!-- Footer version (Issue #205) -->
    <footer class="version-footer" v-if="versionInfo">
      <router-link to="/about" class="version-link" :title="versionTooltip">
        v. {{ versionInfo.commit_short }} ({{ formattedCommitDate }})
      </router-link>
    </footer>
  </div>
</template>

<script>
import axios from 'axios';
import TextSearchEngine from '../components/TextSearchEngine.vue';
import babelioSymbol from '../assets/babelio-symbol.svg';
import babelioSymbolLiaison from '../assets/babelio-symbol-liaison.svg';
import calibreIcon from '../assets/calibre_logo.png';

export default {
  name: 'Dashboard',

  components: {
    TextSearchEngine,
  },

  data() {
    return {
      statistics: {
        totalEpisodes: null,
        maskedEpisodes: null,
        episodesWithCorrectedTitles: null,
        episodesWithCorrectedDescriptions: null,
        criticalReviews: null,
        lastUpdateDate: null
      },
      collectionsStatistics: {
        episodes_non_traites: null,
        couples_en_base: null,
        avis_critiques_analyses: null,
        couples_suggested_pas_en_base: null,
        couples_not_found_pas_en_base: null,
        episodes_without_avis_critiques: null,
        avis_critiques_without_analysis: null,
        books_without_url_babelio: null,
        authors_without_url_babelio: null,
        last_episode_date: null
      },
      tooltips: {
        calibreEcarts: `Écarts entre la base et la bibliothèque virtuelle Calibre, non ignorés (auteur, titre, tags lmelp)\nSource: copie Calibre (metadata.db) et collection livres\nMême compteur que la page Écarts Calibre`,
        papRemises: `Émissions anciennes livrées par lmelp-pap (remises) pas encore intégrées comme épisodes\nCollections: pap_remises, episodes\nRègle: fiche pap_remises ET fichier <dossier audio>/audio_rel_filename présent ET aucun épisode avec ce pap_remise_id`,
        lastUpdate: `Date du dernier épisode en base\nCollection: episodes\nRequête: episodes.find().sort({diffusion: -1}).limit(1)`,
        passagesATraiter: `Émissions à traiter dans la correction des Passages (🔵 corrigées non validées + 🟠 à corriger)\nCollections: passages, episodes, episode_segments`,
        sansSegment: `Émissions sans Segments horodatés (🔴), pas encore transcrites\nCollection: episode_segments`,
        episodesSansTranscription: `Épisodes non masqués sans transcription\nCollection: episodes\nRequête: episodes.find({masked: {$ne: true}, transcription: {$in: [null, ""]}})`,
        emissionsSansAvis: `Émissions sans avis extraits (⚪) dont tous les livres sont « ✅ Traité » dans Livres et Auteurs\nCollections: emissions, avis, livresauteurs_cache\nLes émissions pas encore traitées sont comptées dans « Avis critiques sans analyse »`,
        emissionsWithProblems: `Émissions avec pastille rouge (🔴) ou jaune (🟡)\nCollection: emissions\nRequête: emissions.find({badge_status: {$in: ["count_mismatch", "unmatched"]}})`,
        episodesSansAvis: `Formule: COUNT(episodes non masqués avec transcription) - COUNT(avis_critiques non masqués)\nCollections: episodes, avis_critiques\nFiltres: masked ≠ true, transcription non vide`,
        avisSansAnalyse: `Épisodes avec avis critique pas (entièrement) passés par Livres et Auteurs : aucun livre dans livresauteurs_cache, ou un livre du résumé absent du cache (pastille rouge)\nCollections: avis_critiques, livresauteurs_cache, episodes\nFiltres: masked ≠ true`,
        livresSuggeres: `Livres avec statut "suggested" dans le cache\nCollection: livresauteurs_cache\nRequête: couples.status = "suggested"`,
        livresNonTrouves: `Livres avec statut "not_found" dans le cache\nCollection: livresauteurs_cache\nRequête: couples.status = "not_found"`,
        livresSansLienBabelio: `Livres sans URL Babelio et non marqués "not_found"\nCollection: livres\nFiltres: url_babelio IS NULL AND babelio_not_found ≠ true`,
        auteursSansLienBabelio: `Auteurs sans URL Babelio et non marqués "not_found"\nCollection: auteurs\nFiltres: url_babelio IS NULL AND babelio_not_found ≠ true`,
        livresSansCouverture: `Livres avec URL Babelio mais sans couverture enregistrée\nCollection: livres\nFiltres: url_babelio IS NOT NULL AND url_cover IS NULL`,
        critiquesManquants: `Épisodes avec noms de critiques non présents en base\nCollections: episodes, avis_critiques, critiques\nLogique: Extraction noms depuis summaries → vérification existence`,
        episodesSansEmission: `Épisodes passés dans Livres et Auteurs mais sans émission créée\nCollections: livresauteurs_cache, emissions, episodes\nFormule: COUNT(épisodes du cache non masqués) - COUNT(emissions)`,
        doublons: `Doublons détectés (livres + auteurs)\nLivres: Même URL Babelio\nAuteurs: Même URL Babelio\nFusion: Scraping Babelio pour données officielles`,
        signalements: `Signalements ouverts de Passages mal découpés, envoyés depuis le lecteur de lmelp ou de lmelp-mobile\nCollection: signalements\nRequête: etat = "ouvert" (sans cache)`,
        avisOrphelins: `Avis dont le livre associé a été supprimé (fusion de doublons)\nCollection: avis\nRequête: avis dont livre_oid ne correspond à aucun livres._id`
      },
      babelioIcon: babelioSymbol,
      babelioIconLiaison: babelioSymbolLiaison,
      calibreIcon: calibreIcon,
      critiquesManquantsCount: null,
      episodesSansEmissionCount: null,
      duplicateBooksCount: null,
      duplicateAuthorsCount: null,
      orphanedAvisCount: null,
      signalementsOuverts: null,
      papRemisesCount: null,
      calibreEcartsCount: null,
      versionInfo: null,
      loading: true,
      error: null,
      refreshing: false
    };
  },

  computed: {
    totalDuplicatesCount() {
      if (this.duplicateBooksCount === null || this.duplicateAuthorsCount === null) {
        return null;
      }
      return this.duplicateBooksCount + this.duplicateAuthorsCount;
    },
    formattedLastUpdate() {
      // Issue #128: Utiliser last_episode_date depuis collectionsStatistics
      const lastDate = this.collectionsStatistics?.last_episode_date || this.statistics.lastUpdateDate;
      if (!lastDate) {
        return null;
      }

      try {
        const date = new Date(lastDate);
        return date.toLocaleDateString('fr-FR', {
          day: '2-digit',
          month: '2-digit',
          year: '2-digit'
        });
      } catch (error) {
        console.error('Erreur de formatage de date:', error);
        return '--';
      }
    },

    babelioCompletionPercentage() {
      if (!this.collectionsStatistics ||
          this.collectionsStatistics.livres_uniques == null ||
          this.collectionsStatistics.books_without_url_babelio == null) {
        return '...';
      }

      const total = this.collectionsStatistics.livres_uniques;
      const withoutUrl = this.collectionsStatistics.books_without_url_babelio;
      const withUrl = total - withoutUrl;

      if (total === 0) {
        return '0%';
      }

      const percentage = Math.round((withUrl / total) * 100);
      return `${percentage}%`;
    },

    formattedCommitDate() {
      if (!this.versionInfo?.commit_date) return null;
      try {
        const date = new Date(this.versionInfo.commit_date);
        return date.toLocaleDateString('fr-FR', {
          day: '2-digit',
          month: '2-digit',
          year: '2-digit'
        });
      } catch {
        return this.versionInfo.commit_date;
      }
    },

    versionTooltip() {
      if (!this.versionInfo) return '';
      const parts = [`Commit: ${this.versionInfo.commit_hash}`];
      if (this.versionInfo.commit_date) {
        parts.push(`Date: ${this.versionInfo.commit_date}`);
      }
      if (this.versionInfo.build_date) {
        parts.push(`Build: ${this.versionInfo.build_date}`);
      }
      parts.push(`Env: ${this.versionInfo.environment}`);
      return parts.join('\n');
    },

    babelioAuthorsCompletionPercentage() {
      if (!this.collectionsStatistics ||
          this.collectionsStatistics.auteurs_uniques == null ||
          this.collectionsStatistics.authors_without_url_babelio == null) {
        return '...';
      }

      const total = this.collectionsStatistics.auteurs_uniques;
      const withoutUrl = this.collectionsStatistics.authors_without_url_babelio;
      const withUrl = total - withoutUrl;

      if (total === 0) {
        return '0%';
      }

      const percentage = Math.round((withUrl / total) * 100);
      return `${percentage}%`;
    }
  },

  async mounted() {
    await Promise.all([
      this.loadDashboardStats(),
      this.loadVersionInfo(),
      this.loadSignalementsOuverts(),
    ]);
  },

  methods: {
    async loadDashboardStats() {
      // Issue #279: un seul appel agrégé et mis en cache côté backend
      // (5 min) au lieu de 5 appels séparés à chaque affichage de la page.
      try {
        this.loading = true;
        this.error = null;
        const response = await axios.get('/api/dashboard/stats');
        const stats = response.data;

        this.statistics = stats.statistics;
        this.collectionsStatistics = stats.collections_statistics;
        this.episodesSansEmissionCount = stats.collections_statistics?.episodes_sans_emission;
        this.critiquesManquantsCount = stats.critiques_manquants_count;
        this.duplicateBooksCount = stats.duplicate_books_count;
        this.duplicateAuthorsCount = stats.duplicate_authors_count;
        this.orphanedAvisCount = stats.orphaned_avis_count;
        this.papRemisesCount = stats.pap_remises_a_integrer_count ?? null;
        this.calibreEcartsCount = stats.calibre_ecarts_count ?? null;
      } catch (error) {
        console.error('Erreur lors du chargement des statistiques du dashboard:', error);
        this.error = error.message;
        // Garder des valeurs par défaut ('--' ou null) en cas d'erreur
        this.statistics = {
          totalEpisodes: '--',
          maskedEpisodes: '--',
          episodesWithCorrectedTitles: '--',
          episodesWithCorrectedDescriptions: '--',
          criticalReviews: '--',
          lastUpdateDate: null
        };
        // Issue #310: objet complet (toutes les clés lues par le template),
        // explicitement à null plutôt qu'absentes — un champ absent laisse
        // sa tuile bloquée sur '...' indéfiniment (même après un
        // rechargement réussi ultérieur qui écraserait cet objet), car le
        // v-if de la carte (`!== 0`) laisse passer `undefined` alors que le
        // stat-value (`!= null`) ne l'affiche pas.
        this.collectionsStatistics = {
          episodes_non_traites: '--',
          couples_en_base: '--',
          avis_critiques_analyses: '--',
          couples_suggested_pas_en_base: '--',
          couples_not_found_pas_en_base: '--',
          episodes_without_transcription_count: null,
          passages_a_traiter_count: null,
          emissions_sans_segment_count: null,
          emissions_sans_avis: null,
          emissions_with_problems: null,
          episodes_without_avis_critiques: null,
          avis_critiques_without_analysis: null,
          books_without_url_babelio: null,
          authors_without_url_babelio: null,
          books_without_cover: null,
          livres_uniques: null,
          auteurs_uniques: null,
          episodes_sans_emission: null,
          last_episode_date: null
        };
        this.critiquesManquantsCount = null;
        this.duplicateBooksCount = null;
        this.duplicateAuthorsCount = null;
        this.orphanedAvisCount = null;
        this.papRemisesCount = null;
        this.calibreEcartsCount = null;
      } finally {
        this.loading = false;
      }
    },

    async refreshDashboardStats() {
      // Issue #279: pattern identique au bouton "Actualiser" de la page OnKindle
      // (Issue #249) : invalider le cache backend puis recharger.
      this.refreshing = true;
      try {
        await axios.post('/api/dashboard/stats/cache/invalidate');
        await this.loadDashboardStats();
      } catch (error) {
        console.error('Erreur lors de l\'actualisation des statistiques:', error);
        this.error = error.message;
      } finally {
        this.refreshing = false;
      }
    },

    // hors du cache du tableau de bord : un signalement du mobile arrive à tout moment
    async loadSignalementsOuverts() {
      try {
        const response = await axios.get('/api/signalements/compte');
        this.signalementsOuverts = response?.data?.ouverts ?? null;
      } catch (error) {
        // la tuile ne reste pas sur « ... » : elle dit que le compte manque
        console.error('Erreur lors du chargement des signalements:', error);
        this.signalementsOuverts = '—';
      }
    },

    async loadVersionInfo() {
      try {
        const response = await axios.get('/api/version');
        this.versionInfo = response.data;
      } catch (error) {
        console.error('Erreur lors du chargement de la version:', error);
      }
    },

    navigateToEpisodes() {
      this.$router.push('/episodes');
    },

    navigateToEmissions() {
      this.$router.push('/emissions');
    },

    navigateToLivresAuteurs() {
      this.$router.push('/livres-auteurs');
    },

    navigateToIdentificationCritiques() {
      this.$router.push('/identification-critiques');
    },

    navigateToBabelioTest() {
      this.$router.push('/babelio-test');
    },

    navigateToBabelioMigration() {
      this.$router.push('/babelio-migration');
    },

    navigateToBabelioControl() {
      this.$router.push('/babelio-control');
    },

    navigateToRssMonitoring() {
      this.$router.push('/rss-monitoring');
    },

    navigateToBabelioCovers() {
      this.$router.push('/babelio-migration#covers');
    },

    navigateToAjoutEmission() {
      this.$router.push('/ajout-emission');
    },
    navigateToAppliMobile() {
      this.$router.push('/applis/lmelp-mobile');
    },
    navigateToPluginCalibre() {
      this.$router.push('/applis/plugin-calibre');
    },

    navigateToCorrectionPassages() {
      this.$router.push('/correction-passages');
    },

    navigateToPgxTranscription() {
      this.$router.push('/transcription-pgx');
    },

    navigateToRemisesPap() {
      this.$router.push('/emissions-anciennes');
    },

    navigateToAdvancedSearch() {
      this.$router.push('/search');
    },

    navigateToMasquerEpisodes() {
      this.$router.push('/masquer-episodes');
    },

    navigateToCalibre() {
      this.$router.push('/calibre');
    },

    navigateToPalmares() {
      this.$router.push('/palmares');
    },

    navigateToCalibreEcarts() {
      this.$router.push('/calibre-ecarts');
    },

    navigateToOnKindle() {
      this.$router.push('/onkindle');
    },

    navigateToRecommendations() {
      this.$router.push('/recommendations');
    },

    navigateToGenerationAvis() {
      this.$router.push('/generation-avis-critiques');
    },

    navigateToDuplicates() {
      this.$router.push('/duplicates');
    },

    navigateToSignalements() {
      this.$router.push('/signalements');
    },

    navigateToOrphanedAvis() {
      this.$router.push('/avis-orphelins');
    },

    navigateToCritiques() {
      this.$router.push('/critiques');
    }
  }
};
</script>

<style scoped>
.dashboard {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.page-header {
  text-align: center;
  margin-bottom: 3rem;
  padding: 3rem 2rem;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border-radius: 12px;
  margin: -2rem -2rem 3rem -2rem;
}

.page-header h1 {
  font-size: 3rem;
  margin-bottom: 0.5rem;
  font-weight: 700;
}

.subtitle {
  font-size: 1.2rem;
  opacity: 0.9;
  font-weight: 300;
}

.dashboard-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3rem;
}

.statistics-section h2,
.functions-section h2 {
  font-size: 1.5rem;
  color: #333;
  text-align: center;
}

.statistics-header {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.75rem;
  margin-bottom: 1.5rem;
}

.statistics-header h2 {
  margin-bottom: 0;
}

.statistics-header .cache-info {
  font-size: 0.8rem;
  color: #999;
  font-style: italic;
}

.statistics-header .refresh-btn {
  padding: 0.35rem 0.9rem;
  font-size: 0.85rem;
  background: #f0f2ff;
  color: #667eea;
  border: 1px solid #c5cdf5;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}

.statistics-header .refresh-btn:hover:not(:disabled) {
  background: #e0e4ff;
}

.statistics-header .refresh-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.functions-section + .functions-section {
  border-top: 2px solid #e8eaf0;
  padding-top: 1rem;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1rem;
  margin-bottom: 2rem;
  max-width: 100%;
}

/* Limitation à 4 cartes maximum par ligne pour éviter le débordement */
@media (min-width: 1200px) {
  .stats-grid {
    grid-template-columns: repeat(4, 1fr);
    max-width: 1000px;
    margin: 0 auto 2rem auto;
  }
}

.stat-card {
  background: white;
  padding: 1.2rem;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  text-align: center;
  min-width: 0; /* Permet au contenu de rétrécir */
  text-decoration: none;
  color: inherit;
  display: block;
}

.stat-card.clickable-stat {
  cursor: pointer;
  transition: all 0.3s ease;
  border: 2px solid transparent;
}

.stat-card.clickable-stat:hover {
  transform: translateY(-4px);
  box-shadow: 0 4px 16px rgba(0,0,0,0.15);
  border-color: #667eea;
}

.stat-value {
  font-size: 2.5rem;
  font-weight: bold;
  color: #667eea;
  margin-bottom: 0.5rem;
}

.stat-label {
  font-size: 0.85rem;
  color: #666;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  line-height: 1.2;
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.functions-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 320px));
  gap: 1.5rem;
}

.functions-grid--single {
  grid-template-columns: minmax(280px, 320px);
  justify-content: start;
}

.function-card {
  background: white;
  padding: 2rem;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  text-align: center;
  position: relative;
  transition: all 0.3s ease;
}

.function-card.clickable {
  cursor: pointer;
  border: 2px solid transparent;
}

.function-card.clickable:hover {
  transform: translateY(-4px);
  box-shadow: 0 4px 16px rgba(0,0,0,0.15);
  border-color: #667eea;
}

.function-card.coming-soon {
  opacity: 0.7;
  background: #f8f9fa;
}

.function-icon {
  font-size: 3rem;
  margin-bottom: 1rem;
}

.function-icon-img {
  width: 3rem;
  height: auto;
  display: inline-block;
}

.function-card h3 {
  font-size: 1.2rem;
  margin-bottom: 1rem;
  color: #333;
}

.function-card p {
  font-size: 0.9rem;
  color: #666;
  line-height: 1.5;
  margin-bottom: 1rem;
}

.function-arrow {
  font-size: 1.5rem;
  color: #667eea;
  font-weight: bold;
}

.coming-soon-label {
  background: #ffc107;
  color: #333;
  padding: 0.25rem 0.75rem;
  border-radius: 20px;
  font-size: 0.8rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  display: inline-block;
}

.search-section {
  margin-bottom: 2rem;
  padding: 0 2rem;
}

@media (max-width: 768px) {
  .search-section {
    padding: 0 1rem;
  }
}


/* Responsive Design */
/* Règle spécifique pour gérer 5 cartes de statistiques */
@media (max-width: 1024px) and (min-width: 769px) {
  .stats-grid {
    grid-template-columns: repeat(3, 1fr);
    gap: 0.8rem;
  }

  .stat-card {
    padding: 1rem;
  }

  .stat-label {
    font-size: 0.8rem;
  }
}

@media (max-width: 768px) {
  .page-header {
    margin: -2rem -1rem 2rem -1rem;
    padding: 2rem 1rem;
  }

  .page-header h1 {
    font-size: 2.2rem;
  }

  .subtitle {
    font-size: 1rem;
  }

  .stats-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 0.75rem;
  }

  .stat-card {
    padding: 1rem;
  }

  .stat-value {
    font-size: 1.8rem;
  }

  .functions-grid {
    grid-template-columns: 1fr;
    gap: 1rem;
  }

  .function-card {
    padding: 1.5rem;
  }

  .dashboard-content {
    gap: 2rem;
  }
}

.version-footer {
  text-align: center;
  padding: 1rem 0;
  margin-top: 2rem;
  border-top: 1px solid #eee;
  font-size: 0.8rem;
}

.version-link {
  color: #999;
  text-decoration: none;
  font-family: monospace;
}

.version-link:hover {
  color: #667eea;
  text-decoration: underline;
}

@media (max-width: 480px) {
  .page-header h1 {
    font-size: 1.8rem;
  }

  .stats-grid {
    grid-template-columns: 1fr;
  }

  .stat-value {
    font-size: 1.5rem;
  }
}
</style>
