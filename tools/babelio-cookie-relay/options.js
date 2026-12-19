import { originPattern } from './relay.js';

const form = document.getElementById('form');
const input = document.getElementById('url');
const message = document.getElementById('message');

browser.storage.local.get('lmelpUrl').then(({ lmelpUrl }) => {
  input.value = lmelpUrl || '';
});

const lmelpUrl = () => input.value.trim().replace(/\/+$/, '');

/** Firefox n'accepte la demande que directement dans le geste de l'utilisateur. */
const requestAccess = (url) =>
  browser.permissions.request({ origins: [originPattern(url)] });

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const url = lmelpUrl();
  if (!(await requestAccess(url))) {
    message.textContent = 'Permission refusée : le relai ne peut pas joindre lmelp.';
    return;
  }
  await browser.storage.local.set({ lmelpUrl: url });
  message.textContent = 'Adresse enregistrée.';
});

document.getElementById('test').addEventListener('click', async () => {
  if (!form.reportValidity()) return;
  const url = lmelpUrl();
  if (!(await requestAccess(url))) {
    message.textContent = 'Permission refusée.';
    return;
  }
  try {
    const response = await fetch(`${url}/api/babelio/status`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    await response.json();
    message.textContent = 'lmelp répond.';
  } catch (error) {
    message.textContent = `lmelp ne répond pas (${error.message}).`;
  }
});
