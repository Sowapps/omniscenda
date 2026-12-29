<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class ReadingHtml
{
    private static function escape(string $value): string
    {
        return htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }

    private static function link(string $url, string $text): string
    {
        return '<a href="' . self::escape($url) . '">' . self::escape($text) . '</a>';
    }

    private static function language(?string $lang): string
    {
        return $lang ? ' lang="' . self::escape($lang) . '"' : '';
    }

    private static function note(?string $lang, string $requested): string
    {
        if (!$lang || strcasecmp($lang, $requested) === 0) {
            return '';
        }
        $fr = str_starts_with($requested, 'fr');
        $label = $fr ? 'Langue du texte' : 'Text language';
        $names = $fr ? ['en'=>'anglais', 'fr'=>'français'] : ['en'=>'English', 'fr'=>'French'];
        return '<p class="language-note">' . $label . ' · ' . self::escape($names[$lang] ?? $lang) . '</p>';
    }

    public static function comparisonExplanations(array $explanations, string $lang): string
    {
        if ($explanations['items'] === []) {
            return '';
        }
        $fr = $lang === 'fr';
        $heading = $fr ? 'Mesures écartées de la comparaison' : 'Measurements excluded from the comparison';
        $html = '<section><h2>' . $heading . '</h2><ul class="destinations">';
        foreach ($explanations['items'] as $entry) {
            $html .= '<li><strong' . self::language($entry['language']) . '>' . self::escape($entry['title'])
                . '</strong><p>' . self::escape($entry['reason']) . '</p><ul>';
            foreach ($entry['evidence'] as $evidence) {
                $label = self::escape($evidence['originalLabel'] . ' · ' . MeasureFacts::valueText($evidence['originalValue']));
                $attributes = self::language($evidence['language']);
                $url = $evidence['url'] ?? '';
                $text = preg_match('~\A/(?:fr|en)/wiki/[^\x00-\x20\x7f\\\\]+\z~D', $url) === 1
                    ? '<a href="' . self::escape($url) . '"' . $attributes . '>' . $label . '</a>'
                    : '<span' . $attributes . '>' . $label . '</span>';
                $sources = implode(' · ', array_map(static fn(array $source): string =>
                    self::escape(SourceName::split($source['title'], $source['url'] ?? '')['name']), $evidence['sources']));
                $html .= '<li>' . $text . ' <span class="context" lang="und">(' . $sources . ')</span>'
                    . self::measurementConditions($evidence['conditions'] ?? [], $lang) . '</li>';
            }
            $html .= '</ul></li>';
        }
        $html .= '</ul>';
        if ($explanations['truncated']) {
            $html .= '<p class="context">' . ($fr ? 'D’autres mesures ont été écartées.'
                : 'Other measurements were also excluded.') . '</p>';
        }
        return $html . '</section>';
    }

    public static function measurementConditions(array $conditions, string $lang): string
    {
        $fr = $lang === 'fr';
        $qualifiers = $fr ? [
            'approximate'=>'Valeur approximative', 'rounded'=>'Valeur arrondie',
            'attributed'=>'Valeur attribuée à une source', 'disputed'=>'Valeur contestée',
        ] : [
            'approximate'=>'Approximate value', 'rounded'=>'Rounded value',
            'attributed'=>'Value attributed to one source', 'disputed'=>'Disputed value',
        ];
        $labels = [];
        if (($conditions['heightConvention'] ?? null) === 'including_antenna') {
            $labels[] = $fr ? 'Antenne comprise' : 'Including antenna';
        }
        foreach ($conditions['qualifiers'] ?? [] as $code) {
            if (isset($qualifiers[$code])) {
                $labels[] = $qualifiers[$code];
            }
        }
        if ($labels === []) {
            return '';
        }
        $text = self::escape(implode(' · ', $labels));
        return '<p class="context" lang="' . $lang . '">' . $text . '</p>';
    }

    public static function render(string $kind, array $data, array $urls, string $language): string
    {
        $fr = str_starts_with($language, 'fr');
        $titleLang = $data['titleLang'] ?? ($kind === 'history' && $data['to'] === $data['current']
            ? ($data['article']['languages']['title']['lang'] ?? null) : null);
        if ($kind !== 'history') {
            $name = SourceName::split($data['title'], $data['url'] ?? '');
            $data['attribution'] = $data['attribution'] === $data['title'] ? '' : $data['attribution'];
            $data['title'] = $name['name'];
        }
        $heading = $kind === 'history' ? ($fr ? 'Historique' : 'History')
            : ($fr ? 'Édition et citations' : 'Edition and citations');
        $class = $kind === 'history' ? '' : ' class="source-detail"';
        return '<article' . $class . '><header class="article-header"><span class="context">' . $heading
            . '</span><h1' . self::language($titleLang) . '>' . self::escape($data['title']) . '</h1>'
            . self::note($titleLang, $language) . '</header>'
            . ($kind === 'history' ? self::history($data, $urls, $fr, $language) : self::source($data, $urls, $fr, $language)) . '</article>';
    }

    private static function history(array $data, array $urls, bool $fr, string $language): string
    {
        $row = $data['article'];
        $factLanguages = [];
        foreach ($row['facts'] ?? [] as $fact) {
            $label = $fact['label'];
            $lang = self::factLanguage($row, $fact, 'label');
            $factLanguages[$label] = ($factLanguages[$label] ?? $lang) === $lang ? $lang : 'und';
        }
        $root = ($fr ? '/fr' : '/en') . '/history/' . rawurlencode($data['id']);
        $html = '<p>' . self::link($urls[$data['id']], $fr ? 'Retour à la fiche actuelle' : 'Back to the current article')
            . '</p><nav class="views" aria-label="Versions">';
        foreach (array_reverse($data['revisions']) as $n) {
            $label = 'Version ' . $n . ($n === $data['current'] ? ($fr ? ' · actuelle' : ' · current') : '');
            $at = $data['dates']->{$n} ?? null;
            if ($at !== null) {
                $label .= ' · <time datetime="' . self::escape($at) . '">' . self::escape(substr($at, 0, 10)) . '</time>';
            }
            $url = PagePaths::withLanguage($root, $language, ['to'=>$n]);
            $html .= $n === $data['to'] ? '<strong aria-current="page">' . $label . '</strong>'
                : '<a href="' . self::escape($url) . '">' . $label . '</a>';
        }
        $html .= '</nav><p class="context">' . ($fr
            ? 'Seuls les éléments encore accessibles sont présentés. Les versions antérieures peuvent être partielles.'
            : 'Only material still available is shown. Earlier versions may be incomplete.') . '</p>';
        if ($data['from'] !== null) {
            $html .= '<h2>' . ($fr ? 'Changements' : 'Changes') . ' · ' . $data['from'] . ' → ' . $data['to'] . '</h2>';
            if ($data['comparisonOmitted']) {
                $html .= '<p>' . ($fr
                    ? 'La comparaison est partielle. Certains éléments sont indisponibles ou sans correspondance certaine.'
                    : 'This comparison is partial. Some fields are unavailable or could not be matched reliably.') . '</p>';
            } elseif (!$data['changes']) {
                $html .= '<p>' . ($fr ? 'Aucune différence visible.' : 'No visible changes.') . '</p>';
            }
            foreach ($data['changes'] as $change) {
                $label = match ($change['kind']) {
                    'source'=>'Source', 'fact'=>$fr ? 'Fait' : 'Fact', 'relation'=>$fr ? 'Lien' : 'Link',
                    default=>$fr ? 'Texte' : 'Text',
                };
                $fact = $change['kind'] === 'fact';
                $labelLang = $fact && $change['after'] !== '' ? ($factLanguages[$change['field']] ?? 'und') : 'und';
                $heading = self::escape($change['field']);
                if ($fact) {
                    $heading = '<span' . self::language($labelLang) . '>' . $heading . '</span>';
                }
                $html .= '<section class="endmatter"><h3>' . $label
                    . ($change['kind'] === 'source' ? '' : ' · ' . $heading) . '</h3>';
                foreach (['before'=>$fr ? 'Avant' : 'Before', 'after'=>$fr ? 'Après' : 'After'] as $field=>$caption) {
                    if ($change[$field] !== '') {
                        $value = $change[$field];
                        $fieldLabel = '';
                        if (isset($change[$field . 'Field'])) {
                            $fieldLabel = self::escape($change[$field . 'Field']);
                            if ($fact) {
                                // The comparison supplies language metadata only for the selected revision.
                                $fieldLabel = '<span' . self::language($field === 'after' ? $labelLang : 'und')
                                    . '>' . $fieldLabel . '</span>';
                            }
                            $fieldLabel .= ' · ';
                        }
                        $html .= '<p><strong>' . $caption . '</strong> · ' . $fieldLabel . self::escape($value) . '</p>';
                    }
                }
                $html .= '</section>';
            }
        }
        $leadLang = $row['languages']['lead']['lang'] ?? $row['lang'] ?? null;
        $layouts = TextLayout::read([$data['id']]);
        $html .= '<h2>' . ($fr ? 'Aperçu de la version ' : 'Preview of version ') . $data['to'] . '</h2>'
            . self::passage($row['lead'], $leadLang, $layouts) . self::note($leadLang, $language);
        foreach ($row['sections'] as $part) {
            $heading = $part['headingLang'] ?? $row['lang'] ?? null;
            $text = $part['textLang'] ?? $row['lang'] ?? null;
            $html .= '<h3' . self::language($heading) . '>' . self::escape($part['heading']) . '</h3>'
                . self::note($heading, $language) . self::passage($part['text'], $text, $layouts)
                . ($text === $heading ? '' : self::note($text, $language));
        }
        $html .= self::previewFacts($row, $urls, $fr);
        if ($data['impact'] || $data['impactIncomplete']) {
            $html .= '<h2>' . ($fr ? 'Pages composées concernées' : 'Affected composed pages') . '</h2>';
            if ($data['impactIncomplete']) {
                $html .= '<p>' . ($fr ? 'Les dépendances n’ont pas toutes pu être comparées.'
                    : 'Some dependencies could not be compared.') . '</p>';
            }
            if ($data['impact']) {
                $html .= '<ul>';
                foreach ($data['impact'] as $parent) {
                    $html .= '<li>' . self::link($parent['url'], $parent['title']) . '<ul>';
                    foreach ($parent['selections'] as $selection) {
                        $label = $selection['label'] ?? ($fr ? 'Passage inclus' : 'Included passage') . ' · ' . $selection['node'];
                        $html .= '<li>' . self::link($selection['url'], $label) . '</li>';
                    }
                    $html .= '</ul></li>';
                }
                $html .= '</ul>';
            }
        }
        if ($data['related']) {
            $html .= '<h2>' . ($fr ? 'Fiches liées' : 'Related articles') . '</h2><ul>';
            foreach ($data['related'] as $link) {
                if (isset($urls[$link['id']])) {
                    $html .= '<li>' . self::link($urls[$link['id']], $link['title']) . '</li>';
                }
            }
            $html .= '</ul>';
        }
        return $html;
    }

    /** The same paragraphs and lists as the page, without its links. */
    private static function passage(string $text, ?string $lang, array $layouts): string
    {
        $html = '';
        foreach ($text === '' ? [] : TextLayout::blocks($text, $layouts) as [$kind, $pieces]) {
            $pieces = array_map(static fn(string $piece): string =>
                self::escape(TextLayout::together(preg_replace('/\[([^\]]+)\]\([^)]+\)/u', '$1', $kind === 'ul' ? TextLayout::item($piece) : $piece))), $pieces);
            $html .= $kind === 'ul' ? '<ul class="prose"' . self::language($lang) . '><li>' . implode('</li><li>', $pieces) . '</li></ul>'
                : '<p class="prose"' . self::language($lang) . '>' . $pieces[0] . '</p>';
        }
        return $html;
    }

    public static function factChangeText(string $value, array $item, bool $fr): string
    {
        $status = $item['status'];
        $reason = $item['reason'];
        $presentation = $item['presentation'] ?? '';
        if ($status === 'documented' && $reason === '' && $presentation === '') {
            return $value;
        }
        if ($fr) {
            $status = ['documented'=>'documenté', 'estimated'=>'estimation', 'disputed'=>'contesté',
                'unknown'=>'inconnu'][$status] ?? $status;
        }
        $qualifiers = array_filter([$status, $reason, $presentation], static fn(string $part): bool => $part !== '');
        return $value . ' [' . implode(' · ', $qualifiers) . ']';
    }

    private static function factLanguage(array $article, array $fact, string $field): ?string
    {
        $path = 'fact.' . ($fact['id'] ?? '') . '.' . $field;
        if ($path === 'fact.article.granularity.value') {
            $path = 'granularity';
        }
        return $article['languages'][$path]['lang'] ?? $article['lang'] ?? null;
    }

    private static function previewFacts(array $article, array $urls, bool $fr): string
    {
        $facts = $article['facts'] ?? [];
        if ($facts === []) {
            return '';
        }
        $statuses = $fr ? ['estimated'=>'Estimation', 'disputed'=>'Contesté', 'unknown'=>'Inconnu']
            : ['estimated'=>'Estimated', 'disputed'=>'Disputed', 'unknown'=>'Unknown'];
        $html = '<section class="endmatter"><h3>' . ($fr ? 'Faits' : 'Facts') . '</h3><ul class="items">';
        foreach ($facts as $fact) {
            $html .= '<li><span' . self::language(self::factLanguage($article, $fact, 'label')) . '>'
                . self::escape($fact['label']) . '</span>';
            $value = $fact['value'];
            if ($value !== null) {
                $text = match ($value) {
                    true => $fr ? 'Oui' : 'Yes',
                    false => $fr ? 'Non' : 'No',
                    default => MeasureFacts::valueText($value),
                };
                $lang = is_string($value) ? self::factLanguage($article, $fact, 'value') : null;
                $html .= ' · <span' . self::language($lang) . '>' . self::escape($text) . '</span>';
            }
            if (isset($statuses[$fact['status']])) {
                $html .= ' <span class="status">' . $statuses[$fact['status']] . '</span>';
            }
            if (isset($urls[$fact['target'] ?? ''])) {
                $html .= ' · ' . self::link($urls[$fact['target']], $fr ? 'Fiche liée' : 'Related article');
            }
            if ($fact['reason'] !== '') {
                $html .= '<p class="reason"' . self::language(self::factLanguage($article, $fact, 'reason')) . '>'
                    . self::escape($fact['reason']) . '</p>';
            }
            $html .= '</li>';
        }
        return $html . '</ul></section>';
    }

    private static function trail(array $ref, string $url, bool $fr): string
    {
        $trail = $ref['trail'] ?? [];
        $html = '<div class="source-trail">';
        $publication = implode(' · ', array_filter([$trail['journal'] ?? '', $trail['year'] ?? '']));
        if ($publication !== '') {
            $html .= '<p>' . self::escape($publication) . '</p>';
        }
        if (isset($trail['doi']) && preg_match('~\A10\.[0-9]{4,}/[a-zA-Z0-9._;()/+:-]+\z~D', $trail['doi'])) {
            $html .= '<p>' . self::link('https://doi.org/' . $trail['doi'], 'DOI ' . $trail['doi']) . '</p>';
        }
        $html .= '<p>' . (($trail['via'] ?? null) === 'europepmc'
            ? ($fr ? 'OS a trouvé ce document en interrogeant Europe PMC, puis a consulté le texte sur PubMed Central.'
                : 'OS found this work through Europe PMC and consulted the text on PubMed Central.')
            : ($fr ? 'Parcours de découverte non documenté.' : 'Discovery route not documented.')) . '</p>';
        if (!empty($trail['passage'])) {
            $locator = $trail['passage'];
            if (preg_match('/\APMC[0-9]+ (abstract|body) ([0-9]+)\z/', $locator, $parts)) {
                $locator = ($parts[1] === 'abstract' ? ($fr ? 'Résumé' : 'Abstract') : ($fr ? 'Texte' : 'Body'))
                    . ' · ' . ($fr ? 'passage ' : 'section ') . $parts[2];
            }
            $html .= '<p class="context">' . ($fr ? 'Repère dans le document consulté' : 'Location in consulted document')
                . ' · ' . self::escape($locator) . '</p>';
        }
        if ($ref['locator'] !== '' && !SourceName::readableCopy($ref['locator'])) {
            $html .= '<p class="context">' . self::escape($ref['locator']) . '</p>';
        }
        if ($ref['passages'] ?? []) {
            $html .= '<p>' . ($fr ? 'Passages qui citent ce document' : 'Passages citing this document') . '</p><ul>';
            foreach ($ref['passages'] as $key => $heading) {
                $html .= '<li>' . self::link($url . '#' . rawurlencode((string)$key), $heading ?: 'Introduction') . '</li>';
            }
            $html .= '</ul>';
        }
        return $html . '</div>';
    }

    private static function source(array $data, array $urls, bool $fr, string $language): string
    {
        $html = $data['attribution'] === '' ? '' : '<p>' . self::escape($data['attribution']) . '</p>';
        $addresses = [];
        if (preg_match('~^https?://~i', $data['url']) && filter_var($data['url'], FILTER_VALIDATE_URL)) {
            $addresses[$data['url']] = SourceName::readableCopy($data['url']);
        }
        foreach ($data['references'] as $reference) {
            if (isset($urls[$reference['id']]) && ($copy = SourceName::readableCopy($reference['locator']))) {
                $addresses[$reference['locator']] = $copy;
            }
        }
        foreach ($addresses as $address => $copy) {
            $html .= $copy === null
                ? '<p>' . self::link($address, $fr ? 'Consulter l’original' : 'Open the original') . '</p>'
                : '<p>' . self::link($copy, $fr ? 'Lire sur PubMed Central' : 'Read on PubMed Central') . ' · '
                    . self::link($address, $fr ? 'Fichier XML consulté' : 'Consulted XML file') . '</p>';
        }
        $html .= '<p class="context">' . ($data['edition'] === null
            ? ($fr ? 'Édition non identifiée. Plusieurs mentions peuvent renvoyer au même original.'
                : 'Edition unknown. Several citations may refer to one original.')
            : ($fr ? 'Édition identifiée' : 'Identified edition') . ' · '
                . self::escape(preg_replace('/ · [a-f0-9]{64}$/D', '', $data['editionLabel'] ?? substr($data['edition'], 0, 12))))
            . '</p><h2>' . ($fr ? 'Utilisation dans les fiches' : 'Use in articles') . '</h2>';
        foreach ($data['references'] as $ref) {
            if (!isset($urls[$ref['id']])) {
                continue;
            }
            $titleLang = $ref['titleLanguage']['lang'] ?? null;
            $html .= '<section class="endmatter"><h3' . self::language($titleLang) . '>'
                . self::link($urls[$ref['id']], $ref['title']) . '</h3>' . self::note($titleLang, $language)
                . self::trail($ref, $urls[$ref['id']], $fr);
            $factsLang = $ref['factsLanguage']['lang'] ?? null;
            $factLanguages = $ref['factLanguages'] ?? null;
            if ($ref['facts'] && $factLanguages === null && ($ref['factsLanguage']['fallback'] ?? false)) {
                $html .= '<small>' . ($fr ? 'Langue d’origine' : 'Original language') . ' · '
                    . self::escape($factsLang) . '</small>';
            }
            foreach ($ref['facts'] as $position => $text) {
                $factLang = $factLanguages[$position] ?? $factsLang;
                $html .= '<p' . self::language($factLang) . '>' . self::escape($text) . '</p>'
                    . ($factLanguages === null ? '' : self::note($factLang, $language));
            }
            $html .= '</section>';
        }
        $labels = $fr
            ? ['read'=>'Lire', 'reference'=>'Référencer', 'quote'=>'Citer un extrait', 'export'=>'Exporter']
            : ['read'=>'Read', 'reference'=>'Reference', 'quote'=>'Quote an excerpt', 'export'=>'Export'];
        $allowed = array_intersect_key($labels, array_fill_keys($data['uses'] ?? [], true));
        if ($allowed !== []) {
            $heading = $fr ? 'Usages autorisés' : 'Permitted uses';
            $html .= '<section class="endmatter"><h2>' . $heading . '</h2><ul><li>'
                . implode('</li><li>', $allowed) . '</li></ul></section>';
        }
        return $html;
    }
}
