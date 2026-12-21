<?php
declare(strict_types=1);

return static function (array $event): ?string {
    if (($event['tool_name'] ?? '') !== 'Bash') {
        return null;
    }
    $interpreters = [
        'py' => 'python3', 'php' => 'php', 'sh' => 'bash', 'bash' => 'bash',
        'js' => 'node', 'mjs' => 'node', 'cjs' => 'node', 'ps1' => 'pwsh',
        'rb' => 'ruby', 'pl' => 'perl', 'zsh' => 'zsh',
    ];
    // Only inspect command positions. Quoted arguments may contain shell operators.
    $words = <<<'REGEX'
    ~\G(?:[ \t\r]+|\#[^\n]*|([;&|()\n]+)|((?:[^ \t\r\n;&|()'"\\]+|'[^']*'|"(?:[^"\\]|\\.)*"|\\.)+))~
    REGEX;
    $command = $event['tool_input']['command'];
    $head = true;
    $offset = 0;
    while (preg_match($words, $command, $match, 0, $offset)) {
        $offset += strlen($match[0]);
        if (!empty($match[1])) {
            $head = true;
            continue;
        }
        if (!$head || !isset($match[2])) {
            continue;
        }
        $word = str_replace(["'", '"'], '', $match[2]);
        if (preg_match('/^[A-Za-z_][A-Za-z0-9_]*=/', $word)
            || in_array($word, ['env', '/usr/bin/env', 'command', 'exec', '!', '--'], true)) {
            continue;
        }
        $head = false;
        $extension = strtolower(pathinfo($word, PATHINFO_EXTENSION));
        if (isset($interpreters[$extension])) {
            return "Name the interpreter before the script path, for example $interpreters[$extension].";
        }
    }
    return null;
};
