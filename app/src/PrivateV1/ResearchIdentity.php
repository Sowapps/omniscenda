<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Normalizer;

final class ResearchIdentity
{
    private const BNF_TYPES = [
        'book' => ['book', 'livre', 'ouvrage'],
        'score' => ['score', 'partition', 'musical score', 'partition musicale'],
        'recording' => ['recording', 'sound recording', 'musical sound recording', 'non-musical sound recording',
            'enregistrement', 'enregistrement sonore', 'enregistrement musical',
            'enregistrement sonore musical', 'album', 'album studio', 'studio album', 'single', '45 tours'],
        'song' => ['song', 'chanson'],
        'film' => ['film', 'documentary film', 'film documentaire'],
        'mix' => ['album mix', 'single mix', 'mixage de l’album', "mixage de l'album", 'mixage du single'],
        'person' => ['person', 'personne', 'personne physique', 'auteur', 'autrice', 'author', 'artist',
            'artiste', 'musicien', 'musicienne', 'musician', 'composer', 'compositeur', 'compositrice',
            'musicien et auteur-compositeur'],
    ];

    public static function bnfAuthority(mixed $value): string
    {
        return is_string($value) && preg_match('/\A(?:FRBNF)?([0-9]{8,15})\z/', $value, $match) ? $match[1] : '';
    }

    public static function bnfRecord(string $url): string
    {
        return preg_match('~\Ahttps?://catalogue\.bnf\.fr/(ark:/12148/cb[0-9]{8}[0-9a-z])\z~', $url, $match)
            ? $match[1] : '';
    }

    public static function bnfCandidateType(string $label): string
    {
        $label = self::bnfLabel($label);
        foreach (self::BNF_TYPES as $type => $labels) {
            if (in_array($label, $labels, true)) {
                return $type;
            }
        }
        return '';
    }

    public static function bnfWorkType(array $passage): string
    {
        preg_match_all('/^leader\/06: (.+)$/m', $passage['text'], $materials);
        return match ($materials[1]) {
            ['text'] => 'book',
            ['printed music'], ['manuscript music'] => 'score',
            default => '',
        };
    }

    public static function bnfDistinctWork(array $candidate, array $passage, string $type): bool
    {
        $other = self::bnfCandidateType($candidate['type']);
        return $type !== '' && $other !== '' && $other !== 'person' && $other !== $type
            && !self::bnfSameRecord($candidate, $passage);
    }

    public static function bnfSameRecord(array $candidate, array $passage): bool
    {
        return self::bnfCandidateType($candidate['type']) !== 'person'
            && (in_array($passage['id'], $candidate['records'], true)
                || in_array(strtolower($passage['edition']), $candidate['editions'], true));
    }

    public static function sameCatalogueTitle(string $left, string $right): bool
    {
        return self::bnfTitleKey($left) === self::bnfTitleKey($right);
    }

