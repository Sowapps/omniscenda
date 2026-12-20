<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

interface JsonCodec
{
    /** Reject numbers the implementation cannot represent and encode exactly. */
    public function decode(string $bytes): mixed;
    public function encode(mixed $value): string;
}
