// PROTOTYPE jetable (ticket #553) : contenu des guides, commun aux trois variantes.
export const NOMS_ZONE = { A: 'Applis et extensions', B: 'Applis et extensions', C: 'Applis et extensions' };
const ici = window.location.origin;
export const OUTILS = [
  {
    id: 'mobile', icone: '📲', nom: 'lmelp-mobile', ou: 'Android',
    role: 'Consulter lmelp et écouter les Passages sur le téléphone',
    version: '1.4.0',
    bouton: "Télécharger l'APK", fichier: 'https://github.com/castorfou/lmelp-mobile/releases/download/v1.4.0/lmelp-mobile-v1.4.0.apk',
    etapes: ["Ouvrir ce lien depuis le téléphone et installer l'APK.", "Scanner le QR code ci-dessous depuis l'appli."],
    etat: { ton: 'neutre', texte: "Installation non suivie" },
  },
  {
    id: 'relai', icone: '🦊', nom: 'Relai du cookie Babelio', ou: 'Firefox',
    role: 'Envoyer à lmelp le cookie Babelio, sans copier-coller',
    version: '0.1.0',
    bouton: 'Installer dans Firefox', fichier: '/proto/relai-cookie-babelio.xpi',
    etapes: ['Ouvrir cette page dans le profil Firefox connecté à Babelio, et cliquer sur « Installer dans Firefox ».', "Accepter l'installation, puis épingler l'icône.", `Dans la page de réglage qui s'ouvre, saisir ${ici}, enregistrer et accepter l'autorisation.`, 'Cliquer sur « Tester ». Le badge OK confirme que le cookie est relayé.'],
    adresse: ici,
    etat: null, // lu sur /api/babelio/status
  },
  {
    id: 'calibre', icone: '📚', nom: 'Plugin Calibre', ou: 'Calibre 9 ou plus',
    role: 'Choisir sa prochaine lecture par score, et l\'envoyer sur la liseuse',
    version: '1.0.0',
    bouton: 'Télécharger le ZIP', fichier: null,
    etapes: ['Télécharger le ZIP, sans le décompresser.', 'Dans Calibre : Préférences › Extensions › Charger une extension à partir d\'un fichier, et choisir le ZIP.', 'Placer le bouton dans les deux barres d\'outils : la principale, et celle affichée quand une liseuse est connectée.', 'Redémarrer Calibre. L\'adresse de lmelp est déjà remplie.'],
    suite: 'Les versions suivantes s\'installent depuis Calibre, par le bouton « Mettre à jour ».',
    etat: { ton: 'ok', texte: 'Vu il y a 2 h · version 1.0.0 (simulé)' },
  },
];
export async function etatRelai() {
  try {
    const s = await (await fetch('/api/babelio/status')).json();
    if (s.cookie_source === 'relay') {
      const min = Math.round((s.cookie_age_sec || 0) / 60);
      return s.cookie_expired ? { ton: 'alerte', texte: `Dernier envoi il y a ${min} min` } : { ton: 'ok', texte: `Actif · dernier envoi il y a ${min} min` };
    }
    return { ton: 'neutre', texte: 'Aucun cookie reçu du relai' };
  } catch {
    return { ton: 'neutre', texte: 'État inconnu' };
  }
}
