/**
 * Service API pour communiquer avec le backend FastAPI
 */

import axios from 'axios';

// Configuration axios
const api = axios.create({
  baseURL: '/api',
  timeout: 30000, // 30 secondes par défaut (suffisant pour la plupart des opérations)
  headers: {
    'Content-Type': 'application/json',
  },
});

// Timeout étendu pour les opérations longues (extraction/validation de livres)
const EXTENDED_TIMEOUT = 240000; // 240 secondes (4 minutes)

// Timeout pour auto-conversion emissions (peut traiter de nombreux épisodes)
const EMISSIONS_TIMEOUT = 600000; // 600 secondes (10 minutes)

// Intercepteur pour gérer les erreurs globalement
api.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('Erreur API:', error);

    if (error.code === 'ECONNABORTED') {
      throw new Error('Timeout: La requête a pris trop de temps');
    }

    if (error.response) {
      // Erreur avec réponse du serveur
      throw new Error(error.response.data.detail || 'Erreur serveur');
    } else if (error.request) {
      // Erreur réseau
      throw new Error('Erreur réseau: Impossible de contacter le serveur');
    } else {
      // Autre erreur
      throw new Error('Erreur inconnue');
    }
  }
);

/**
 * Service pour la gestion des statistiques
 */
export const statisticsService = {
  /**
   * Récupère les statistiques générales de l'application
   * @returns {Promise<Object>} Statistiques
   */
  async getStatistics() {
    const response = await api.get('/statistics');
    return response.data;
  },
};

/**
 * Service pour la gestion des livres/auteurs extraits des avis critiques
 */
export const livresAuteursService = {
  /**
   * Récupère la liste des livres/auteurs extraits des avis critiques
   * @param {Object} params - Paramètres optionnels (limit, episode_oid, etc.)
   * @returns {Promise<Array>} Liste des livres avec métadonnées
   */
  async getLivresAuteurs(params = {}) {
    // Utiliser un timeout étendu pour permettre l'extraction et la validation initiale
    // qui peut prendre plus de 60s pour un épisode avec plusieurs livres
    const response = await api.get('/livres-auteurs', {
      params,
      timeout: EXTENDED_TIMEOUT
    });
    return response.data;
  },

  /**
   * Récupère les épisodes qui ont des avis critiques
   * @returns {Promise<Array>} Liste des épisodes avec avis critiques
   */
  async getEpisodesWithReviews() {
    const response = await api.get('/episodes-with-reviews');
    return response.data;
  },

  // ========== NOUVEAUX ENDPOINTS POUR ISSUE #66 ==========

  /**
   * Récupère les statistiques pour la gestion des collections
   * @returns {Promise<Object>} Statistiques des collections
   */
  async getCollectionsStatistics() {
    const response = await api.get('/livres-auteurs/statistics');
    return response.data;
  },

  /**
   * Lance le traitement automatique des livres verified
   * @param {string} [cacheId] - Si fourni (Issue #282), cible ce livre précis
   *   au lieu de traiter tous les livres verified en masse
   * @returns {Promise<Object>} Résultats du traitement automatique
   */
  async autoProcessVerifiedBooks(cacheId) {
    const response = await api.post('/livres-auteurs/auto-process-verified', {
      cache_id: cacheId || null
    });
    return response.data;
  },

  /**
   * Récupère les livres par statut de validation
   * @param {string} status - Statut de validation (verified, suggested, not_found)
   * @returns {Promise<Array>} Liste des livres avec le statut demandé
   */
  async getBooksByValidationStatus(status) {
    const response = await api.get(`/livres-auteurs/books/${status}`);
    return response.data;
  },

  /**
   * Valide manuellement une suggestion d'auteur/livre
   * @param {Object} bookData - Données du livre avec corrections utilisateur
   * @returns {Promise<Object>} Résultat de la validation
   */
  async validateSuggestion(bookData) {
    const response = await api.post('/livres-auteurs/validate-suggestion', bookData);
    return response.data;
  },


  /**
   * Récupère tous les auteurs de la collection
   * @returns {Promise<Array>} Liste de tous les auteurs
   */
  async getAllAuthors() {
    const response = await api.get('/authors');
    return response.data;
  },

  /**
   * Récupère tous les livres de la collection
   * @returns {Promise<Array>} Liste de tous les livres
   */
  async getAllBooks() {
    const response = await api.get('/books');
    return response.data;
  },

  /**
   * Envoie les résultats de validation biblio du frontend au backend
   * @param {Object} validationData - Données de validation des livres
   * @returns {Promise<Object>} Résultat de l'opération
   */
  async setValidationResults(validationData) {
    // Utiliser un timeout étendu pour permettre le traitement complet de la validation
    // qui peut inclure l'enrichissement Babelio et l'insertion en base
    const response = await api.post('/set-validation-results', validationData, {
      timeout: EXTENDED_TIMEOUT
    });
    return response.data;
  },

  /**
   * Supprime toutes les entrées de cache pour un épisode donné
   * @param {string} episodeOid - ID de l'épisode dont on veut supprimer le cache
   * @returns {Promise<Object>} Nombre de documents supprimés
   */
  async deleteCacheByEpisode(episodeOid) {
    const response = await api.delete(`/livres-auteurs/cache/episode/${episodeOid}`);
    return response.data;
  },

  /**
   * Écarte un titre d'un épisode : « Supprimer » de la validation Babelio.
   * Fonctionne aussi pour un livre pas encore enregistré en cache (Issue #380).
   * @param {string} episodeOid - ID de l'épisode
   * @param {string} titre - Titre tel qu'écrit dans le résumé
   * @param {string} auteur - Auteur tel qu'écrit dans le résumé
   * @returns {Promise<Object>} Registre à jour {livres_ecartes: [...]}
   */
  async rouvrirLivre(cacheId) {
    const response = await api.post('/livres-auteurs/rouvrir', { cache_id: cacheId });
    return response.data;
  },

  async ecarterLivreEpisode(episodeOid, titre, auteur) {
    const response = await api.post('/livres-auteurs/ecarter', {
      episode_oid: episodeOid,
      titre,
      auteur,
    });
    return response.data;
  },
};