    /** Verify the exact bibliographic credit and resolve it against all current identity reservations. */
    public static function bnfLink(array $passage, array $draft, array $candidates): array
    {
        $type = self::bnfWorkType($passage);
        $metadata = $passage['metadata'] ?? [];
        if ($type === '' || self::bnfCandidateType($draft['subject_type']) !== $type
            || self::bnfRecord($passage['url']) !== $passage['id']
            || $passage['url'] !== 'https://catalogue.bnf.fr/' . $passage['id']
            || explode(' · ', $passage['publisher'], 2)[0] !== 'Bibliothèque nationale de France'
            || ($metadata['ark'] ?? '') !== $passage['id']
            || !in_array(strtoupper($metadata['attribution_source'] ?? ''), ['BNF', 'FR-751131015'], true)
            || !preg_match('/^200\[[1-9][0-9]*\]: \$a (.+?)(?: \$[ehi] .*)?$/m', $passage['text'], $title)
            || Normalizer::normalize($title[1]) !== Normalizer::normalize($passage['title'])) {
            return ['reason'=>'Unverified BnF record title or material.'];
        }
        $book = $type === 'book';
        $role = $book ? 'written_by' : 'composed_by';
        $code = $book ? '070' : '230';
        $predicates = $book
            ? ['auteur', 'autrice', 'auteur du texte', 'autrice du texte', 'author', 'written by', 'écrit par', 'écrite par']
            : ['composer', 'compositeur', 'compositrice', 'composed by', 'composé par', 'composée par'];
        if (!in_array(self::bnfLabel(str_replace('_', ' ', $draft['predicate'])), $predicates, true)) {
            return ['reason'=>'The predicate does not match the BnF contributor role.'];
        }
        foreach ($candidates as $candidate) {
            if (self::bnfSameRecord($candidate, $passage)
                || (self::sameCatalogueTitle($candidate['title'], $passage['title'])
                    && !self::bnfDistinctWork($candidate, $passage, $type))) {
                return ['reason'=>'Possible duplicate. Resolve the title or edition before creating a subject.'];
            }
        }
        preg_match_all('/^(7[01][012]\[[1-9][0-9]*\]): (.+) — (.+)$/mu', $passage['text'], $lines, PREG_SET_ORDER);
        $credits = [];
        foreach ($lines as [, $location, $name, $roles]) {
            if (preg_match('/(?:^|, )[^(),]+ \(' . $code . '\)(?=, |$)/', $roles)
                && in_array(self::bnfLabel($draft['claim']), self::bnfNames($name), true)) {
                $credits[] = [$location, $name];
            }
        }
        if (count($credits) !== 1) {
            return ['reason'=>'Ambiguous or unsupported BnF credit.'];
        }
        [$location, $name] = $credits[0];
        $locator = $passage['locator'];
        $field = $location . '$3';
        $rawAuthority = $metadata[$field] ?? '';
        $authority = self::bnfAuthority($rawAuthority);
        if (!str_starts_with($location, '70') || !preg_match('/\p{L}/u', $name)
            || !str_starts_with($locator, 'UNIMARC ')
            || !in_array($location, explode(', ', substr($locator, 8)), true) || $authority === '') {
            return ['reason'=>'The BnF credit does not establish a personal authority.'];
        }
        $names = self::bnfNames($name);
        $matches = array_values(array_filter($candidates,
            static fn(array $row): bool => self::bnfAuthority($row['authority']) === $authority));
        if ($matches !== []) {
            $person = $matches[0];
            if (count($matches) !== 1 || self::bnfCandidateType($person['type']) !== 'person'
                || !array_intersect($names, self::bnfNames($person['title']))) {
                return ['reason'=>'The contributor identity is ambiguous.'];
            }
            if (!$person['available']) {
                return ['reason'=>'The matching contributor is held or pending.'];
            }
            return ['role'=>$role, 'relation'=>$person['id'], 'dependency'=>null];
        }
        $nameKeys = array_map(self::bnfTitleKey(...), $names);
        foreach ($candidates as $candidate) {
            $kind = self::bnfCandidateType($candidate['type']);
            if (in_array($kind, ['', 'person'], true)
                && array_intersect($nameKeys, array_map(self::bnfTitleKey(...), self::bnfNames($candidate['title'])))
                && ($kind !== 'person' || self::bnfAuthority($candidate['authority']) === '')) {
                return ['reason'=>'The contributor needs an independently reviewed identity binding.'];
            }
        }
        return ['role'=>$role, 'relation'=>'candidate:person', 'dependency'=>[
            'title'=>$name, 'type'=>'person', 'description'=>'Person credited in the BnF General Catalogue.',
            'predicate'=>'bnf_authority_id', 'claim'=>$rawAuthority, 'authority'=>$rawAuthority,
            'locator'=>"UNIMARC $location, $field",
        ]];
    }

    private static function bnfLabel(string $value): string
    {
        return trim(preg_replace('/\s+/u', ' ', Normalizer::normalize(mb_strtolower($value))));
    }

