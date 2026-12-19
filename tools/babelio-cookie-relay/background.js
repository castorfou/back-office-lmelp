/** Branche la logique du relai (relay.js) sur les événements de Firefox. */

import { createRelay } from './relay.js';

const PUSH_ALARM = 'push';
const PUSH_INTERVAL_MIN = 10;

const relay = createRelay({ browser, fetch: (...args) => fetch(...args) });

browser.cookies.onChanged.addListener(relay.onCookieChanged);
browser.action.onClicked.addListener(relay.openBabelio);
browser.alarms.onAlarm.addListener(relay.push);
browser.runtime.onStartup.addListener(relay.push);
// Adresse de lmelp enregistrée dans la page d'options
browser.storage.onChanged.addListener(relay.push);
browser.permissions.onAdded.addListener(relay.push);

browser.runtime.onInstalled.addListener(async ({ reason }) => {
  const { lmelpUrl } = await browser.storage.local.get('lmelpUrl');
  if (reason === 'install' && !lmelpUrl) await browser.runtime.openOptionsPage();
  await relay.push();
});

// Firefox oublie les alarmes à sa fermeture : la recréer à chaque démarrage
browser.alarms.get(PUSH_ALARM).then((alarm) => {
  if (!alarm) {
    browser.alarms.create(PUSH_ALARM, { periodInMinutes: PUSH_INTERVAL_MIN });
  }
});