/**
 * Service pour la gestion des épisodes
 */
export const episodeService = {
  /**
   * Récupère tous les épisodes
   * @returns {Promise<Array>} Liste des épisodes
   */
  async getAllEpisodes() {
    const response = await api.get('/episodes');
    return response.data;
  },

  /**
   * Récupère un épisode par son ID
   * @param {string} episodeId - ID de l'épisode
   * @returns {Promise<Object>} Détails de l'épisode
   */
  async getEpisodeById(episodeId) {
    const response = await api.get(`/episodes/${episodeId}`);
    return response.data;
  },

  /**
   * Met à jour la description corrigée d'un épisode
   * @param {string} episodeId - ID de l'épisode
   * @param {string} descriptionCorrigee - Nouvelle description
   * @returns {Promise<Object>} Résultat de la mise à jour
   */
  async updateEpisodeDescription(episodeId, descriptionCorrigee) {
    const response = await api.put(`/episodes/${episodeId}`, descriptionCorrigee, {
      headers: {
        'Content-Type': 'text/plain',
      },
    });
    return response.data;
  },

  /**
   * Met à jour le titre corrigé d'un épisode
   * @param {string} episodeId - ID de l'épisode
   * @param {string} titreCorrige - Nouveau titre
   * @returns {Promise<Object>} Résultat de la mise à jour
   */
  async updateEpisodeTitle(episodeId, titreCorrige) {
    const response = await api.put(`/episodes/${episodeId}/title`, titreCorrige, {
      headers: {
        'Content-Type': 'text/plain',
      },
    });
    return response.data;
  },

  // ========== NOUVEAUX ENDPOINTS POUR ISSUE #107 ==========

  /**
   * Récupère tous les épisodes y compris les masqués
   * @returns {Promise<Array>} Liste de tous les épisodes (masqués et visibles)
   */
  async getAllEpisodesIncludingMasked() {
    const response = await api.get('/episodes/all');
    return response.data;
  },

  /**
   * Met à jour le statut masked d'un épisode
   * @param {string} episodeId - ID de l'épisode
   * @param {boolean} masked - Nouveau statut masked (true = masqué, false = visible)
   * @returns {Promise<Object>} Résultat de la mise à jour
   */
  async updateEpisodeMaskedStatus(episodeId, masked) {
    const response = await api.patch(`/episodes/${episodeId}/masked`, { masked });
    return response.data;
  },

  /**
   * Récupère automatiquement l'URL de la page RadioFrance de l'épisode
   * @param {string} episodeId - ID de l'épisode
   * @returns {Promise<Object>} Objet contenant l'URL de la page RadioFrance
   */
  async fetchEpisodePageUrl(episodeId) {
    const response = await api.post(`/episodes/${episodeId}/fetch-page-url`);
    return response.data;
  },
};