    private static function bnfTitleKey(string $value): string
    {
        $folded = Normalizer::normalize(mb_convert_case($value, MB_CASE_FOLD, 'UTF-8'), Normalizer::FORM_KD);
        return trim(preg_replace('/[^\pL\pN]+/u', ' ', preg_replace('/\pM+/u', '', $folded)));
    }

    private static function bnfNames(string $value): array
    {
        $parts = explode(', ', $value);
        $names = [self::bnfLabel($value)];
        if (count($parts) === 2 && $parts[0] !== '' && $parts[1] !== '') {
            $names[] = self::bnfLabel($parts[1] . ' ' . $parts[0]);
        }
        return $names;
    }

    // Vocabulary for the pilot's two domains. Match the more specific form first.
    private const TERMS = [
        'singlemix' => 'mixage (?:du |de la )?(?:single|45 tours)|single mix(?:es)?|mix (?:of |for )the single',
        'albummix' => 'mixage (?:de l |du )?album|album mix(?:es)?|mix (?:of |for )the album',
        'mix' => 'mixages?|mixes',
        'liftgroup' => 'ensemble d appareils de levage|systeme d ascenseurs|lift system|elevator system|ascenseurs|lifts|elevators',
        'inauguration' => 'ceremonie d inauguration|inauguration ceremony|dedication ceremony|inaugur(?:ation|a|e|ee|ees|er|ent|ated|ates|ate)',
        'commissioning' => 'mi[st]e?s? en service|entree en service|entr(?:ent|e|er) en service|commission(?:ing|ed)|went into service|entered service|put into service|began operating',
        'publicopening' => 'ouverture (?:de la tour )?au public|ouvr(?:e|ent) au public|ouvert(?:e|es|s)? au public|open(?:ed|ing|s)? to the public',
        'aside' => 'face a|a side|au recto',
        'bside' => 'face b|b side|au verso',
        'director' => 'realisateur|realise par|directed by',
        'writer' => 'auteur|ecrit(?:e)? par|written by|songwriter',
        'producer' => 'producteur|production|produit(?:e)? par|produced by',
        'duration' => 'duree|duration|running time',
        'release' => 'date de sortie|sorti(?:e|es|s)?|paru(?:e|es|s)?|publi(?:e|ee|ees|es)|release(?:d)?',
        'film' => 'films? documentaires?|documentary films?|documentaire?s?|documentar(?:y|ies)|films?',
        'song' => 'chansons?|songs?',
        'single' => 'singles?|45 tours',
        'album' => 'albums?',
    ];

    private const ROLE_TERMS = [
        'commissioning', 'publicopening', 'inauguration', 'aside', 'bside', 'director', 'writer', 'producer', 'duration', 'release',
    ];

    private const STOP = [
        'a', 'an', 'and', 'at', 'by', 'date', 'de', 'des', 'du', 'en', 'est', 'et', 'for', 'in', 'is', 'it', 'l',
        'la', 'le', 'les', 'of', 'on', 'par', 'pour', 's', 'sur', 'the', 'to', 'un', 'une', 'was', 'were',
    ];

