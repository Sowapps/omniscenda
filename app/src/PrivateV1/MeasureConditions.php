<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Conditions read from the measured fact itself. The same rules serve every knowledge. */
final class MeasureConditions
{
    public static function forFact(?string $date, bool $antenna, array $qualifiers = []): array
    {
        $conditions = [];
        if ($date !== null) {
            $conditions['datePrecision'] = match (strlen($date)) {
                4 => 'year', 7 => 'month', 10 => 'day',
            };
        }
        if ($antenna) {
            $conditions['heightConvention'] = 'including_antenna';
        }
        if ($qualifiers !== []) {
            $conditions['qualifiers'] = $qualifiers;
        }
        return $conditions === [] ? [] : ['conditions'=>$conditions];
    }
}
