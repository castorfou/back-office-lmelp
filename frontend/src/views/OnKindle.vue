<template>
  <div class="onkindle-page">
    <!-- Navigation -->
    <Navigation pageTitle="OnKindle" />

    <!-- Chargement -->
    <div v-if="loading" class="loading" data-test="loading">
      <p>Chargement...</p>
    </div>

    <!-- Calibre non disponible -->
    <div v-else-if="calibreUnavailable" class="unavailable-message">
      <div class="unavailable-card">
        <div class="icon">⚠️</div>
        <h2>Calibre non disponible</h2>
        <p>Le service Calibre n'est pas configuré ou accessible.</p>
      </div>
    </div>

    <!-- Erreur -->
    <div v-else-if="error" class="error-message" data-test="error">
      <strong>Erreur:</strong> {{ error }}
    </div>

    <!-- Contenu -->
    <div v-else class="onkindle-content">
      <div class="onkindle-header">
        <h1>Livres OnKindle</h1>
        <span class="total-count">{{ books.length }} livre{{ books.length > 1 ? 's' : '' }}</span>
        <span class="cache-info">Mise en cache 5 min</span>
        <button
          class="refresh-btn"
          data-test="refresh-button"
          :disabled="refreshing"
          @click="refreshData"
        >{{ refreshing ? 'Actualisation…' : 'Actualiser' }}</button>
      </div>

      <!-- Tableau -->
      <div v-if="books.length > 0" class="palmares-table-container">
        <table class="palmares-table">
          <thead>
            <tr>
              <th
                class="col-auteur sort-header"
                :class="{ 'sort-active': sortKey === 'auteur' }"
                data-test="sort-auteur"
                @click="sortBy('auteur')"
              >
                Auteur <span class="sort-icon">{{ sortKey === 'auteur' ? (sortDir === 'asc' ? '▲' : '▼') : '⇅' }}</span>
              </th>
              <th
                class="col-titre sort-header"
                :class="{ 'sort-active': sortKey === 'titre' }"
                data-test="sort-titre"
                @click="sortBy('titre')"
              >
                Titre <span class="sort-icon">{{ sortKey === 'titre' ? (sortDir === 'asc' ? '▲' : '▼') : '⇅' }}</span>
              </th>
              <th
                class="col-note sort-header"
                :class="{ 'sort-active': sortKey === 'note' }"
                data-test="sort-note"
                @click="sortBy('note')"
              >
                Note <span class="sort-icon">{{ sortKey === 'note' ? (sortDir === 'asc' ? '▲' : '▼') : '⇅' }}</span>
              </th>
              <th
                class="col-score sort-header"
                :class="{ 'sort-active': sortKey === 'score' }"
                data-test="sort-score"
                @click="sortBy('score')"
              >
                Reco
                <span v-if="recommendationsLoading" data-test="reco-loading" class="sort-icon">…</span>
                <span v-else class="sort-icon">{{ sortKey === 'score' ? (sortDir === 'asc' ? '▲' : '▼') : '⇅' }}</span>
              </th>
              <th class="col-lecture">Lecture</th>
              <th class="col-babelio">Babelio</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="book in sortedBooks"
              :key="book.calibre_id"
              data-test="onkindle-row"
              class="palmares-row"
            >
              <!-- Auteur -->
              <td class="col-auteur">
                <router-link
                  v-if="book.auteur_id"
                  :to="`/auteur/${book.auteur_id}`"
                  data-test="auteur-link"
                  class="author-link"
                >{{ book.auteurs && book.auteurs[0] || '' }}</router-link>
                <span v-else data-test="auteur-plain" class="auteur-plain">{{ book.auteurs && book.auteurs[0] || '' }}</span>
              </td>

              <!-- Titre -->
              <td class="col-titre">
                <PassageBouton :passages-livre="passagesDe(book.mongo_livre_id)" />
                <router-link
                  v-if="book.mongo_livre_id"
                  :to="`/livre/${book.mongo_livre_id}`"
                  data-test="titre-link"
                  class="book-link"
                ><strong>{{ book.titre }}</strong></router-link>
                <strong v-else data-test="titre-plain" class="titre-plain">{{ book.titre }}</strong>
              </td>

              <!-- Note -->
              <td class="col-note">
                <span
                  v-if="book.note_moyenne != null"
                  class="note-badge"
                  :class="noteClass(book.note_moyenne)"
                  data-test="note-badge"
                >
                  {{ book.note_moyenne.toFixed(1) }}
                </span>
                <span v-else class="note-missing" data-test="note-missing">-</span>
              </td>

              <!-- Reco -->
              <td class="col-score">
                <span
                  v-if="book.mongo_livre_id != null && recommendationsByLivreId[book.mongo_livre_id] != null"
                  class="score-badge"
                  :class="recoClass(recommendationsByLivreId[book.mongo_livre_id])"
                  data-test="reco-badge"
                >
                  {{ recommendationsByLivreId[book.mongo_livre_id].toFixed(2) }}
                </span>
                <span v-else class="note-missing" data-test="reco-missing">-</span>
              </td>

              <!-- Lecture (KOReader) -->
              <td class="col-lecture">
                <span
                  v-if="lectureDisplay(book).type === 'complete'"
                  class="lecture-tooltip-wrapper"
                  data-test="lecture-badge"
                  data-test-status="complete"
                >
                  <span class="lecture-icon-complete">✅</span>
                  <span class="lecture-tooltip-content">
                    Début : {{ formatDate(book.ko_date_started) }}<br>
                    Fin : {{ formatDate(book.ko_date_finished) }}
                  </span>
                </span>
                <span
                  v-else-if="lectureDisplay(book).type === 'progress'"
                  class="lecture-tooltip-wrapper"
                  data-test="lecture-badge"
                  data-test-status="progress"
                >
                  <span class="lecture-percent">{{ lectureDisplay(book).percent }}%</span>
                  <span class="lecture-tooltip-content">
                    Début : {{ formatDate(book.ko_date_started) }}<br>
                    Fin : -
                  </span>
                </span>
                <span v-else data-test="lecture-missing"></span>
              </td>

              <!-- Babelio -->
              <td class="col-babelio">
                <a
                  v-if="book.url_babelio"
                  :href="book.url_babelio"
                  target="_blank"
                  rel="noopener noreferrer"
                  data-test="babelio-link"
                  class="babelio-icon-link"
                  title="Voir sur Babelio"
                >
                  <img
                    src="@/assets/babelio-symbol-liaison.svg"
                    alt="Babelio"
                    class="babelio-icon"
                  />
                </a>
                <span v-else data-test="babelio-missing" class="babelio-missing">-</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Aucun livre -->
      <div v-else class="no-books">
        <p>Aucun livre avec le tag "onkindle" dans Calibre.</p>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios';