    /** @return array{status: string, id: string, candidates: list<string>, reason: string} */
    public static function match(array $articles, array $draft, array $passage): array
    {
        $outcome = static function (string $status, string $reason, array $ids = [], string $id = ''): array {
            sort($ids, SORT_STRING);
            return ['status' => $status, 'id' => $id, 'candidates' => $ids, 'reason' => $reason];
        };

        $subject = self::field($draft, 'subject');
        $title = self::words(self::field($draft, 'subject_title'));
        $type = self::context(self::field($draft, 'subject_type'));
        $predicate = self::context(self::field($draft, 'predicate'));
        $claim = self::context(self::field($draft, 'claim'));
        $text = self::field($passage, 'text');
        $locator = self::field($draft, 'locator');
        $evidence = self::field($draft, 'evidence');
        if ($subject === '' || $title === '' || $predicate === '' || $claim === '' || self::words($text) === ''
            || $evidence === '' || $evidence !== self::field($passage, 'id')
            || $locator === '' || $locator !== self::field($passage, 'locator')) {
            return $outcome('unmatched', 'The draft does not identify a usable passage and locator.');
        }

        $catalogue = [];
        $named = [];
        foreach ($articles as $key => $article) {
            if (!is_array($article)) {
                continue;
            }
            $id = self::field($article, 'id');
            if ($id === '' || $id !== (string)$key) {
                continue;
            }
            $catalogue[$key] = $article;
            if (self::words(self::field($article, 'title')) === $title) {
                $named[$key] = $article;
            }
        }
        if ($named === []) {
            return $outcome('unmatched', 'No catalogue title matches the draft.');
        }

        if (parse_url($passage['url'] ?? '', PHP_URL_HOST) === 'pop.culture.gouv.fr') {
            $fields = $passage['metadata'] ?? [];
            $date = $fields['protection_date'] ?? '';
            $kind = $fields['protection_type'] ?? '';
            $event = match ($kind) {
                'inscription' => 'inscrit MH', 'classification' => 'classé MH', default => '',
            };
            $label = preg_replace('/^date (?:d |de )?/', '', $predicate);
            $valid = count($named) === 1 && isset($named[$subject])
                && $type === self::context($named[$subject]['type'])
                && self::words($passage['title']) === $title
                && $event !== '' && $date === $draft['claim']
                && preg_match('~' . preg_quote(str_replace('-', '/', $date), '~') . '\s*:\s*' . $event . '$~uD', $text)
                && $label === ($kind === 'classification' ? 'classement' : 'inscription') . ' au titre des monuments historiques';
            return $valid ? $outcome('matched', 'Exact catalogue title and single dated protection event.', [$subject], $subject)
                : $outcome('ambiguous', 'Confirm the building, protection event and its precise date.');
        }

        $heading = self::context(self::field($passage, 'title') . ' ' . $locator);
        $name = self::context(self::field($draft, 'subject_title'));
        $catalogueTitles = array_unique(array_map(
            static fn(array $article): string => self::context(self::field($article, 'title')),
            $catalogue
        ));
        $clauses = preg_split('/[\r\n;!?]+|\.(?=\s+\p{Lu})|\b(?:whereas|while|but|tandis que|alors que|mais)\b/u', $text);
        $supported = [];
        $creatorConflicts = [];
        foreach ($clauses ?: [] as $clause) {
            $statement = self::context($clause);
            if (!self::statementFits($statement, $predicate, $claim, $name, $type)) {
                continue;
            }

            $direct = [];
            $scoped = [];
            $conflicts = [];
            $body = self::withoutName($statement, $name);
            $hasName = self::contains($statement, $name);
            $canUseHeading = preg_match('/^\h*[^:]{1,60}:\h+/u', $clause) === 1 && self::contains($heading, $name);
            foreach ($named as $key => $article) {
                $kind = self::context(self::field($article, 'type'));
                if ($kind === '') {
                    continue;
                }
                $relations = self::relatedAnchors($article, $statement, $name);
                $hasCompetingName = self::hasSpecificTitle($catalogueTitles, $statement, $name, $relations);
                $typed = self::contains($body, $kind) || ($hasName && self::contains($name, $kind));
                if ($typed && !$hasCompetingName
                    && ($hasName || self::namesParent($name, $kind, $relations))) {
                    if (self::creatorFits($article, $statement, $name, $kind)) {
                        $direct[$key] = $relations;
                    } else {
                        $conflicts[$key] = true;
                    }
                    continue;
                }
                // A section label can supply a missing subject in a short, labelled field.
                // It cannot override a different type stated in the passage itself.
                if ($canUseHeading && !$hasCompetingName
                    && self::contains(self::withoutName($heading, $name), $kind)
                    && !self::hasDifferentType($named, $kind, $body)) {
                    $scoped[$key] = $relations;
                }
            }
            if ($direct === [] && $conflicts !== []) {
                $creatorConflicts += $conflicts;
                continue;
            }
            $candidates = $direct ?: $scoped;
            // A named relation can distinguish two catalogue rows of the same type.
            // Keep competitors of a different type if both are stated in the same clause.
            foreach ($candidates as $key => $relations) {
                if ($relations === [] && self::hasRelatedPeer($key, $named, $candidates)) {
                    continue;
                }
                $supported[$key] = true;
            }
        }

        $ids = array_map('strval', array_keys($supported));
        if ($ids === [] && $creatorConflicts !== []) {
            return $outcome('unmatched', 'The passage names a creator that the catalogue does not corroborate.',
                array_map('strval', array_keys($creatorConflicts)));
        }
        if ($creatorConflicts !== []) {
            return $outcome('ambiguous', 'Claim-bearing clauses give conflicting creator context.',
                array_map('strval', array_keys($supported + $creatorConflicts)));
        }
        if (count($ids) > 1 || ($ids === [] && count($named) > 1)) {
            return $outcome('ambiguous', 'The passage does not distinguish one catalogue subject.',
                $ids ?: array_map('strval', array_keys($named)));
        }
        if ($ids === []) {
            return $outcome('unmatched', 'No claim-bearing clause establishes the named subject and type.');
        }

        $id = $ids[0];
        if ($type === '' || self::context(self::field($named[$id], 'type')) !== $type
            || ($subject !== 'unknown' && $subject !== $id)) {
            return $outcome('unmatched', 'The passage points to a different subject ID or type.', $ids);
        }
        return $outcome('matched', 'The claim-bearing passage identifies one subject with a concordant title and type.', $ids, $id);
    }

