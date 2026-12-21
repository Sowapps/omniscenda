<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** @internal Signals unavailable required content in an otherwise valid page document. */
final class RequiredPageContentUnavailable extends DomainException
{
}
