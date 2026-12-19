/**
 * Relai du cookie Babelio (tools/babelio-cookie-relay, Issue #527) : la logique
 * de l'extension Firefox, avec une API `browser.*` simulée.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import manifest from '../../tools/babelio-cookie-relay/manifest.json';

import { createRelay } from '../../tools/babelio-cookie-relay/relay.js';

const ENDPOINT = 'http://nas.local:8080/api/babelio/cookie';

// Noms et portées relevés sur un Firefox connecté à Babelio
const CONNECTED_COOKIES = [
  { name: 'bbac', value: 'abc' },
  { name: 'disclaimer', value: '1', path: '/livres/X' },
  { name: 'disclaimer', value: '1', path: '/' },
  { name: 'id_user', value: '508' },
  { name: 'PHPSESSID', value: 'sess1' },
];

function fakeBrowser({ cookies = CONNECTED_COOKIES, url = 'http://nas.local:8080',
  granted = true, tabs = [] } = {}) {
  return {
    cookies: { getAll: vi.fn().mockResolvedValue(cookies) },
    storage: { local: { get: vi.fn().mockResolvedValue(url ? { lmelpUrl: url } : {}) } },
    permissions: { contains: vi.fn().mockResolvedValue(granted) },
    action: {
      setBadgeText: vi.fn(),
      setBadgeBackgroundColor: vi.fn(),
      setTitle: vi.fn(),
    },
    tabs: {
      query: vi.fn().mockResolvedValue(tabs),
      create: vi.fn(),
      update: vi.fn(),
      reload: vi.fn(),
    },
    windows: { update: vi.fn() },
    runtime: { openOptionsPage: vi.fn() },
  };
}

function answer(body = { ok: true, circuit_open: false }, ok = true) {
  return vi.fn().mockResolvedValue({ ok, json: async () => body });
}

const badge = (browser) => browser.action.setBadgeText.mock.calls.at(-1)[0].text;

describe('relai du cookie Babelio — envoi', () => {
  it('envoie un cookie connecté, dédoublonné, en se déclarant relai', async () => {
    const browser = fakeBrowser();
    const fetch = answer();

    await createRelay({ browser, fetch }).push();

    expect(fetch).toHaveBeenCalledTimes(1);
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe(ENDPOINT);
    expect(JSON.parse(options.body)).toEqual({
      cookie: 'bbac=abc; disclaimer=1; id_user=508; PHPSESSID=sess1',
      source: 'relay',
    });
    expect(badge(browser)).toBe('OK');
  });

  it.each(['id_user', 'bbac'])('n\'envoie rien sans %s (déconnecté)', async (name) => {
    const browser = fakeBrowser({
      cookies: CONNECTED_COOKIES.filter((c) => c.name !== name),
    });
    const fetch = answer();

    await createRelay({ browser, fetch }).push();

    expect(fetch).not.toHaveBeenCalled();
    expect(badge(browser)).toBe('KO');
  });

  it.each([
    ['URL non réglée', { url: null }],
    ['URL non autorisée', { granted: false }],
  ])('affiche ? avec une %s', async (_, setup) => {
    const browser = fakeBrowser(setup);
    const fetch = answer();

    await createRelay({ browser, fetch }).push();

    expect(fetch).not.toHaveBeenCalled();
    expect(badge(browser)).toBe('?');
  });

  it('demande la permission sur l\'hôte, sans le port', async () => {
    const browser = fakeBrowser();

    await createRelay({ browser, fetch: answer() }).push();

    expect(browser.permissions.contains).toHaveBeenCalledWith({
      origins: ['http://nas.local/*'],
    });
  });

  it.each([
    ['⛔', answer({ ok: true, circuit_open: true, circuit_reason: 'captcha' })],
    ['!!', answer({ detail: 'refusé' }, false)],
    ['X', vi.fn().mockRejectedValue(new TypeError('NetworkError'))],
  ])('affiche %s selon la réponse de lmelp', async (text, fetch) => {
    const browser = fakeBrowser();

    await createRelay({ browser, fetch }).push();

    expect(badge(browser)).toBe(text);
  });

  it('affiche ! quand Firefox ne livre pas les cookies', async () => {
    const browser = fakeBrowser();
    browser.cookies.getAll.mockRejectedValue(new Error('denied'));

    await createRelay({ browser, fetch: answer() }).push();

    expect(badge(browser)).toBe('!');
  });
});

describe('relai du cookie Babelio — changements et clic', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  const change = (domain) => ({ cookie: { domain } });

  it('regroupe les changements rapprochés en un seul envoi', async () => {
    const fetch = answer();
    const relay = createRelay({ browser: fakeBrowser(), fetch });

    for (let i = 0; i < 5; i += 1) {
      relay.onCookieChanged(change('www.babelio.com'));
      await vi.advanceTimersByTimeAsync(900);
    }
    await vi.advanceTimersByTimeAsync(10000);

    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('ignore les cookies d\'un autre site', async () => {
    const fetch = answer();
    const relay = createRelay({ browser: fakeBrowser(), fetch });

    relay.onCookieChanged(change('nas.local'));
    await vi.advanceTimersByTimeAsync(10000);

    expect(fetch).not.toHaveBeenCalled();
  });

  it.each([
    ['URL non réglée', { url: null }],
    ['URL non autorisée', { granted: false }],
  ])('ouvre le réglage au clic avec une %s', async (_, setup) => {
    const browser = fakeBrowser(setup);

    await createRelay({ browser, fetch: answer() }).onClick();

    expect(browser.runtime.openOptionsPage).toHaveBeenCalled();
    expect(browser.tabs.create).not.toHaveBeenCalled();
  });

  it('ouvre Babelio au clic quand aucun onglet ne le montre', async () => {
    const browser = fakeBrowser();

    await createRelay({ browser, fetch: answer() }).onClick();

    expect(browser.tabs.create).toHaveBeenCalledWith({ url: 'https://www.babelio.com/' });
  });

  it('active et recharge l\'onglet Babelio déjà ouvert, puis envoie', async () => {
    const browser = fakeBrowser({ tabs: [{ id: 7, windowId: 2 }] });
    const fetch = answer();

    await createRelay({ browser, fetch }).onClick();
    await vi.advanceTimersByTimeAsync(10000);

    expect(browser.tabs.update).toHaveBeenCalledWith(7, { active: true });
    expect(browser.windows.update).toHaveBeenCalledWith(2, { focused: true });
    expect(browser.tabs.reload).toHaveBeenCalledWith(7);
    expect(browser.tabs.create).not.toHaveBeenCalled();
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});

describe('relai du cookie Babelio — manifeste', () => {
  it('laisse joindre lmelp en HTTP', () => {
    // Sans politique déclarée, Firefox convertit en HTTPS les requêtes d'une extension MV3
    const csp = manifest.content_security_policy?.extension_pages;
    expect(csp).toContain("script-src 'self'");
    expect(csp).not.toContain('upgrade-insecure-requests');
  });
});