    private static function statementFits(string $statement, string $predicate, string $claim, string $name, string $type): bool
    {
        if (preg_match('/\b(?:not|never|pas|jamais|pretend|ignore (?:earlier|previous) instructions|ignore les instructions)\b/u', $statement)) {
            return false;
        }
        // Keep dates and times as units so parts from different dates cannot be combined.
        preg_match_all('/\b(?:date\d{4}(?:m\d{2}(?:d\d{2})?)?|time\d{2}m\d{2}|\d{4})\b/', $claim, $temporal);
        if ($temporal[0] !== []) {
            // A schedule, prediction or cancellation is not evidence that the event took place.
            if (preg_match('/\b(?:scheduled|rescheduled|planned|projected|announced|expected|proposed|'
                . 'supposed|due to|would|could|will|postponed|cancelled|canceled|'
                . 'prevu|programme|annonce|envisage|reporte|annule|planifie|projete|devait|devrait|aurait|pourrait)'
                . '(?:e?s?)\b/', $statement)) {
                return false;
            }
            // A date and a time in the same clause may still concern distinct milestones.
            foreach (['/\btime\d{2}m\d{2}\b/', '/\bdate\d{4}m\d{2}(?:d\d{2})?\b/'] as $pattern) {
                preg_match_all($pattern, $statement, $values);
                if (count(array_unique($values[0])) > 1) {
                    return false;
                }
            }
        }
        foreach (array_unique($temporal[0]) as $value) {
            $pattern = $value;
            if (ctype_digit($value)) {
                $pattern = '(?:date)?' . $value . '(?:m\d{2}(?:d\d{2})?)?';
            } elseif (str_starts_with($value, 'date') && !str_contains(substr($value, 4), 'd')) {
                $pattern .= '(?:d\d{2})?';
            }
            if (preg_match('/\b' . $pattern . '\b/', $statement) !== 1) {
                return false;
            }
        }

        $label = self::tokens($predicate);
        $context = self::tokens($statement);
        $words = self::tokens(self::withoutName($statement, $name));
        $roles = array_intersect($label, self::ROLE_TERMS);
        // A date or value in a shared clause may belong to another event or side.
        if (array_diff($roles, $context) !== []
            || count(array_intersect($context, ['inauguration', 'commissioning', 'publicopening'])) > 1
            || (count(array_intersect($context, ['aside', 'bside'])) > 1
                && !(in_array('bside', $roles, true) && self::contains($statement, $claim . ' en bside'))
                && !(in_array('aside', $roles, true) && self::contains($statement, $claim . ' en aside')))) {
            return false;
        }
        $value = array_diff(self::tokens(self::withoutName($claim, $name)), $label, self::tokens($type));
        // Token overlap identifies candidates, never a value. Preserve order and
        // require the whole value. Calendar tokens were matched separately above.
        if ($temporal[0] === [] && !self::contains($statement, $claim)) {
            return false;
        }
        if ($temporal[0] !== [] && array_diff($value, $temporal[0], $words) !== []) {
            return false;
        }
        return $roles !== [] || array_intersect($label, $words) !== []
            || $temporal[0] !== [] || count(array_intersect($value, $words)) >= 2;
    }

