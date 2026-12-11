<template>
  <!-- Lire la transcription horodatée et poser les bornes d'un Passage sur un Segment -->
  <div class="edition">
  <div class="haut">
    <FriseApercu class="apercu" @cibler="cibler" @ecouter-trou="ecouterTrou" />
    <!-- toujours visible : on y lâche un bloc de la frise pour le déplacer (réduite si vide) -->
    <div :class="['a-placer', { vide: !livresSansPassage.length && !retour, retour: !!retour, survol: survolRetour }]"
      @dragover="surRetour($event)" @dragleave="survolRetour = false" @drop="deposerRetour($event)">
      <div class="a-placer-titre" title="Glisser un livre sur un trou ▨ de la frise : il prend tout le trou ; cliquer ensuite sur le livre placé pour choisir tout le trou, la première ou la dernière partie">
        <template v-if="livresSansPassage.length">⚠️ À placer ({{ livresSansPassage.length }}) · glisser sur un trou ▨</template>
        <template v-else>À placer</template></div>
      <div v-for="l in livresSansPassage" :key="`${l.titre}|${l.critique}`" class="puce" draggable="true"
        :title="`Glisser « ${l.titre} »${l.critique ? ` (${l.critique})` : ''} sur un trou de la frise`"
        @dragstart="glisser(l, $event)" @dragend="finGlisser">
        <span class="poignee">⠿</span> <small v-if="l.auteur" class="auteur">{{ l.auteur }}</small> {{ l.titre }}
        <small v-if="l.critique && citeAilleurs(l)" class="critique">· {{ l.critique }}</small>
      </div>
      <div v-if="!livresSansPassage.length && !retour" class="tous-places">
        ✓ Tous les livres sont placés
        <small>↩ glisser ici un bloc de la frise</small>
      </div>
      <div v-if="retour" class="retour-aide">↩ Déposer ici pour remettre « {{ retour.titre }} » à placer</div>
    </div>
  </div>
  <div class="vc" ref="vc">
    <aside ref="cartes" :style="{ width: largeurLivres + 'px' }">
      <template v-for="(p, i) in lesCartes" :key="p.id">
      <div :data-carte="p.id"
        :class="['carte', p.origine, { suiveur: p.partage_avec, 'groupe-haut': jonctions[i]?.lie, 'groupe-bas': i > 0 && jonctions[i - 1]?.lie,
          'chaine-apres': jonctions[i] && !jonctions[i].lie, 'chaine-avant': i > 0 && jonctions[i - 1] && !jonctions[i - 1].lie,
          fige: refDe(p).fige, arme: arme && arme.id === p.id, choisi: choisi === refDe(p).id, autre: choisi && choisi !== refDe(p).id }]"
        :style="{ borderLeftColor: couleur(refDe(p)), '--c': couleur(refDe(p)) }" @click="selectionner(refDe(p))">
        <!-- Variante B : icônes seules, infobulles -->
        <div class="entete-carte">
          <span v-if="p.auteur" class="auteur" :title="p.auteur">{{ p.auteur }}</span>
          <span :class="['t', { 'a-valider': !p.livre_id }]" @click.stop="cibler(refDe(p))"
            :title="p.livre_id ? 'Amener le texte au début de ce Passage' : 'Titre du résumé, livre à valider · amener le texte au début de ce Passage'">{{ p.titre }}</span>
          <small v-if="!p.livre_id" class="a-valider-tag">à valider</small>
          <router-link v-else :to="`/livre/${p.livre_id}`" class="lien-livre" title="Fiche du livre" @click.stop>↗</router-link>
          <template v-if="!p.partage_avec">
            <span v-if="estCourt(p)" class="court" title="Passage de moins de 30 s : borne à vérifier">⚠️</span>
            <span class="duree">{{ fmt(p.fin - p.debut) }}</span>
            <button :class="['ico', 'figer', { actif: p.fige }]" :disabled="!p.fige && !peutFiger(p)"
              :title="p.fige ? 'Défiger : ses bornes redeviennent corrigeables' : peutFiger(p) ? 'Figer : ses deux bornes sont bonnes, plus rien ne les déplace (ni poignée, ni 📍, ni un voisin corrigé)' : 'Livre non traité avec Babelio : le valider dans Livres et Auteurs avant de figer ce Passage'"
              @click="basculerFige(p)">{{ p.fige ? '🔒' : '🔓' }}</button>
            <span :class="['badge', p.origine]">{{ p.origine === 'auto' ? 'repéré auto' : 'corrigé' }}</span>
          </template>
        </div>
        <div v-if="!p.partage_avec" class="bornes">
          <span class="borne" title="Début du Passage">⇤ {{ fmt(p.debut) }}</span>
          <button v-if="!p.fige" class="ico" :title="`Écouter le début (${fmt(p.debut)} → ${fmt(p.debut + ECOUTE_S)})`"
            @click="ecouter(p, p.debut, p.debut + ECOUTE_S)">🎧</button>
          <button v-if="!p.fige" :class="['ico', { arme: estArme(p, 'debut') }]" title="Placer le début : puis cliquer le Segment dans le texte"
            @click="armer(p, 'debut')">📍</button>
          <span class="sep"></span>
          <span class="borne" title="Fin du Passage">⇥ {{ fmt(p.fin) }}</span>
          <button v-if="!p.fige" class="ico" :title="`Écouter la fin (${fmt(p.fin - ECOUTE_S)} → ${fmt(p.fin)})`"
            @click="ecouter(p, p.fin - ECOUTE_S, p.fin)">🎧</button>
          <button v-if="!p.fige" :class="['ico', { arme: estArme(p, 'fin') }]" title="Placer la fin : puis cliquer le Segment dans le texte"
            @click="armer(p, 'fin')">📍</button>
          <span class="sep"></span>
          <button class="ico lire" data-test="lire-passage"
            :title="passageEnLecture(p) ? 'Pause' : `Écouter tout le Passage (${fmt(p.debut)} → ${fmt(p.fin)})`"
            @click="lirePassage(p)">{{ passageEnLecture(p) ? '⏸' : '▶' }}</button>
          <template v-if="!p.fige">
            <button class="ico" title="Remettre à placer : retirer ce Passage pour le déposer ailleurs (par exemple s'il n'est pas dans l'ordre de l'émission)"
              @click="remettre(p)">⤴</button>
            <button class="ico retirer" title="Supprimer ce Passage (ce n'est pas un Passage)"
              @click="confirmerSuppression(p)">✕</button>
          </template>
        </div>
      </div>
      <!-- chaîne à cheval sur deux cartes qui se touchent (Issue #435) : liée = un seul Passage -->
      <div v-if="jonctions[i]" :class="['jonction', { liee: jonctions[i].lie }]" :data-jonction="p.id">
        <button type="button" data-test="chaine" :class="['chaine', { liee: jonctions[i].lie }]"
          :disabled="jonctions[i].desactive" :title="titreChaine(p, lesCartes[i + 1], jonctions[i])"
          @click.stop="basculerChaine(p, lesCartes[i + 1])">
          <!-- pictogramme de lien (Lucide, ISC) pivoté pour être vertical : le même liée ou non, seule la couleur change -->
          <svg class="icone-chaine" viewBox="4 -2.5 16 29" width="10" height="18" fill="none"
            stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <g transform="rotate(-45 12 12)">
              <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
              <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
            </g>
          </svg>
        </button>
      </div>
      </template>
      <div class="manque" v-for="p in supprimes" :key="p.id" :data-supprime="p.id">🗑 {{ titreSupprime(p) }} <button class="btn btn-secondary btn-sm" @click="restaurer(p.id)">Restaurer</button></div>
    </aside>

    <!-- poignée : élargir la liste des livres (largeur retenue, commune aux deux pages) -->
    <div class="separateur" role="separator" aria-orientation="vertical" data-test="separateur"
      title="Glisser pour élargir la liste des livres · double-clic : largeur d'origine"
      @pointerdown.prevent="saisirSeparateur" @dblclick="largeurParDefaut"></div>

    <div class="zone-texte">
    <div class="texte" ref="texte">
      <p v-if="arme" class="consigne">Cliquer le Segment où {{ arme.borne === 'debut' ? 'commence' : 'finit' }}
        « {{ arme.titre }} » · <a href="#" @click.prevent="arme = null">annuler</a></p>
      <template v-for="(sg, i) in segments" :key="i">
        <div v-for="t in trousA(i)" :key="t.id" :data-trou="t.id" :class="['trou-entete', { long: t.long }]">
          ▨ Trou {{ fmt(t.debut) }}–{{ fmt(t.fin) }} · aucun livre<template v-if="t.long"> · plus de 2 min : un livre manque ?</template>
          <button class="ico" title="Écouter le trou" @click="ecouterTrou(t)">▶</button>
          <small v-if="glisse">déposer le livre sur la phrase où il commence</small>
        </div>
        <div v-for="p in debutsA(i)" :key="'h' + p.id" class="entete" :data-borne="`debut-${p.id}`" :style="{ background: couleur(p) }">
          ⇤ {{ titreBloc(p) }} <small>{{ fmt(p.debut) }}</small></div>
        <div :ref="'s' + i" :class="['seg', { 'sous-poignee': sousPoignee === i, courant: courant === i, cible: !!arme, transition: estTransition(sg[2]),
            'dans-choisi': dansChoisi(i), 'dans-trou': !!trouDe(i), depot: glisse && zoneDe(i), survol: survol === i }]"
          :style="{ boxShadow: bandes(sg, i) }" @click="cliquer(sg)"
          @dragover="surSurvol(i, $event)" @dragleave="survol = null" @drop="deposerSur(i, $event)">
          <span class="h" @click.stop="jouer(sg[0])">{{ fmt(sg[0]) }}</span> <template v-for="(m, k) in morceaux(sg[2], i)" :key="k"><mark v-if="m.repere" :class="['repere', { rectifie: m.whisper }]" :title="infobulle(m)" :style="{ '--c': couleurReperes }">{{ m.texte }}</mark><span v-else-if="m.whisper" class="rectifie" :title="infobulle(m)">{{ m.texte }}</span><template v-else>{{ m.texte }}</template></template>
        </div>
        <div v-for="p in finsA(i)" :key="'f' + p.id" class="pied" :data-borne="`fin-${p.id}`" :style="{ color: couleur(p) }">
          ⇥ fin de {{ titreBloc(p) }} <small>{{ fmt(p.fin) }}</small></div>
      </template>
    </div>
    <!-- toute la transcription, la partie visible, et les Mots repères du Passage sélectionné (Issue #472) -->
    <BarreTranscription :cible="texteEl" :positions="positionsReperes" :couleur="couleurReperes" />
    </div>
  </div>
  </div>
</template>

<script>
import * as s from '../../services/correctionPassages.js';
import FriseApercu from './FriseApercu.vue';
import BarreTranscription from './BarreTranscription.vue';
import { motsReperes, decouper } from '../../utils/motsReperes.js';

// largeur de la liste des livres, retenue dans le navigateur (Issue #451)
const CLE_LARGEUR = 'correctionPassages.largeurLivres';
const LARGEUR_DEFAUT = 345;
const LARGEUR_MIN = 220;
const PART_MAX = 0.6; // de la zone livres + transcription

function largeurRetenue() {
  const v = Number(localStorage.getItem(CLE_LARGEUR));
  return Number.isFinite(v) && v >= LARGEUR_MIN ? v : LARGEUR_DEFAUT;
}

const TRANSITION = /\bon (commence|encha[iî]ne|continue|termine|poursuit|passe|finit)\b|\bapr[eè]s (ce|cette)\b|\b[A-Z][a-zé]+ \?$/i;

export default {
  name: 'TranscriptionPassages',
  components: { FriseApercu, BarreTranscription },
  data: () => ({
    arme: null, ECOUTE_S: 15, survol: null, survolRetour: false, largeurLivres: largeurRetenue(),
    // la transcription qui défile, et la position de chaque Mot repère surligné (Issue #472)
    texteEl: null, positionsReperes: [],
  }),
  computed: {
    segments: () => s.etat.ep.segments,
    sousPoignee: () => s.poignee.seg,
    choisi: () => s.etat.choisi,
    glisse: () => s.etat.glisse,
    retour: () => s.etat.retour,
    // trous de l'émission et Segments qu'ils couvrent
    idxTrous() {
      const sg = this.segments;
      const d = (t) => { const i = sg.findIndex((x) => x[0] >= t - 0.01); return i < 0 ? sg.length - 1 : i; };
      const f = (t) => { let i = -1; sg.forEach((x, k) => { if (x[1] <= t + 0.01) i = k; }); return Math.max(i, 0); };
      return s.trous().map((t) => ({ ...t, d: d(t.debut), f: f(t.fin) }));
    },
    liste() { return s.visibles(); },
    // Passage sélectionné qui surligne ses Mots repères : un Passage figé n'en a plus besoin
    passageReperes() {
      const p = this.choisi && this.liste.find((x) => x.id === this.choisi);
      return p && !p.fige ? p : null;
    },
    // mots du titre et de l'auteur de ses livres (un Passage partagé en porte plusieurs)
    motsSelection() {
      const p = this.passageReperes;
      return p ? motsReperes(p, ...s.lies(p)) : new Set();
    },
    couleurReperes() { return this.passageReperes ? this.couleur(this.passageReperes) : null; },
    // une carte par livre, et pour chaque carte la chaîne qui la relie à la suivante
    lesCartes() { return s.cartes(); },
    jonctions() {
      const c = this.lesCartes;
      return c.map((p, i) => (i + 1 < c.length ? s.jonction(p, c[i + 1]) : null));
    },
    supprimes() { return s.supprimesAffiches(); },
    livresSansPassage() { return s.etat.ep.livresSansPassage; },
    courant() {
      const t = s.lecteur.t;
      return this.segments.findIndex((sg) => t >= sg[0] && t < sg[1]);
    },
    // index du segment qui contient chaque borne
    idx() {
      const sg = this.segments;
      // Bornes en secondes entières, Segments tronqués à la seconde :
      // début -> 1er Segment qui commence à partir du début ; fin -> dernier Segment fini à la fin.
      // Bornes à l'heure exacte d'un Segment (centièmes) : comparaison avec une tolérance de 10 ms.
      const d = (t) => { const i = sg.findIndex((x) => x[0] >= t - 0.01); return i < 0 ? sg.length - 1 : i; };
      const f = (t) => { let i = -1; sg.forEach((x, k) => { if (x[1] <= t + 0.01) i = k; }); return Math.max(i, 0); };
      return Object.fromEntries(this.liste.map((p) => [p.id, { d: d(p.debut), f: f(p.fin) }]));
    },
  },
  watch: {
    // d'autres Mots repères, ou un autre texte : les positions sur la barre changent
    motsSelection() { this.$nextTick(this.mesurerReperes); },
    segments() { this.$nextTick(this.mesurerReperes); },
    // une poignée de la frise vise une phrase : le texte la met au milieu de la zone
    sousPoignee(i) {
      const el = this.$refs['s' + i]?.[0];
      const cont = this.$refs.texte;
      if (!el || !cont) return;
      const top = cont.scrollTop + el.getBoundingClientRect().top - cont.getBoundingClientRect().top
        - cont.clientHeight / 2;
      cont.scrollTo({ top });
    },
    // Suivi de lecture : ne bouge le texte que si la ligne en cours sort de la zone visible,
    // et la remet alors en haut (pas de recentrage permanent).
    courant(i) {
      const el = this.$refs['s' + i]?.[0];
      const cont = this.$refs.texte;
      if (!el || !cont || !s.lecteur.enLecture) return;
      const r = el.getBoundingClientRect();
      const c = cont.getBoundingClientRect();
      if (r.top < c.top || r.bottom > c.bottom) this.defiler(cont, el, 8);
    },
  },
  mounted() {
    this.texteEl = this.$refs.texte;
    this.mesurerReperes();
    // le texte se replie autrement quand sa largeur change : les repères changent de place
    if (typeof ResizeObserver !== 'undefined' && this.texteEl) {
      this.observateur = new ResizeObserver(() => this.mesurerReperes());
      this.observateur.observe(this.texteEl);
    }
  },
  beforeUnmount() {
    this.observateur?.disconnect();
    this.lacherSeparateur();
  },
  methods: {
    mesurerReperes() {
      const texte = this.$refs.texte;
      this.positionsReperes = texte
        ? [...texte.querySelectorAll('mark.repere')].map((m) => m.offsetTop)
        : [];
    },
    borneLargeur(px) {
      const zone = this.$refs.vc?.clientWidth || 0;
      const max = zone ? Math.max(LARGEUR_MIN, zone * PART_MAX) : Infinity;
      return Math.round(Math.min(max, Math.max(LARGEUR_MIN, px)));
    },
    saisirSeparateur(e) {
      const depart = e.clientX;
      const largeur = this.largeurLivres;
      this.suivreSeparateur = (m) => { this.largeurLivres = this.borneLargeur(largeur + m.clientX - depart); };
      this.finSeparateur = () => {
        this.lacherSeparateur();
        localStorage.setItem(CLE_LARGEUR, String(this.largeurLivres));
      };
      window.addEventListener('pointermove', this.suivreSeparateur);
      window.addEventListener('pointerup', this.finSeparateur);
    },
    lacherSeparateur() {
      if (this.suivreSeparateur) window.removeEventListener('pointermove', this.suivreSeparateur);
      if (this.finSeparateur) window.removeEventListener('pointerup', this.finSeparateur);
      this.suivreSeparateur = this.finSeparateur = null;
    },
    largeurParDefaut() {
      this.largeurLivres = LARGEUR_DEFAUT;
      localStorage.setItem(CLE_LARGEUR, String(LARGEUR_DEFAUT));
    },
    fmt: s.fmt,
    couleur: s.couleur,
    estCourt: s.estCourt,
    jouer: s.jouer,
    restaurer: s.restaurer,
    remettre: s.remettre,
    basculerFige: s.basculerFige,
    titreBloc: s.titreBloc,
    refDe: s.refDe,
    peutFiger: s.peutFiger,
    basculerChaine: s.basculerChaine,
    titreSupprime: s.titreSupprime,
    // un livre cité par plusieurs critiques : le critique dit de quelle citation il s'agit
    citeAilleurs(l) {
      if (!l.livre_id) return false;
      return this.liste.some((p) => p.livre_id === l.livre_id)
        || this.livresSansPassage.some((o) => o !== l && o.livre_id === l.livre_id);
    },
    titreChaine(p, suivant, j) {
      const base = j.lie
        ? `« ${p.titre} » et « ${suivant.titre} » partagent un Passage · cliquer pour le couper en deux`
        : `Présentés d'un seul tenant ? Cliquer pour lier « ${p.titre} » et « ${suivant.titre} » : un seul Passage pour les deux`;
      return j.desactive ? `${base} (Passage figé : le défiger d'abord)` : base;
    },
    passageEnLecture: s.passageEnLecture,
    debutsA(i) { return this.liste.filter((p) => this.idx[p.id]?.d === i); },
    finsA(i) { return this.liste.filter((p) => this.idx[p.id]?.f === i); },
    bandes(sg, i) {
      const ps = this.liste.filter((p) => this.idx[p.id] && this.idx[p.id].d <= i && i <= this.idx[p.id].f);
      return ps.map((p, k) => `inset ${4 + k * 4}px 0 0 ${this.couleur(p)}`).join(', ') || null;
    },
    // pas de Mot repère dans un Passage figé : le Passage sélectionné ne peut pas s'y trouver (Issue #477)
    morceaux(texte, i) {
      return decouper(texte, this.dansFige(i) ? null : this.motsSelection, s.etat.ep.rectifications?.[i]);
    },
    // mot rectifié (Issue #500) : l'écriture de whisper au survol
    infobulle(m) { return m.whisper ? `whisper : ${m.whisper}` : null; },
    dansFige(i) {
      return this.liste.some((p) => p.fige && this.idx[p.id] && this.idx[p.id].d <= i && i <= this.idx[p.id].f);
    },
    estTransition(txt) { return TRANSITION.test(txt); },
    estArme(p, b) { return this.arme && this.arme.id === p.id && this.arme.borne === b; },
    armer(p, borne) { this.arme = this.estArme(p, borne) ? null : { id: p.id, titre: p.titre, borne }; },
    async cliquer(sg) {
      if (!this.arme) return s.jouer(sg[0]);
      const a = this.arme;
      this.arme = null;
      // heure exacte du Segment : deux Segments de la même seconde restent distincts
      if (a.borne === 'debut') await s.setDebut(a.id, sg[0]);
      else await s.setFin(a.id, sg[1]); // = début du Segment suivant
      // garder la borne déplacée sous les yeux
      this.$nextTick(() => {
        const el = this.$refs.texte?.querySelector(`[data-borne="${a.borne}-${a.id}"]`);
        el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      });
    },
    confirmerSuppression(p) {
      if (!confirm(`Supprimer le Passage « ${p.titre} » (${s.fmt(p.debut)}–${s.fmt(p.fin)}) ?\nUne relance du repérage ne le recréera pas.`)) return;
      if (s.etat.choisi === p.id) s.etat.choisi = null;
      s.supprimer(p.id);
    },
    trousA(i) { return this.idxTrous.filter((t) => t.d === i); },
    trouDe(i) { return this.idxTrous.find((t) => t.d <= i && i <= t.f) || null; },
    glisser(l, ev) {
      s.etat.glisse = l;
      ev.dataTransfer.effectAllowed = 'move';
      ev.dataTransfer.setData('text/plain', l.titre);
    },
    finGlisser() { s.etat.glisse = null; this.survol = null; },
    // reprendre un livre placé : glissé depuis la frise vers « À placer »
    surRetour(ev) {
      if (!s.etat.retour) return;
      ev.preventDefault();
      this.survolRetour = true;
    },
    deposerRetour(ev) {
      ev.preventDefault?.();
      if (s.etat.retour) s.remettre(s.etat.retour);
      s.etat.retour = null;
      this.survolRetour = false;
    },
    // phrase où l'on peut déposer : dans un trou
    zoneDe(i) {
      const t = this.trouDe(i);
      return t ? { trou: t } : null;
    },
    surSurvol(i, ev) {
      if (!s.etat.glisse || !this.zoneDe(i)) return;
      ev.preventDefault(); // autorise le dépôt sur un Segment d'un trou
      this.survol = i;
    },
    // dépôt dans le texte : le livre commence à la phrase choisie
    deposerSur(i, ev) {
      ev.preventDefault?.();
      const z = this.zoneDe(i);
      const l = s.etat.glisse;
      if (l && z?.trou) s.deposer(l, z.trou, i === z.trou.d ? null : this.segments[i][0]);
      this.finGlisser();
    },
    ecouterTrou(t) {
      s.jouer(t.debut, t.fin);
      this.$nextTick(() => this.defiler(this.$refs.texte, this.$refs.texte?.querySelector(`[data-trou="${t.id}"]`), 8));
    },
    dansChoisi(i) {
      const r = this.choisi && this.idx[this.choisi];
      return !!r && r.d <= i && i <= r.f;
    },
    // Tout clic dans une carte (lecture, Début, Fin…) met son livre en avant à gauche et
    // dans la frise, sans déplacer le texte (pendant la lecture, il suit déjà l'audio).
    selectionner(p) {
      if (s.etat.choisi === p.id) return;
      s.etat.choisi = p.id;
    },
    // Cibler un Passage (frise ou titre de carte) : carte mise en avant à gauche,
    // texte amené à son début et ses Segments surlignés.
    cibler(p) {
      s.etat.choisi = p.id;
      this.$nextTick(() => {
        this.defiler(this.$refs.cartes, this.$refs.cartes?.querySelector(`[data-carte="${p.id}"]`), 8);
        this.defiler(this.$refs.texte, this.$refs.texte?.querySelector(`[data-borne="debut-${p.id}"]`), 8);
      });
    },
    // deux scrollIntoView doux simultanés s'interrompent : on fait défiler chaque conteneur
    defiler(cont, el, marge) {
      if (!cont || !el) return;
      const top = cont.scrollTop + el.getBoundingClientRect().top - cont.getBoundingClientRect().top - marge;
      cont.scrollTo({ top, behavior: 'smooth' });
    },
    // Boutons de lecture d'une carte : le texte part du haut, au bandeau du livre si la
    // lecture commence à son début, sinon au Segment où elle commence.
    ecouter(p, de, jusqua, jouer = true) {
      if (jouer) s.jouer(de, jusqua);
      this.$nextTick(() => {
        const t = this.$refs.texte;
        let el = de === p.debut ? t?.querySelector(`[data-borne="debut-${p.id}"]`) : null;
        if (!el) {
          const i = this.segments.findIndex((sg) => sg[1] > de);
          el = this.$refs['s' + i]?.[0];
        }
        this.defiler(t, el, 8);
      });
    },
    // ▶/⏸ d'une carte : joue tout le Passage, ou le met en pause s'il est en lecture
    lirePassage(p) {
      const enPause = s.lecteur.passage === p.id && s.lecteur.t > p.debut && s.lecteur.t < p.fin;
      const depuisLeDebut = !s.passageEnLecture(p) && !enPause;
      s.basculerPassage(p);
      // le texte part du bandeau du livre (une reprise le laisse où il est)
      if (depuisLeDebut) this.ecouter(p, p.debut, p.fin, false);
    },
    aller(t) {
      const i = this.segments.findIndex((sg) => sg[1] > t);
      this.$refs['s' + i]?.[0]?.scrollIntoView({ block: 'start', behavior: 'smooth' });
    },
  },
};
</script>

<style scoped>
/* 4/5 édition, 1/5 aperçu */
.edition { display: flex; flex-direction: column; gap: .6rem; min-height: 0; }
.vc { flex: 4; display: flex; gap: 1rem; min-height: 0; }
.haut { flex: 1; min-height: 110px; display: flex; gap: .6rem; }
.apercu { flex: 1; min-width: 0; }
.a-placer { width: 300px; flex: none; overflow-y: auto; transition: width .15s; }
.a-placer.vide { width: 210px; }
aside { flex: none; overflow-y: auto; padding: 3px; box-sizing: border-box; } /* marge : le contour de sélection des cartes déborde de 2 px */
.separateur { flex: none; width: 6px; margin: 0 -.5rem; cursor: col-resize; border-radius: 3px;
  background: linear-gradient(to right, transparent 2px, #ced4da 2px, #ced4da 4px, transparent 4px);
  touch-action: none; transition: background-color .15s; }
.separateur:hover { background-color: #e7f1ff; }
.carte { border-left: 5px solid; padding: .25rem .5rem; margin-bottom: .3rem; background: #fafafa; border-radius: 3px; font-size: .82rem; }
.carte.corrige { background: #fff8e1; } .carte.arme { outline: 2px dashed #000; }
.carte { transition: opacity .2s, box-shadow .2s; }
.carte.choisi { box-shadow: 0 0 0 2px var(--c), 0 3px 10px rgba(0,0,0,.15); background: #fff; }
.carte.autre { opacity: .55; } .carte.autre:hover { opacity: 1; }
.entete-carte { display: flex; align-items: baseline; gap: .4rem; }
.carte .t { font-weight: 600; cursor: pointer; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.carte .t:hover { text-decoration: underline; }
.carte .t.a-valider { font-style: italic; font-weight: 500; }
.a-valider-tag { font-size: .68rem; color: #8a5a00; white-space: nowrap; }
.lien-livre { text-decoration: none; color: #0d6efd; font-size: .8rem; }
.court { font-size: .8rem; cursor: help; }
/* Passage partagé : les cartes d'un groupe se touchent, la chaîne est à cheval sur leur jonction */
.carte.groupe-haut { margin-bottom: 0; border-bottom-left-radius: 0; border-bottom-right-radius: 0; }
.carte.groupe-bas { border-top: 1px dashed #c5cbd1; border-top-left-radius: 0; border-top-right-radius: 0; }
/* de la place pour la chaîne, qui déborde de ~11 px sur chaque carte */
.carte.chaine-apres { padding-bottom: .65rem; } .carte.chaine-avant { padding-top: .65rem; }
.carte.groupe-haut { padding-bottom: .8rem; } .carte.groupe-bas { padding-top: .8rem; }
/* Passages liés : le contour (sélection, verrou) entoure le groupe, pas chaque carte */
.carte.choisi.groupe-haut { box-shadow: 2px 0 0 var(--c), -2px 0 0 var(--c), 0 -2px 0 var(--c); }
.carte.choisi.groupe-bas { box-shadow: 2px 0 0 var(--c), -2px 0 0 var(--c), 0 2px 0 var(--c), 0 3px 10px rgba(0,0,0,.15); }
.carte.choisi.groupe-haut.groupe-bas { box-shadow: 2px 0 0 var(--c), -2px 0 0 var(--c); }
.carte.fige.groupe-haut { box-shadow: inset 2px 0 0 #2e7d32, inset -2px 0 0 #2e7d32, inset 0 2px 0 #2e7d32; }
.carte.fige.groupe-bas { box-shadow: inset 2px 0 0 #2e7d32, inset -2px 0 0 #2e7d32, inset 0 -2px 0 #2e7d32; }
.carte.fige.groupe-haut.groupe-bas { box-shadow: inset 2px 0 0 #2e7d32, inset -2px 0 0 #2e7d32; }
.jonction { position: relative; height: 0; z-index: 3; top: -.15rem; }
.jonction.liee { top: 0; }
.chaine { position: absolute; left: 80%; top: 0; transform: translate(-50%, -50%); display: flex; align-items: center;
  padding: 2px 4px; line-height: 0; border-radius: 999px; background: #fff; cursor: pointer;
  border: 1px solid #e1e5e9; color: #aeb6be; transition: color .15s, border-color .15s, background .15s, box-shadow .15s; }
.chaine:hover:not(:disabled) { color: #4f5d6b; border-color: #aeb6be; }
/* liée : pastille pleine, bien visible */
.chaine.liee { background: #1565c0; border-color: #1565c0; color: #fff; box-shadow: 0 1px 4px rgba(21,101,192,.45); }
.chaine.liee:hover:not(:disabled) { background: #0d47a1; border-color: #0d47a1; color: #fff; }
.chaine:disabled { cursor: not-allowed; opacity: .5; }
.icone-chaine { display: block; }
.duree { font-family: monospace; font-size: .75rem; color: #555; }
.bornes { display: flex; align-items: center; gap: .15rem; margin-top: .3rem; flex-wrap: wrap; }
.borne { font-family: monospace; font-size: .78rem; color: #333; margin-right: .1rem; }
.sep { width: .2rem; }
.ico { background: #fff; border: 1px solid #ced4da; border-radius: 4px; padding: .1rem .25rem; font-size: .85rem;
  line-height: 1.2; cursor: pointer; transition: background .15s, border-color .15s; }
.ico:hover { background: #e9ecef; border-color: #adb5bd; }
.ico.arme { background: #007bff; border-color: #007bff; }
.ico.retirer { margin-left: auto; color: #888; } .ico.retirer:hover { color: #b02a37; background: #fdecea; border-color: #dc3545; }
.ico.figer { opacity: .6; } .ico.figer:hover, .ico.figer.actif { opacity: 1; }
.ico.figer { padding: 0 .2rem; font-size: .75rem; } .ico.figer.actif { background: #e8f5e9; border-color: #66bb6a; }
.carte.fige, .carte.corrige.fige { background: #dcefdc; box-shadow: inset 0 0 0 2px #2e7d32; }
.carte.fige .t { font-weight: 700; }
.carte.fige.choisi { box-shadow: 0 0 0 2px var(--c), inset 0 0 0 2px #2e7d32; }
.ico.figer:disabled { opacity: .3; cursor: not-allowed; }
.entete-carte .auteur { font-size: .74rem; color: #777; font-weight: normal; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; max-width: 40%; flex: none; }
.act { display: flex; gap: .25rem; margin-top: .25rem; } .manque .btn { margin-left: .3rem; }
/* Boutons : .btn/.btn-primary globaux (style.css), variantes reprises de BabelioControl.vue */
.btn-secondary { background: #6c757d; color: white; }
.btn-secondary:hover:not(:disabled) { background: #545b62; }
.btn-danger { background: #dc3545; color: white; }
.btn-danger:hover:not(:disabled) { background: #a71d2a; }
.btn-sm { padding: .3rem .6rem; font-size: .8rem; font-weight: 500; }

.manque { font-size: .8rem; margin: .4rem 0; }
.a-placer { border: 1px dashed #f0ad4e; background: #fff8e6; border-radius: 4px; padding: .3rem .4rem; box-sizing: border-box; }
.a-placer.retour { border: 2px dashed #8a5a00; } .a-placer.survol { background: #ffe0a3; }
.tous-places { font-size: .75rem; color: #2e7d32; padding: .1rem 0; }
.tous-places small { display: block; color: #8a5a00; font-size: .68rem; margin-top: .1rem; }
.retour-aide { font-size: .75rem; color: #8a5a00; font-weight: 600; padding: .2rem 0; }
.a-placer-titre { font-size: .72rem; color: #8a5a00; margin-bottom: .1rem; cursor: help; }
.puce { background: #fff; border: 1px solid #f0ad4e; border-radius: 4px; padding: .1rem .4rem; margin: .15rem 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  font-size: .82rem; font-weight: 600; cursor: grab; }
.puce small { font-weight: normal; color: #777; } .puce .poignee { color: #bbb; margin-right: .2rem; }
.puce:active { cursor: grabbing; }
.trou-entete { margin: .6rem 0 .1rem; padding: .15rem .5rem; border-radius: 3px; font-size: .8rem; font-weight: 600; color: #555;
  background: repeating-linear-gradient(45deg, #eee 0 6px, #f8f8f8 6px 12px); border: 1px dashed #aaa; }
.trou-entete.long { border: 2px dashed #e65100; color: #e65100; }
.trou-entete small { font-weight: normal; color: #8a5a00; margin-left: .4rem; }
.seg.dans-trou { color: #666; box-shadow: inset 4px 0 0 #ccc; }
.seg.depot { outline: 1px dashed #f0ad4e; } .seg.survol { background: #ffe0a3 !important; }
.zone-texte { flex: 1; display: flex; gap: 4px; min-width: 0; min-height: 0; }
/* la barre fixe remplace la barre de défilement native */
.texte { scrollbar-width: none; }
.texte::-webkit-scrollbar { display: none; }
.texte { position: relative; flex: 1; overflow-y: auto; border: 1px solid #e0e0e0; border-radius: 4px; padding: .5rem 1rem; font-size: .88rem; line-height: 1.45; }
.seg { padding: 1px 0 1px 18px; cursor: pointer; }
.seg.sous-poignee { background: #ffe082 !important; outline: 2px solid #ff8f00; }
.seg:hover { background: #f5f5f5; } .seg.cible:hover { background: #fff59d; }
.seg.dans-choisi { background: #f1f6fd; } .seg.courant { background: #ffebee; } .seg.transition { font-weight: 600; }
.seg mark.repere { background: color-mix(in srgb, var(--c) 35%, transparent); color: inherit; border-radius: 2px; }
/* mot rectifié : écrit comme le livre validé, whisper l'avait mal entendu (Issue #500) */
.seg .rectifie { text-decoration: underline dotted; text-underline-offset: 3px; cursor: help; }
.seg .h { color: #999; font-family: monospace; font-size: .72rem; margin-right: .3rem; }
.seg .h:hover { color: #d32f2f; }
.entete { color: #fff; padding: .15rem .5rem; margin: .6rem 0 .1rem; border-radius: 3px; font-weight: 600; font-size: .8rem; }
.pied { font-size: .75rem; font-style: italic; margin: .1rem 0 .4rem 18px; }
.consigne { position: sticky; top: 0; background: #000; color: #ff0; padding: .3rem .6rem; border-radius: 4px; z-index: 1; }
.consigne a { color: #fff; }
.badge { padding: 0 .3rem; border-radius: 3px; font-size: .68rem; } .badge.auto { background: #e3f2fd; } .badge.corrige { background: #ffe082; }
.danger { color: #b00020; }
</style>