/**
 * Service pour la recherche textuelle multi-entités
 */
export const searchService = {
  /**
   * Effectue une recherche textuelle dans toutes les entités
   * @param {string} query - Terme de recherche (minimum 3 caractères)
   * @param {number} limit - Nombre maximum de résultats par catégorie (optionnel)
   * @returns {Promise<Object>} Résultats de recherche structurés par catégorie
   */
  async search(query, limit = 10) {
    if (!query || query.trim().length < 3) {
      throw new Error('La recherche nécessite au moins 3 caractères');
    }

    const params = { q: query.trim() };
    if (limit && limit !== 10) {
      params.limit = limit;
    }

    const response = await api.get('/search', { params });
    return response.data;
  },

  /**
   * Effectue une recherche avancée avec filtres et pagination
   * @param {string} query - Terme de recherche (minimum 3 caractères)
   * @param {Array<string>} entities - Liste des entités à rechercher (auteurs, livres, editeurs, episodes)
   * @param {number} page - Numéro de page (commence à 1)
   * @param {number} limit - Nombre de résultats par page (max 100)
   * @returns {Promise<Object>} Résultats de recherche avec pagination
   */
  async advancedSearch(query, entities = [], page = 1, limit = 20) {
    if (!query || query.trim().length < 3) {
      throw new Error('La recherche nécessite au moins 3 caractères');
    }

    const params = { q: query.trim(), page, limit };

    // Ajouter le paramètre entities si spécifié
    if (entities && entities.length > 0) {
      params.entities = entities.join(',');
    }

    const response = await api.get('/advanced-search', { params });
    return response.data;
  },
};

/**
 * Service pour la vérification Babelio
 */
export const babelioService = {
  /**
   * Vérifie un auteur via l'API Babelio
   * @param {string} name - Nom de l'auteur
   * @returns {Promise<Object>} Résultat de vérification Babelio
   */
  async verifyAuthor(name) {
    const response = await api.post('/verify-babelio', {
      type: 'author',
      name: name,
    }, { timeout: EXTENDED_TIMEOUT });
    return response.data;
  },

  /**
   * Vérifie un livre via l'API Babelio
   * @param {string} title - Titre du livre
   * @param {string} author - Auteur du livre (optionnel)
   * @returns {Promise<Object>} Résultat de vérification Babelio
   */
  async verifyBook(title, author = null) {
    const response = await api.post('/verify-babelio', {
      type: 'book',
      title: title,
      author: author,
    }, { timeout: EXTENDED_TIMEOUT });
    return response.data;
  },

  /**
   * Vérifie un éditeur via l'API Babelio
   * @param {string} name - Nom de l'éditeur
   * @returns {Promise<Object>} Résultat de vérification Babelio
   */
  async verifyPublisher(name) {
    const response = await api.post('/verify-babelio', {
      type: 'publisher',
      name: name
    }, { timeout: EXTENDED_TIMEOUT });
    return response.data;
  },
};