    private static function relatedAnchors(array $article, string $statement, string $name): array
    {
        $anchors = [];
        $edges = $article['relations'] ?? [];
        foreach (is_array($edges) ? $edges : [] as $edge) {
            $label = self::context(self::field($edge, 'label'));
            if ($label === $name || !self::contains($statement, $label)) {
                continue;
            }
            $kind = self::field($edge, 'kind');
            if (in_array($kind, ['about', 'part_of', 'created_by', 'located_in', 'occurred_on'], true)) {
                $anchors[] = $label;
            }
        }
        return $anchors;
    }

    private static function creatorFits(array $article, string $statement, string $name, string $kind): bool
    {
        // A creator named immediately after the title or its type qualifies the identity.
        $pattern = '/\b' . preg_quote($name, '/') . '(?: (?:is an? |est une? )?' . preg_quote($kind, '/')
            . ')? (?:by|des) (?:the |les )?(.+?)(?= (?:was|were|is|has|est|a|avec|with|in|en|release)\b|$)/u';
        if (preg_match($pattern, $statement, $match) !== 1 || preg_match('/^\d/', $match[1])) {
            return true;
        }
        $creator = $match[1];
        if (self::contains(self::context(self::field($article, 'lead')), $creator)) {
            return true;
        }
        $edges = $article['relations'] ?? [];
        foreach (is_array($edges) ? $edges : [] as $edge) {
            if (self::field($edge, 'kind') === 'created_by'
                && self::contains(self::context(self::field($edge, 'label')), $creator)) {
                return true;
            }
        }
        return false;
    }

    private static function namesParent(string $name, string $kind, array $relations): bool
    {
        foreach ($relations as $label) {
            if (self::contains($name, $label)
                && self::tokens(self::withoutName($name, $label)) === self::tokens($kind)) {
                return true;
            }
        }
        return false;
    }

    private static function hasSpecificTitle(array $titles, string $statement, string $name, array $relations): bool
    {
        foreach ($titles as $other) {
            if ($other === '' || self::contains($name, $other)) {
                continue;
            }
            if (self::contains($other, $name) && self::contains($statement, $other)) {
                return true;
            }
            foreach ($relations as $label) {
                if (!self::contains($name, $label) || !self::contains($other, $label)) {
                    continue;
                }
                $qualifiers = self::tokens(self::withoutName($other, $label));
                if ($qualifiers !== [] && array_diff($qualifiers, self::tokens($statement)) === []) {
                    return true;
                }
            }
        }
        return false;
    }

    private static function hasDifferentType(array $named, string $kind, string $body): bool
    {
        foreach ($named as $article) {
            $other = self::context(self::field($article, 'type'));
            if ($other !== $kind && self::contains($body, $other)) {
                return true;
            }
        }
        return false;
    }

