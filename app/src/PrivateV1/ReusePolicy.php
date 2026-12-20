<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class ReusePolicy
{
    public static function credited(array $rule): bool
    {
        return is_string($rule['attribution'] ?? null)
            && preg_match('/(?![\x{115F}\x{1160}\x{3164}\x{FFA0}])[\p{L}\p{N}]/u', $rule['attribution']) === 1;
    }

    private const ACTORS = ['visitor', 'founder', 'author', 'reviewer', 'validator'];

    public static function allows(array $rule, string $actor, string $action): bool
    {
        if (!in_array($actor, self::ACTORS, true) || ($rule['revoked'] ?? null) !== false || self::expired($rule)) {
            return false;
        }

        $read = $rule['read'] ?? null;
        $reference = $rule['reference'] ?? null;
        $quote = $rule['quote'] ?? null;
        $export = $rule['export'] ?? null;
        $attribution = $rule['attribution'] ?? null;

        if (!is_bool($read) || !is_bool($reference) || !is_bool($quote) || !is_bool($export)
            || !is_string($attribution)) {
            return false;
        }

        return match ($action) {
            'read' => $read,
            'reference' => $reference,
            'quote', 'export' => $rule[$action] && $read && $reference
                && self::credited($rule),
            default => false,
        };
    }

    private static function expired(array $rule): bool
    {
        $end = $rule['expires_at'] ?? null;
        if ($end === null) {
            return false;
        }
        if (is_int($end)) {
            return $end <= time();
        }
        if (!is_string($end) || !preg_match('/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$/D', $end)) {
            return true;
        }
        $date = \DateTimeImmutable::createFromFormat(\DateTimeInterface::ATOM, $end);
        return !$date || \DateTimeImmutable::getLastErrors() || $date->getTimestamp() <= time();
    }
}
