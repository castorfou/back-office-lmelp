/**
 * Relai du cookie Babelio : lit les cookies babelio.com de Firefox (HttpOnly
 * compris) et les envoie à lmelp. Voir docs/adr/0004.
 */

export const BABELIO_URL = 'https://www.babelio.com/';
export const PUSH_DEBOUNCE_MS = 5000;

// Présents seulement quand Firefox est connecté à Babelio
const SESSION_COOKIES = ['id_user', 'bbac'];

const BADGES = {
  ok: ['OK', '#1a7f37', 'Cookie relayé à lmelp'],
  blocked: ['⛔', '#d1242f', 'lmelp a reçu le cookie, mais Babelio est bloqué'],
  anonymous: ['KO', '#d1242f', 'Connectez-vous à Babelio dans Firefox'],
  refused: ['!!', '#bc4c00', 'lmelp a refusé le cookie'],
  unreachable: ['X', '#d1242f', 'lmelp injoignable : vérifiez son adresse'],
  cookies: ['!', '#6e7781', 'Firefox ne livre pas les cookies Babelio'],
  setup: ['?', '#9a6700', 'Cliquez pour régler l\'adresse de lmelp'],
};

/** Motif de permission d'hôte : Firefox n'accepte pas de port dans un motif. */
export function originPattern(lmelpUrl) {
  const { protocol, hostname } = new URL(lmelpUrl);
  return `${protocol}//${hostname}/*`;
}

export function createRelay({ browser, fetch }) {
  let pending = null;

  async function showBadge(state) {
    const [text, color, title] = BADGES[state];
    await browser.action.setBadgeText({ text });
    await browser.action.setBadgeBackgroundColor({ color });
    await browser.action.setTitle({ title: `Relai du cookie Babelio — ${title}` });
  }

  /** Adresse de lmelp, réglée et autorisée, ou null. */
  async function lmelpUrl() {
    const { lmelpUrl: url } = await browser.storage.local.get('lmelpUrl');
    if (!url) return null;
    const granted = await browser.permissions.contains({
      origins: [originPattern(url)],
    });
    return granted ? url : null;
  }

  async function push() {
    const url = await lmelpUrl();
    if (!url) return showBadge('setup');

    let cookies;
    try {
      cookies = await browser.cookies.getAll({ domain: 'babelio.com' });
    } catch {
      return showBadge('cookies');
    }
    // Un même nom peut exister sur deux chemins (« disclaimer ») : le dernier gagne
    const byName = new Map(cookies.map((c) => [c.name, c.value]));
    if (!SESSION_COOKIES.every((name) => byName.get(name))) {
      // Visiteur anonyme : Babelio répondrait par une vérification humaine
      return showBadge('anonymous');
    }

    try {
      const response = await fetch(`${url.replace(/\/+$/, '')}/api/babelio/cookie`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          cookie: [...byName].map(([name, value]) => `${name}=${value}`).join('; '),
          source: 'relay',
        }),
      });
      if (!response.ok) return showBadge('refused');
      const result = await response.json();
      return showBadge(result.circuit_open ? 'blocked' : 'ok');
    } catch {
      return showBadge('unreachable');
    }
  }

  /** Un seul envoi pour tous les changements d'une fenêtre de 5 s. */
  function schedulePush() {
    if (pending) return;
    pending = setTimeout(() => {
      pending = null;
      push();
    }, PUSH_DEBOUNCE_MS);
  }

  function onCookieChanged({ cookie }) {
    if (/(^|\.)babelio\.com$/.test(cookie.domain)) schedulePush();
  }

  /**
   * Clic sur l'icône : le réglage tant que lmelp n'est pas joignable, sinon une
   * visite de Babelio, qui rafraîchit les cookies.
   */
  async function onClick() {
    if (!(await lmelpUrl())) {
      await browser.runtime.openOptionsPage();
      return;
    }
    const [tab] = await browser.tabs.query({ url: '*://*.babelio.com/*' });
    if (!tab) {
      await browser.tabs.create({ url: BABELIO_URL });
      return;
    }
    await browser.tabs.update(tab.id, { active: true });
    await browser.windows.update(tab.windowId, { focused: true });
    await browser.tabs.reload(tab.id);
    // Rechargée, la page peut ne changer aucun cookie : envoyer quand même
    schedulePush();
  }

  return { push, onCookieChanged, onClick };
}