/**
 * Service de recherche fuzzy pour les épisodes
 */
export const fuzzySearchService = {
  /**
   * Recherche fuzzy dans un épisode spécifique
   * @param {string} episodeId - ID de l'épisode
   * @param {Object} searchTerms - Termes de recherche {author, title}
   * @returns {Promise<Object>} Résultat de recherche fuzzy
   */
  async searchEpisode(episodeId, searchTerms) {
    if (!episodeId || !searchTerms) {
      return {
        found_suggestions: false,
        titleMatches: [],
        authorMatches: []
      };
    }

    try {
      const response = await api.post('/fuzzy-search-episode', {
        episode_id: episodeId,
        query_title: searchTerms.title || '',
        query_author: searchTerms.author || ''
      });

      // Transform API response to expected format
      const data = response.data;
      return {
        found_suggestions: data.found_suggestions || false,
        titleMatches: data.title_matches || [],
        authorMatches: data.author_matches || []
      };
    } catch (error) {
      console.warn('Fuzzy search failed:', error.message);
      return {
        found_suggestions: false,
        titleMatches: [],
        authorMatches: []
      };
    }
  }
};

/**
 * Service pour la gestion de la bibliothèque Calibre
 */
export const calibreService = {
  /**
   * Récupère le statut de l'intégration Calibre
   * @returns {Promise<Object>} Statut Calibre (available, library_path, total_books, etc.)
   */
  async getStatus() {
    const response = await api.get('/calibre/status');
    return response.data;
  },

  /**
   * Récupère la liste des livres de la bibliothèque Calibre
   * @param {Object} params - Paramètres de requête (limit, offset, read_filter, search, etc.)
   * @returns {Promise<Object>} Liste paginée de livres avec total
   */
  async getBooks(params = {}) {
    const response = await api.get('/calibre/books', { params });
    return response.data;
  },

  /**
   * Récupère les statistiques de la bibliothèque Calibre
   * @returns {Promise<Object>} Statistiques (total_books, books_with_isbn, books_read, etc.)
   */
  async getStatistics() {
    const response = await api.get('/calibre/statistics');
    return response.data;
  },

  /**
   * Récupère les détails d'un livre par son ID
   * @param {number} bookId - ID du livre dans Calibre
   * @returns {Promise<Object>} Détails complets du livre
   */
  async getBook(bookId) {
    const response = await api.get(`/calibre/books/${bookId}`);
    return response.data;
  },

  /**
   * Récupère la liste des auteurs
   * @param {Object} params - Paramètres de requête (limit, offset)
   * @returns {Promise<Array>} Liste des auteurs
   */
  async getAuthors(params = {}) {
    const response = await api.get('/calibre/authors', { params });
    return response.data;
  },

  /**
   * Récupère les livres Calibre tagués 'onkindle', enrichis avec les données MongoDB
   * @returns {Promise<Object>} { books: Array, total: number }
   */
  async getOnKindleBooks() {
    const response = await api.get('/calibre/onkindle');
    return response.data;
  }
};

/**
 * Service pour la gestion des émissions
 */
export const emissionsService = {
  /**
   * Récupère toutes les émissions
   * Déclenche auto-conversion à chaque chargement
   * @returns {Promise<Array>} Liste des émissions avec données enrichies
   */
  async getAllEmissions() {
    const response = await api.get('/emissions', {
      timeout: EMISSIONS_TIMEOUT  // Auto-conversion systématique peut traiter de nombreux épisodes
    });
    return response.data;
  },

  /**
   * Récupère les détails complets d'une émission par ID
   * @param {string} emissionId - ID de l'émission
   * @returns {Promise<Object>} Détails complets (episode, books, critiques, summary)
   */
  async getEmissionDetails(emissionId) {
    const response = await api.get(`/emissions/${emissionId}/details`);
    return response.data;
  },

  /**
   * Récupère les détails complets d'une émission par date
   * @param {string} dateStr - Date au format YYYYMMDD (ex: "20251212")
   * @returns {Promise<Object>} Détails complets (episode, books, critiques, summary)
   */
  async getEmissionByDate(dateStr) {
    const response = await api.get(`/emissions/by-date/${dateStr}`);
    return response.data;
  },

  /**
   * Déclenche manuellement l'auto-conversion episodes → emissions
   * @returns {Promise<Object>} Statistiques de conversion
   */
  async autoConvertEpisodes() {
    const response = await api.post('/emissions/auto-convert', null, {
      timeout: EMISSIONS_TIMEOUT  // Peut traiter de nombreux épisodes
    });
    return response.data;
  },
};

