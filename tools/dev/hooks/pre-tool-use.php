<?php
declare(strict_types=1);

function preToolUse(array $event, array $actions): ?string
{
    if (($event['hook_event_name'] ?? '') !== 'PreToolUse') {
        return null;
    }
    foreach ($actions as $name => $action) {
        try {
            $reason = $action($event);
            if ($reason !== null) {
                return $reason;
            }
        } catch (Throwable) {
            return "PreToolUse action $name failed.";
        }
    }
    return null;
}

if (realpath($_SERVER['SCRIPT_FILENAME']) !== __FILE__) {
    return;
}

try {
    $actions = [
        'interpreter' => require __DIR__ . '/actions/interpreter.php',
    ];
    $reason = preToolUse(json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR), $actions);
} catch (Throwable) {
    $reason = 'PreToolUse could not load its actions or read the event.';
}
if ($reason !== null) {
    echo json_encode(['hookSpecificOutput' => [
        'hookEventName' => 'PreToolUse',
        'permissionDecision' => 'deny',
        'permissionDecisionReason' => $reason,
    ]], JSON_THROW_ON_ERROR), PHP_EOL;
}