import Navigation from '../components/Navigation.vue';
import PassageBouton from '../components/PassageBouton.vue';
import { passagesLivresMixin } from '../utils/passagesLivres.js';

export default {
  name: 'OnKindle',

  components: {
    Navigation,
    PassageBouton,
  },

  mixins: [passagesLivresMixin],

  data() {
    return {
      loading: true,
      error: null,
      calibreUnavailable: false,
      books: [],
      recommendations: [],
      recommendationsLoading: false,
      sortKey: 'score',
      sortDir: 'desc',
      refreshing: false,
    };
  },

  created() {
    const { sort, dir } = this.$route.query;
    if (sort && ['titre', 'auteur', 'note', 'score'].includes(sort)) {
      this.sortKey = sort;
    }
    if (dir && ['asc', 'desc'].includes(dir)) {
      this.sortDir = dir;
    }
  },

  computed: {
    recommendationsByLivreId() {
      const map = {};
      for (const item of this.recommendations) {
        map[item.livre_id] = item.score_hybride;
      }
      return map;
    },

    sortedBooks() {
      const sorted = [...this.books];
      sorted.sort((a, b) => {
        if (this.sortKey === 'score') {
          const scoreA = a.mongo_livre_id != null
            ? (this.recommendationsByLivreId[a.mongo_livre_id] ?? null)
            : null;
          const scoreB = b.mongo_livre_id != null
            ? (this.recommendationsByLivreId[b.mongo_livre_id] ?? null)
            : null;
          // Null always last regardless of direction
          if (scoreA === null && scoreB === null) {
            // Secondary sort by titre for deterministic order
            return (a.titre || '').localeCompare(b.titre || '', 'fr', { sensitivity: 'base' });
          }
          if (scoreA === null) return 1;
          if (scoreB === null) return -1;
          if (scoreA < scoreB) return this.sortDir === 'asc' ? -1 : 1;
          if (scoreA > scoreB) return this.sortDir === 'asc' ? 1 : -1;
          return 0;
        }
        if (this.sortKey === 'note') {
          const valA = a.note_moyenne ?? -Infinity;
          const valB = b.note_moyenne ?? -Infinity;
          if (valA < valB) return this.sortDir === 'asc' ? -1 : 1;
          if (valA > valB) return this.sortDir === 'asc' ? 1 : -1;
          return 0;
        }
        const strA = this.sortKey === 'titre'
          ? (a.titre || '')
          : ((a.auteurs && a.auteurs[0]) || '');
        const strB = this.sortKey === 'titre'
          ? (b.titre || '')
          : ((b.auteurs && b.auteurs[0]) || '');
        const cmp = strA.localeCompare(strB, 'fr', { sensitivity: 'base' });
        return this.sortDir === 'asc' ? cmp : -cmp;
      });
      return sorted;
    },
  },

  async mounted() {
    await this.loadOnKindleBooks();
    this.loadRecommendations(); // intentionally not awaited — loads in background
  },

  methods: {
    async sortBy(key) {
      if (this.sortKey === key) {
        this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        this.sortKey = key;
        this.sortDir = (key === 'note' || key === 'score') ? 'desc' : 'asc';
      }
      await this.$router.replace({
        query: { sort: this.sortKey, dir: this.sortDir },
      });
    },

    async refreshData() {
      this.refreshing = true;
      this.error = null;
      try {
        await axios.post('/api/calibre/cache/invalidate');
        await this.loadOnKindleBooks();
      } catch (err) {
        this.error = err.message || 'Erreur lors de l\'actualisation';
      } finally {
        this.refreshing = false;
      }
    },

    async loadOnKindleBooks() {
      try {
        this.loading = true;
        this.error = null;
        this.calibreUnavailable = false;

        const response = await axios.get('/api/calibre/onkindle');
        this.books = response.data.books || [];
        // Un livre hors base (mongo_livre_id null) n'a pas de Passage : ignoré
        this.chargerPassagesLivres(this.books.map((b) => b.mongo_livre_id));
      } catch (err) {
        if (err.response && err.response.status === 503) {
          this.calibreUnavailable = true;
        } else {
          this.error = err.message || 'Erreur lors du chargement des livres Calibre';
        }
      } finally {
        this.loading = false;
      }
    },

    async loadRecommendations() {
      this.recommendationsLoading = true;
      try {
        const response = await axios.get('/api/recommendations/me', {
          params: { top_n: 1000, min_critiques: 1 },
          timeout: 60000,
        });
        this.recommendations = response.data || [];
      } catch {
        // Graceful degradation: show "-" for all reco scores
        this.recommendations = [];
      } finally {
        this.recommendationsLoading = false;
      }
    },

    noteClass(note) {
      if (note >= 9) return 'note-excellent';
      if (note >= 7) return 'note-good';
      if (note >= 5) return 'note-average';
      return 'note-poor';
    },

    recoClass(score) {
      if (score >= 8) return 'score-high';
      if (score >= 6) return 'score-medium';
      return 'score-low';
    },

    lectureDisplay(book) {
      if (book.ko_status === 'complete') {
        return { type: 'complete' };
      }
      if (book.ko_status != null && book.ko_progress != null) {
        return { type: 'progress', percent: Math.round(book.ko_progress * 100) };
      }
      return { type: 'none' };
    },

    formatDate(isoString) {
      if (!isoString) return '-';
      const date = new Date(isoString);
      if (isNaN(date.getTime())) return '-';
      return date.toLocaleDateString('fr-FR');
    },
  },
};
</script>