/**
 * Service pour la génération d'avis critiques en 2 phases LLM
 */
export const avisCritiquesService = {
  /**
   * Récupère la liste des épisodes sans avis critiques
   * @returns {Promise<Array>} Liste des épisodes avec transcription mais sans avis
   */
  async getEpisodesSansAvis() {
    const response = await api.get('/episodes-sans-avis-critiques');
    return response.data;
  },

  /**
   * Génère un avis critique en 2 phases LLM
   * @param {Object} data - Données de génération {episode_id}
   * @returns {Promise<Object>} Résultat de génération (summary, metadata, corrections)
   */
  async generateAvisCritiques(data) {
    const response = await api.post('/avis-critiques/generate', data, {
      timeout: 180000  // 3 minutes
    });
    return response.data;
  },

  /**
   * Sauvegarde un avis critique dans MongoDB
   * @param {Object} data - Données à sauvegarder {episode_id, summary, summary_phase1, metadata}
   * @returns {Promise<Object>} Résultat de sauvegarde
   */
  async saveAvisCritiques(data) {
    const response = await api.post('/avis-critiques/save', data);
    return response.data;
  },

  /**
   * Récupère la liste des épisodes qui ont des avis critiques
   * @returns {Promise<Array>} Liste des épisodes avec summary
   */
  async getEpisodesWithSummaries() {
    const response = await api.get('/episodes-with-summaries');
    return response.data;
  },

  /**
   * Récupère le summary existant pour un épisode
   * @param {string} episodeId - ID de l'épisode
   * @returns {Promise<Object>} Summary, metadata et timestamps
   */
  async getSummaryByEpisode(episodeId) {
    const response = await api.get(`/avis-critiques/by-episode/${episodeId}`);
    return response.data;
  }
};

/**
 * Service pour la gestion des avis structurés
 */
