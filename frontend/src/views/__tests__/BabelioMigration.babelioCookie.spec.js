/**
 * Page Liaison Babelio : les deux boutons de lancement lisent Babelio (Issue #454).
 * Sans cookie actif, Babelio répond 403, et un 403 peut tourner au ban IP (~24 h).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import axios from 'axios';
import BabelioMigration from '../BabelioMigration.vue';

vi.mock('axios', () => ({ default: { get: vi.fn(), post: vi.fn() } }));

// Forme réelle de GET /api/babelio/status (app.py, get_babelio_status)
const ACTIVE = { overall: 'ok', cookie_active: true, cookie_age_sec: 60, cookie_max_age_sec: 1200, cookie_expired: false };
const MISSING = { overall: 'unknown', cookie_active: false, cookie_age_sec: null, cookie_max_age_sec: 1200, cookie_expired: false };

// Clés lues par la page dans GET /api/babelio-migration/status
const MIGRATION_STATUS = {
  total_books: 10,
  migrated_count: 5,
  not_found_count: 0,
  problematic_count: 0,
  pending_count: 5,
  authors_without_url_babelio: 2,
  covers_pending: 3,
  covers_total: 5,
};
const PROGRESS_IDLE = { is_running: false, start_time: null, books_processed: 0, last_update: null, book_logs: [] };

async function mountPage(status) {
  axios.get.mockImplementation((url) => {
    if (url === '/api/babelio/status') return Promise.resolve({ data: status });
    if (url === '/api/babelio-migration/status') return Promise.resolve({ data: MIGRATION_STATUS });
    if (url === '/api/babelio-migration/problematic-cases') return Promise.resolve({ data: [] });
    if (url === '/api/babelio-migration/covers/mismatch') return Promise.resolve({ data: [] });
    if (url === '/api/babelio-migration/progress') return Promise.resolve({ data: PROGRESS_IDLE });
    return Promise.reject(new Error(`URL inattendue ${url}`));
  });
  const wrapper = mount(BabelioMigration, { global: { stubs: { Navigation: true, 'router-link': true } } });
  await flushPromises();
  return wrapper;
}

const launchButtons = (wrapper) => wrapper.findAll('.migration-button-container button.btn-migration');

describe('BabelioMigration — garde cookie Babelio (#454)', () => {
  beforeEach(() => vi.resetAllMocks());

  it('désactive les deux boutons de lancement sans cookie actif, avec une infobulle', async () => {
    const wrapper = await mountPage(MISSING);

    const buttons = launchButtons(wrapper);
    expect(buttons.length).toBe(2);
    buttons.forEach((b) => {
      expect(b.attributes('disabled')).toBeDefined();
      expect(b.attributes('title')).toMatch(/cookie/i);
    });
  });

  it('autorise les deux boutons avec un cookie actif', async () => {
    const wrapper = await mountPage(ACTIVE);

    launchButtons(wrapper).forEach((b) => expect(b.attributes('disabled')).toBeUndefined());
  });

  it('ne lance pas la liaison quand la sonde dit Babelio injoignable', async () => {
    const wrapper = await mountPage(ACTIVE);
    axios.post.mockImplementation((url) => {
      if (url === '/api/babelio/probe') return Promise.resolve({ data: { reachable: false } });
      return Promise.reject(new Error(`POST inattendu ${url}`));
    });

    await launchButtons(wrapper)[0].trigger('click');
    await flushPromises();

    expect(axios.post).toHaveBeenCalledWith('/api/babelio/probe');
    expect(axios.post).not.toHaveBeenCalledWith('/api/babelio-migration/start');
  });
});

describe('BabelioMigration — libellé du récapitulatif (#454)', () => {
  beforeEach(() => vi.resetAllMocks());

  async function mountWithLogs(book_logs) {
    const wrapper = await mountPage(ACTIVE);
    wrapper.vm.migrationProgress = { ...PROGRESS_IDLE, book_logs };
    await flushPromises();
    return wrapper;
  }

  const LOG = { titre: 'Livre', auteur: 'Auteur', livre_status: 'blocked_403', auteur_status: 'none', details: [] };

  it('un vrai 403 Babelio garde le libellé « Babelio bloqué (403) »', async () => {
    const wrapper = await mountWithLogs([{ ...LOG, reason: null }]);

    expect(wrapper.vm.migrationProgressTitle).toContain('Babelio bloqué (403)');
  });

  it('un refus local pour cookie expiré ne s\'affiche pas comme un 403', async () => {
    const wrapper = await mountWithLogs([{ ...LOG, reason: 'cookie_expired' }]);

    expect(wrapper.vm.migrationProgressTitle).not.toContain('403');
    expect(wrapper.vm.migrationProgressTitle).toMatch(/cookie expiré/i);
    expect(wrapper.vm.migrationProgressTitle).toMatch(/aucune requête/i);
  });
});
