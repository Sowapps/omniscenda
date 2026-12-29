<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Where a published text names another knowledge. A link holds positions and a target only, so it can never change a word.
 * It belongs to one exact text. A corrected text shows no link until it receives its own.
 */
final class TextLinks
{
    private const DIRECTORY = '/links/';

    /** @return list<string> The other names of a subject, such as its acronym. They were judged with its title. */
    public static function names(string $id): array
    {
        $data = self::file($id);
        $forms = is_array($data['names']['forms'] ?? null) ? $data['names']['forms'] : [];
        return array_values(array_filter($forms, static fn(mixed $form): bool =>
            is_string($form) && $form !== '' && mb_check_encoding($form, 'UTF-8') && $form !== ($data['names']['title'] ?? null)));
    }

    /** What names the links and the other names of a subject. */
    public static function digest(string $id): string
    {
        $path = InstalledCatalogue::path() . self::DIRECTORY . $id . '.json';
        return is_file($path) ? (string)hash_file(PageEdition::SEAL, $path) : '';
    }

    private static function file(mixed $id): ?array
    {
        if (!is_string($id) || preg_match('/\A[a-z0-9-]{1,64}\z/', $id) !== 1) {
            return null;
        }
        $path = InstalledCatalogue::path() . self::DIRECTORY . $id . '.json';
        $bytes = is_file($path) ? file_get_contents($path) : false;
        $data = $bytes === false ? null : json_decode($bytes, true, 8);
        return is_array($data) ? $data : null;
    }

    /** @return array<string, list<array{int, int, string}>> The links of the given subjects, by digest of their text. */
    public static function read(array $ids): array
    {
        $links = [];
        foreach (array_unique($ids) as $id) {
            $data = self::file($id);
            foreach (is_array($data['texts'] ?? null) ? $data['texts'] : [] as $digest => $rows) {
                if (is_array($rows) && array_is_list($rows)) {
                    $links[$digest] = $rows;
                }
            }
            foreach (SubjectNavigation::row((string)$id)['links'] ?? [] as $digest => $extra) {
                $links[$digest] = array_merge($links[$digest] ?? [], $extra);
                sort($links[$digest]);
            }
        }
        return $links;
    }

    /** Write the links of one text in the piece that starts at this byte. All of them, or none when one is not usable. */
    public static function write(string $piece, int $from, array $rows): string
    {
        $last = 0;
        foreach ($rows as $row) {
            if (!is_array($row) || count($row) !== 3 || !is_int($row[0] ?? null) || !is_int($row[1] ?? null) || $row[0] < $last || $row[1] <= $row[0]
                || !is_string($row[2] ?? null) || preg_match('/\A(?:article|subject)-[0-9a-f]{24}\z/', $row[2]) !== 1) {
                return $piece;
            }
            $last = $row[1];
        }
        $written = $piece;
        foreach (array_reverse($rows) as [$start, $end, $target]) {
            $word = $start < $from || $end > $from + strlen($piece) ? '' : substr($piece, $start - $from, $end - $start);
            if ($word === '' || !mb_check_encoding($word, 'UTF-8') || strpbrk($word, "[]()\r\n") !== false) {
                continue;
            }
            $written = substr($written, 0, $start - $from) . "[$word]($target)" . substr($written, $end - $from);
        }
        return $written;
    }
}