export const avisService = {
  /**
   * Récupère les avis d'une émission
   * @param {string} emissionId - ID de l'émission
   * @returns {Promise<Object>} Liste des avis {avis: [...]}
   */
  async getAvisByEmission(emissionId) {
    const response = await api.get(`/avis/by-emission/${emissionId}`);
    return response.data;
  },

  /**
   * Récupère les avis d'un livre
   * @param {string} livreId - ID du livre
   * @returns {Promise<Object>} Liste des avis {avis: [...]}
   */
  async getAvisByLivre(livreId) {
    const response = await api.get(`/avis/by-livre/${livreId}`);
    return response.data;
  },

  /**
   * Extrait les avis depuis le summary d'une émission
   * @param {string} emissionId - ID de l'émission
   * @returns {Promise<Object>} Résultat de l'extraction
   */
  async extractAvis(emissionId) {
    const response = await api.post(`/avis/extract/${emissionId}`);
    return response.data;
  },

  /**
   * Écarte un titre du résumé qui n'est pas un livre (Issue #380)
   * @param {string} emissionId - ID de l'émission
   * @param {string} titre - Titre tel qu'écrit dans le résumé
   * @param {string} auteur - Auteur tel qu'écrit dans le résumé
   * @returns {Promise<Object>} Registre à jour {livres_ecartes: [...]}
   */
  async ecarterLivre(emissionId, titre, auteur) {
    const response = await api.post(`/emissions/${emissionId}/livres-ecartes`, { titre, auteur });
    return response.data;
  },

  /**
   * Rétablit un titre écarté (Issue #380)
   * @param {string} emissionId - ID de l'émission
   * @param {string} titre - Titre écarté
   * @returns {Promise<Object>} Registre à jour {livres_ecartes: [...]}
   */
  async retablirLivre(emissionId, titre) {
    const response = await api.delete(`/emissions/${emissionId}/livres-ecartes`, { params: { titre } });
    return response.data;
  },

  /**
   * Retire de l'épisode des livres que le résumé ne cite pas (Issue #508)
   * @param {string} emissionId - ID de l'émission
   * @param {string[]} livreOids - IDs des livres listés par la bannière
   * @returns {Promise<Object>} Rapport {livres_supprimes, livres_delies, auteurs_supprimes, ignores, ...}
   */
  async retirerLivresOrphelins(emissionId, livreOids) {
    const response = await api.post(`/emissions/${emissionId}/livres-orphelins/retirer`, {
      livre_oids: livreOids,
    });
    return response.data;
  },

  /**
   * Met à jour un avis (résolution manuelle d'entité)
   * @param {string} avisId - ID de l'avis
   * @param {Object} data - Données à mettre à jour
   * @returns {Promise<Object>} Résultat de la mise à jour
   */
  async updateAvis(avisId, data) {
    const response = await api.put(`/avis/${avisId}`, data);
    return response.data;
  },

  /**
   * Supprime un avis
   * @param {string} avisId - ID de l'avis
   * @returns {Promise<Object>} Résultat de la suppression
   */
  async deleteAvis(avisId) {
    const response = await api.delete(`/avis/${avisId}`);
    return response.data;
  },

  /**
   * Récupère les statistiques des avis
   * @returns {Promise<Object>} Statistiques
   */
  async getStats() {
    const response = await api.get('/stats/avis');
    return response.data;
  },

  /**
   * Fusionne deux livres identifiés comme doublons probables
   * @param {string} urlBabelio - URL Babelio du groupe (données officielles)
   * @param {string[]} bookIds - IDs des livres à fusionner
   * @returns {Promise<Object>} Résultat de la fusion
   */
  async mergeDuplicateBooks(urlBabelio, bookIds) {
    const response = await api.post('/books/duplicates/merge', {
      url_babelio: urlBabelio,
      book_ids: bookIds,
    });
    return response.data;
  },

  /**
   * Récupère les avis orphelins (livre_oid sans livre correspondant)
   * @returns {Promise<Array>} Liste des avis orphelins
   */
  async getOrphanedAvis() {
    const response = await api.get('/avis/orphaned');
    return response.data;
  },

  /**
   * Récupère les statistiques des avis orphelins
   * @returns {Promise<Object>} { orphaned_count: number }
   */
  async getOrphanedAvisStatistics() {
    const response = await api.get('/avis/orphaned/statistics');
    return response.data;
  },
};

/**
 * Passages audio : la portion d'une émission où les critiques parlent d'un livre.
 */