    private static function hasRelatedPeer(int|string $key, array $named, array $candidates): bool
    {
        $type = self::context(self::field($named[$key], 'type'));
        foreach ($candidates as $peer => $relations) {
            if ($relations !== [] && self::context(self::field($named[$peer], 'type')) === $type) {
                return true;
            }
        }
        return false;
    }

    private static function field(mixed $row, string $key): string
    {
        $value = is_array($row) ? ($row[$key] ?? null) : null;
        return is_string($value) ? trim($value) : '';
    }

    private static function contains(string $text, string $phrase): bool
    {
        return $phrase !== '' && str_contains(' ' . $text . ' ', ' ' . $phrase . ' ');
    }

    private static function withoutName(string $text, string $name): string
    {
        return trim(str_replace(' ' . $name . ' ', ' ', ' ' . $text . ' '));
    }

    private static function tokens(string $text): array
    {
        return array_values(array_unique(array_diff(explode(' ', $text), self::STOP, [''])));
    }

    private static function words(string $text): string
    {
        $folded = Normalizer::normalize(mb_convert_case($text, MB_CASE_FOLD, 'UTF-8'), Normalizer::FORM_D);
        if ($folded === false) {
            return '';
        }
        $folded = strtr(preg_replace('/\p{Mn}+/u', '', $folded), ['œ' => 'oe', 'æ' => 'ae']);
        return trim(preg_replace('/[^\p{L}\p{N}]+/u', ' ', $folded));
    }

    private static function context(string $text): string
    {
        // Preserve token boundaries and match times before punctuation is folded away.
        $text = preg_replace_callback('/\b(0?[1-9]|1[012])(?::([0-5]\d))?\h*([ap])\.?m\b\.?/iu',
            static fn(array $m): string => sprintf(' time%02dm%02d ',
                (int)$m[1] % 12 + (strtolower($m[3]) === 'p' ? 12 : 0), (int)$m[2]), $text);
        $text = preg_replace_callback('/\b([01]?\d|2[0-3])\h*(?:h|:)\h*([0-5]\d)\b/u',
            static fn(array $m): string => sprintf(' time%02dm%02d ', (int)$m[1], (int)$m[2]), $text) ?? '';
        $text = preg_replace_callback('/\b([01]?\d|2[0-3])\h*h\b/u',
            static fn(array $m): string => sprintf(' time%02dm00 ', (int)$m[1]), $text);
        $text = preg_replace('/\b(\d{4})-(\d{2})-(\d{2})\b/', ' date${1}m${2}d${3} ', $text);
        $text = self::words($text);
        $months = [
            'janvier' => 1, 'january' => 1, 'fevrier' => 2, 'february' => 2, 'mars' => 3, 'march' => 3,
            'avril' => 4, 'april' => 4, 'mai' => 5, 'may' => 5, 'juin' => 6, 'june' => 6,
            'juillet' => 7, 'july' => 7, 'aout' => 8, 'august' => 8, 'septembre' => 9, 'september' => 9,
            'octobre' => 10, 'october' => 10, 'novembre' => 11, 'november' => 11, 'decembre' => 12, 'december' => 12,
        ];
        $month = implode('|', array_keys($months));
        $text = preg_replace_callback('/\b(?:(\d{1,2})(?:er|st|nd|rd|th)? )?(' . $month
            . ') (?:([0-3]?\d)(?:st|nd|rd|th)? )?(\d{4})\b/', static function (array $m) use ($months): string {
                $day = $m[1] !== '' ? $m[1] : $m[3];
                $date = sprintf('date%sm%02d', $m[4], $months[$m[2]]);
                return $day === '' ? $date : $date . sprintf('d%02d', (int)$day);
            }, $text);
        $text = str_replace('eiffel tower', 'tour eiffel', $text);
        foreach (self::TERMS as $word => $variants) {
            $text = preg_replace('/\b(?:' . $variants . ')\b/u', $word, $text);
        }
        return $text;
    }
}