<style scoped>
.onkindle-page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 2rem 2rem;
}

.loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1rem;
  padding: 3rem;
  color: #888;
}

.unavailable-message {
  display: flex;
  justify-content: center;
  padding: 3rem 0;
}

.unavailable-card {
  background: white;
  padding: 3rem;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  text-align: center;
  max-width: 600px;
}

.unavailable-card .icon {
  font-size: 4rem;
  margin-bottom: 1rem;
}

.error-message {
  background: #fee;
  border: 1px solid #fcc;
  padding: 1rem;
  border-radius: 8px;
  margin-bottom: 2rem;
  color: #c33;
}

.onkindle-header {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.onkindle-header h1 {
  font-size: 1.5rem;
  color: #333;
  margin: 0;
}

.total-count {
  background: #f0f2ff;
  color: #667eea;
  padding: 0.4rem 1rem;
  border-radius: 20px;
  font-size: 0.9rem;
  font-weight: 500;
}

.cache-info {
  font-size: 0.8rem;
  color: #999;
  font-style: italic;
  margin-left: auto;
}

.refresh-btn {
  padding: 0.35rem 0.9rem;
  font-size: 0.85rem;
  background: #f0f2ff;
  color: #667eea;
  border: 1px solid #c5cdf5;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}

.refresh-btn:hover:not(:disabled) {
  background: #e0e4ff;
}

.refresh-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

/* Sort headers */
.sort-header {
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
}

.sort-header:hover {
  background: #eef0f5;
}

.sort-active {
  color: #667eea;
}

.sort-icon {
  font-size: 0.75rem;
  margin-left: 0.3rem;
  opacity: 0.6;
}

.sort-active .sort-icon {
  opacity: 1;
}

/* Table */
.palmares-table-container {
  overflow-x: auto;
}

.palmares-table {
  width: 100%;
  border-collapse: collapse;
  background: white;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.palmares-table thead {
  background: #f8f9fa;
}

.palmares-table th {
  padding: 0.8rem 1rem;
  text-align: left;
  font-weight: 600;
  color: #555;
  font-size: 0.85rem;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  border-bottom: 2px solid #e0e0e0;
}

.palmares-table td {
  padding: 0.7rem 1rem;
  border-bottom: 1px solid #f0f0f0;
  vertical-align: middle;
}

.palmares-row:hover {
  background: #f8f9ff;
}

/* Columns */
.col-auteur {
  min-width: 150px;
}

.col-titre {
  min-width: 200px;
}

.col-note {
  width: 70px;
  text-align: center;
}

.col-score {
  width: 80px;
  text-align: center;
}

.col-babelio {
  width: 80px;
  text-align: center;
}

.col-lecture {
  width: 90px;
  text-align: center;
}

/* Links — style Emissions */
.author-link,
.book-link {
  color: #0066cc;
  text-decoration: none;
}

.author-link:hover,
.book-link:hover {
  text-decoration: underline;
}

.auteur-plain,
.titre-plain {
  color: #444;
}

/* Note badges */
.note-badge {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 8px;
  font-weight: 700;
  font-size: 0.85rem;
  color: white;
  min-width: 35px;
  text-align: center;
}

.note-excellent {
  background-color: #00C851;
}

.note-good {
  background-color: #8BC34A;
}

.note-average {
  background-color: #CDDC39;
  color: #333;
}

.note-poor {
  background-color: #F44336;
}

.note-missing,
.babelio-missing {
  color: #ccc;
}

/* Score badges (same as Recommendations.vue) */
.score-badge {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 12px;
  font-weight: 600;
  font-size: 0.85rem;
}

.score-high {
  background: #d4edda;
  color: #155724;
}

.score-medium {
  background: #fff3cd;
  color: #856404;
}

.score-low {
  background: #f8f9fa;
  color: #666;
}

/* Babelio icon */
.babelio-icon-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  opacity: 0.85;
  transition: opacity 0.2s, transform 0.2s;
}

.babelio-icon-link:hover {
  opacity: 1;
  transform: scale(1.1);
}

.babelio-icon {
  width: 24px;
  height: 24px;
  border-radius: 4px;
}

/* Lecture (KOReader) */
.lecture-icon-complete {
  font-size: 1.1rem;
}

.lecture-percent {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 12px;
  font-weight: 600;
  font-size: 0.85rem;
  background: #e7f0ff;
  color: #3366cc;
}

.lecture-tooltip-wrapper {
  position: relative;
  display: inline-block;
  cursor: default;
}

.lecture-tooltip-content {
  visibility: hidden;
  opacity: 0;
  position: absolute;
  bottom: 125%;
  left: 50%;
  transform: translateX(-50%);
  background: #333;
  color: white;
  padding: 0.5rem 0.75rem;
  border-radius: 6px;
  font-size: 0.75rem;
  white-space: nowrap;
  z-index: 10;
  transition: opacity 0.15s ease, visibility 0.15s ease;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
}

.lecture-tooltip-content::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  transform: translateX(-50%);
  border: 5px solid transparent;
  border-top-color: #333;
}

.lecture-tooltip-wrapper:hover .lecture-tooltip-content {
  visibility: visible;
  opacity: 1;
}

.no-books {
  text-align: center;
  padding: 3rem;
  color: #666;
  background: white;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}
</style>