export const passagesService = {
  /**
   * Passages d'une émission (avec episode_id et date), sans la transcription
   * horodatée, et ses livres sans Passage avec la raison.
   * @param {string} episodeId
   * @returns {Promise<{passages: Array, sans_passage: Array, a_des_segments: boolean}>}
   */
  async getPassagesEpisode(episodeId) {
    const response = await api.get(`/episodes/${episodeId}/passages`, {
      params: { segments: false },
    });
    return response.data;
  },

  /** Passages d'une émission avec ses Segments `[debut_ms, fin_ms, texte]`. */
  async getCorrectionEpisode(episodeId) {
    const response = await api.get(`/episodes/${episodeId}/passages`);
    return response.data;
  },

  /** Pastille de chaque émission qui a des Segments : `valide` ou `a_verifier`. */
  async getStatuts() {
    const response = await api.get('/passages/statuts');
    return response.data;
  },

  // Corrections : chaque route renvoie l'état de l'émission, sans les Segments.
  // Une correction refusée lève une erreur qui porte la raison du serveur.
  async deplacerDebut(passageId, debutMs) {
    return (await api.patch(`/passages/${passageId}/debut`, { debut_ms: debutMs })).data;
  },
  async deplacerFin(passageId, finMs) {
    return (await api.patch(`/passages/${passageId}/fin`, { fin_ms: finMs })).data;
  },
  async supprimer(passageId) {
    return (await api.post(`/passages/${passageId}/supprimer`)).data;
  },
  async restaurer(passageId) {
    return (await api.post(`/passages/${passageId}/restaurer`)).data;
  },
  async rejouer(episodeId) {
    return (await api.post(`/episodes/${episodeId}/passages/rejouer`)).data;
  },
  async deposer(episodeId, titre, debutMs, finMs, critique = null) {
    const corps = { titre, debut_ms: debutMs, fin_ms: finMs };
    // un livre cité par deux critiques a deux Passages : le critique désigne la citation
    if (critique) corps.critique = critique;
    return (await api.post(`/episodes/${episodeId}/passages`, corps)).data;
  },
  async occuper(passageId, mode) {
    return (await api.patch(`/passages/${passageId}/occuper`, { mode })).data;
  },
  async remettre(passageId) {
    return (await api.post(`/passages/${passageId}/remettre`)).data;
  },
  async valider(episodeId) {
    return (await api.post(`/episodes/${episodeId}/passages/validation`)).data;
  },
  async retirerValidation(episodeId) {
    return (await api.delete(`/episodes/${episodeId}/passages/validation`)).data;
  },
  async figer(passageId) {
    return (await api.post(`/passages/${passageId}/figer`)).data;
  },
  async defiger(passageId) {
    return (await api.post(`/passages/${passageId}/defiger`)).data;
  },
  // Passage partagé : le livre prend le Passage du suivant, ou le rend
  async lier(passageId) {
    return (await api.post(`/passages/${passageId}/lier`)).data;
  },
  async delier(passageId) {
    return (await api.post(`/passages/${passageId}/delier`)).data;
  },
};

/**
 * Applis et extensions à installer à côté de lmelp.
 */
export const applisService = {
  /**
   * Dernière version publiée de lmelp-mobile ; échoue si elle est introuvable.
   * @returns {Promise<{version: string, publiee_le: string, apk_url: string}>}
   */
  async versionMobile() {
    const response = await api.get('/applis/lmelp-mobile');
    return response.data;
  },

  /**
   * Version du plugin Calibre que sert lmelp.
   * @returns {Promise<{version: string}>}
   */
  async versionPluginCalibre() {
    const response = await api.get('/applis/plugin-calibre');
    return response.data;
  },
};

/**
 * Clé d'écoute de lmelp-mobile, remise par QR code depuis la page de lmelp-mobile.
 */
export const cleEcouteService = {
  /** @returns {Promise<{cle: string, creee_le: string, changements: string[]}>} */
  async lire() {
    const response = await api.get('/cle-ecoute');
    return response.data;
  },

  /** Remplace la clé : l'ancienne est refusée aussitôt. */
  async invalider() {
    const response = await api.post('/cle-ecoute/invalider');
    return response.data;
  },
};

/**
 * Signalements anonymes de Passages mal découpés.
 */
export const signalementsService = {
  /**
   * @param {{episode_id: string, livre_id: string, debut_ms: number, fin_ms: number,
   *   motif: string, instant_ms: number, commentaire?: string}} signalement
   */
  async creer(signalement) {
    const response = await api.post('/signalements', signalement);
    return response.data;
  },

  /** Signalements ouverts, avec bornes écoutées et bornes actuelles. */
  async lister() {
    const response = await api.get('/signalements');
    return response.data;
  },

  async rejeter(signalementId) {
    const response = await api.post(`/signalements/${signalementId}/rejeter`);
    return response.data;
  },
};

export default api;
