const english = {
  search: 'Search',
  query: 'Search articles',
  loading: 'Loading…',
  empty: 'No articles found.',
  error: 'Could not load articles.',
  retry: 'Try again',
  technical: 'Technical view',
  wiki: 'Wiki',
  sources: 'Sources',
  relations: 'Relationships',
  facts: 'Facts',
  export: 'Export',
  language: 'Language',
  theme: 'Theme',
  light: 'Light',
  dark: 'Dark',
  admin: 'Administration',
  documented: 'Documented',
  estimated: 'Estimated',
  disputed: 'Disputed',
  unknown: 'Unknown',
  results: 'Results',
  home: 'Home',
  back: 'Back',
  reason: 'Reason',
  reference: 'Reference',
  contents: 'Contents',
  revision: 'Revision',
  skip: 'Skip to content',
  related: 'Related articles',
  overview: 'Overview',
};

const french = {
  search: 'Rechercher',
  query: 'Rechercher des articles',
  loading: 'Chargement…',
  empty: 'Aucun article trouvé.',
  error: 'Impossible de charger les articles.',
  retry: 'Réessayer',
  technical: 'Fiche technique',
  wiki: 'Wiki',
  sources: 'Sources',
  relations: 'Relations',
  facts: 'Faits',
  export: 'Exporter',
  language: 'Langue',
  theme: 'Thème',
  light: 'Clair',
  dark: 'Sombre',
  admin: 'Administration',
  documented: 'Documenté',
  estimated: 'Estimé',
  disputed: 'Contesté',
  unknown: 'Inconnu',
  results: 'Résultats',
  home: 'Accueil',
  back: 'Retour',
  reason: 'Motif',
  reference: 'Référence',
  contents: 'Sommaire',
  revision: 'Révision',
  skip: 'Aller au contenu',
  related: 'Articles connexes',
  overview: 'Vue d’ensemble',
};

export function translator(lang) {
  const language = typeof lang === 'string' ? lang.trim().toLowerCase().split('-')[0] : '';
  const labels = language === 'fr' ? french : english;

  return key => {
    if (typeof key !== 'string') return '';
    if (Object.hasOwn(labels, key)) return labels[key];
    return Object.hasOwn(english, key) ? english[key] : key;
  };
}
