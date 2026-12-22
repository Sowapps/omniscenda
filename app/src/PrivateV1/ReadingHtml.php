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
                $sources = implode(' · ', array_map(self::escape(...), array_column($evidence['sources'], 'title')));
                $html .= '<li>' . $text . ' <span class="context" lang="und">(' . $sources . ')</span>'
                    . self::measurementConditions($evidence['conditions'] ?? [], $lang, $url) . '</li>';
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

    public static function measurementConditions(array $conditions, string $lang, string $articleUrl): string
    {
        $fr = $lang === 'fr';
        $conventions = $fr ? [
            'including_antenna'=>'Antenne comprise',
            'base_to_antenna_tip'=>'De la base au sommet de l’antenne',
            'ground_to_antenna_tip'=>'Du sol à la pointe de l’antenne',
            'ground_to_torch_tip'=>'Du sol à la pointe de la torche',
            'pedestal_to_torch_tip'=>'Du haut du piédestal à la pointe de la torche',
            'architectural_ctbuh'=>'Hauteur architecturale selon le CTBUH',
            'maximum_height'=>'Hauteur maximale',
        ] : [
            'including_antenna'=>'Including antenna',
            'base_to_antenna_tip'=>'From the base to the antenna tip',
            'ground_to_antenna_tip'=>'From ground level to the antenna tip',
            'ground_to_torch_tip'=>'From ground level to the torch tip',
            'pedestal_to_torch_tip'=>'From the top of the pedestal to the torch tip',
            'architectural_ctbuh'=>'Architectural height under CTBUH criteria',
            'maximum_height'=>'Maximum height',
        ];
        $qualifiers = $fr ? [
            'approximate'=>'Valeur approximative', 'rounded'=>'Valeur arrondie',
            'attributed'=>'Valeur attribuée à une source', 'disputed'=>'Valeur contestée',
        ] : [
            'approximate'=>'Approximate value', 'rounded'=>'Rounded value',
            'attributed'=>'Value attributed to one source', 'disputed'=>'Disputed value',
        ];
        $labels = [];
        if (($conditions['waterLevelReference'] ?? null) === 'low_water') {
            $labels[] = $fr ? 'À basses eaux' : 'At low water';
        }
        if (isset($conventions[$conditions['heightConvention'] ?? ''])) {
            $labels[] = $conventions[$conditions['heightConvention']];
        }
        if (isset($conditions['documentedFrom'])) {
            $labels[] = ($fr ? 'Attestée à partir de ' : 'Documented from ') . $conditions['documentedFrom'];
        }
        foreach ($conditions['qualifiers'] ?? [] as $code) {
            if (isset($qualifiers[$code])) {
                $labels[] = $qualifiers[$code];
            }
        }
        if (isset($conditions['alternateHeight'])) {
            $alternate = $conditions['alternateHeight'];
            $label = $conventions[$alternate['heightConvention']] . ' · ' . MeasureGuide::distance($alternate['metres'], $fr);
            if (isset($alternate['surveyYears'])) {
                $label .= ' (' . ($fr ? 'relevé ' : 'survey ') . implode('–', $alternate['surveyYears']) . ')';
            }
            $labels[] = $label;
        }
        if ($labels === []) {
            return '';
        }
        $text = self::escape(implode(' · ', $labels));
        $anchor = $conditions['contextEvidence']['anchor'] ?? null;
        if ($anchor !== null && preg_match('~\A/(?:fr|en)/wiki/[^\x00-\x20\x7f\\\\]+\z~D', $articleUrl) === 1) {
            $url = explode('#', $articleUrl, 2)[0] . '#' . rawurlencode($anchor);
            $text .= ' · ' . self::link($url, $fr ? 'Passage cité' : 'Cited passage');
        }
        return '<p class="context" lang="' . $lang . '">' . $text . '</p>';
    }

    public static function render(string $kind, array $data, array $urls, string $language): string
    {
        $fr = str_starts_with($language, 'fr');
        $titleLang = $data['titleLang'] ?? ($kind === 'history' && $data['to'] === $data['current']
            ? ($data['article']['languages']['title']['lang'] ?? null) : null);
        $heading = $kind === 'history' ? ($fr ? 'Historique' : 'History')
            : ($fr ? 'Édition et citations' : 'Edition and citations');
        return '<article><header class="article-header"><span class="context">' . $heading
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
                        $value = $fact ? self::factChangeText($change[$field], $fr) : $change[$field];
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
        $html .= '<h2>' . ($fr ? 'Aperçu de la version ' : 'Preview of version ') . $data['to'] . '</h2>'
            . '<p' . self::language($leadLang) . '>' . self::escape($row['lead']) . '</p>'
            . self::note($leadLang, $language);
        foreach ($row['sections'] as $part) {
            $heading = $part['headingLang'] ?? $row['lang'] ?? null;
            $text = $part['textLang'] ?? $row['lang'] ?? null;
            $html .= '<h3' . self::language($heading) . '>' . self::escape($part['heading']) . '</h3>'
                . self::note($heading, $language) . '<p' . self::language($text) . '>'
                . self::escape(preg_replace('/\[([^\]]+)\]\([^)]+\)/u', '$1', $part['text'])) . '</p>'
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

    private static function factChangeText(string $value, bool $fr): string
    {
        // A complete citation-only suffix is attached by ReadingHistory after the value.
        $reference = '(?:ref|source)-[a-f0-9][a-f0-9-]*';
        $plain = preg_replace('/ \[documented · ' . $reference . '(?:, ' . $reference . ')*\]\z/u', '', $value);
        if ($plain !== $value) {
            return $plain;
        }
        if ($fr) {
            $statuses = ['documented'=>'documenté', 'estimated'=>'estimation', 'disputed'=>'contesté', 'unknown'=>'inconnu'];
            $qualifiers = '(?: · (?:[^\[\]]|\[[^\[\]]*\])*)?';
            $value = preg_replace_callback('/ \[(documented|estimated|disputed|unknown)(?=' . $qualifiers . '\]\z)/u',
                static fn(array $match): string => ' [' . $statuses[$match[1]], $value);
        }
        return $value;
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

    private static function source(array $data, array $urls, bool $fr, string $language): string
    {
        $html = '<p>' . self::escape($data['attribution']) . '</p>';
        if (preg_match('~^https?://~i', $data['url']) && filter_var($data['url'], FILTER_VALIDATE_URL)) {
            $html .= '<p>' . self::link($data['url'], $fr ? 'Consulter l’original' : 'Open the original') . '</p>';
        }
        $html .= '<p class="context">' . ($data['edition'] === null
            ? ($fr ? 'Édition non identifiée. Plusieurs mentions peuvent renvoyer au même original.'
                : 'Edition unknown. Several citations may refer to one original.')
            : ($fr ? 'Édition identifiée' : 'Identified edition') . ' · '
                . self::escape($data['editionLabel'] ?? substr($data['edition'], 0, 12)))
            . '</p><h2>' . ($fr ? 'Utilisation dans les fiches' : 'Use in articles') . '</h2>';
        foreach ($data['references'] as $ref) {
            if (!isset($urls[$ref['id']])) {
                continue;
            }
            $titleLang = $ref['titleLanguage']['lang'] ?? null;
            $html .= '<section class="endmatter"><h3' . self::language($titleLang) . '>'
                . self::link($urls[$ref['id']], $ref['title']) . '</h3>' . self::note($titleLang, $language)
                . '<p class="context">' . self::escape($ref['locator']) . '</p>';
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
