<?php

declare(strict_types=1);

use App\PrivateV1\{Access, Http, ReadingHttp, Reconsider, Service, Store, Visitor};
use Symfony\Component\HttpFoundation\Request;

ini_set('display_errors', '0');
umask(0077);
if (PHP_SAPI === 'cli' && ($argv[1] ?? '') === 'runtime') {
    echo json_encode([PHP_VERSION_ID, PHP_INT_SIZE, get_loaded_extensions(),
        function_exists('pcntl_exec'), function_exists('posix_geteuid'),
        extension_loaded('FFI') && function_exists('proc_open')], JSON_THROW_ON_ERROR), PHP_EOL;
    exit;
}
require dirname(__DIR__) . '/vendor/autoload.php';

$home = getenv('OS_PRIVATE_HOME') ?: dirname(__DIR__, 2) . '/local/private-v1';
if (PHP_SAPI === 'cli-server') {
    Http::serve(Request::createFromGlobals(), $home);
    return;
}
if (PHP_SAPI !== 'cli') {
    exit(1);
}

try {
    $cmd = $argv[1] ?? 'help';
    if ($cmd === 'help') {
        echo <<<'HELP'
        Run php bin/private.php COMMAND from the platform root.
        init                    Create private data and key directories and the founder key
        project KEY_FILE        Install the bundled project article if absent (founder only)
        issue ROLE              Issue a new local credential (founder, author, reviewer, validator, worker)
        revoke ROLE             Revoke the current credential
        grants help             Manage named mission grants with the founder credential on stdin
        runtime                 Print CLI runtime capabilities
        trace-projection        Read a private snapshot on stdin and return audit bindings
        serve                   Run on http://127.0.0.1:18090/ (override with OS_PRIVATE_PORT)
        /reader/ is anonymous by default. OS_READER_MODE=restricted disables visitor access.
        call OP KEY_FILE        Read a JSON object from standard input
        reader PATH             Read public history, citations or notices as JSON without a role key
        backup FILE             Create a new verified snapshot (no keys)
        restore FILE            Restore into an initialized instance with empty data
        OS_PRIVATE_HOME overrides the instance directory. Use an absolute path.

        HELP;
        exit;
    }
    if ($cmd === 'trace-projection') {
        set_error_handler(static function (int $number, string $message): never {
            throw new ErrorException($message, 0, $number);
        });
        $snapshot = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
        echo json_encode(App\PrivateV1\PublicRead::trace($snapshot), JSON_THROW_ON_ERROR), PHP_EOL;
        exit;
    }
    if ($cmd === 'grants') {
        manageGrants(array_slice($argv, 1));
        exit;
    }
    if (!str_starts_with($home, '/')) {
        throw new RuntimeException('An absolute directory is required.');
    }
    if ($cmd === 'init') {
        if (file_exists($home) || !mkdir($home, 0700, true)
            || !mkdir("$home/data", 0700) || !mkdir("$home/keys", 0700)) {
            throw new RuntimeException('Choose a new private directory.');
        }
        (new Service($home))->grant('founder', true);
        echo "Initialized. Founder key file: $home/keys/founder.key\n";
        exit;
    }
    $service = new Service($home);
    $arg = $argv[2] ?? '';
    switch ($cmd) {
        case 'serve':
            pcntl_exec(PHP_BINARY, ['-d','display_errors=0','-d','post_max_size=300K',
                '-S',Http::address(),'-t', dirname(__DIR__) . '/public/workspace', __FILE__]);
            throw new RuntimeException('Could not launch PHP.');
        case 'issue':
        case 'revoke':
            $service->grant($arg, $cmd === 'issue');
            break;
        case 'project':
        case 'call':
            $file = $cmd === 'project' ? $arg : ($argv[3] ?? '');
            if (!is_file($file) || is_link($file)) {
                throw new RuntimeException('Key file required.');
            }
            $key = trim((string)file_get_contents($file, false, null, 0, 257));
            if ($cmd === 'project') {
                echo json_encode($service->installProject($key), JSON_THROW_ON_ERROR), "\n";
                break;
            }
            $body = stream_get_contents(STDIN, Service::MAX_BYTES + 1);
            $result = $service->call($key, $arg, $body);
            echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
            break;
        case 'reader':
            $path = explode('?', $arg, 2)[0];
            if (!str_starts_with($path, '/api/reader/') || !preg_match(ReadingHttp::ROUTE, $path)
                || str_contains($arg, '#') || strlen($arg) > 2048) {
                throw new DomainException('Expected an API history, sources or notices path.');
            }
            $response = Visitor::serve(Request::create($arg, 'GET'), $path, $home);
            fwrite($response->isSuccessful() ? STDOUT : STDERR, $response->getContent() . "\n");
            exit($response->isSuccessful() ? 0 : 1);
        case 'backup':
            (new Store("$home/data"))->backup($arg);
            break;
        case 'restore':
            (new Store("$home/data"))->restore($arg, Reconsider::onRestore(...));
            break;
        default:
            throw new DomainException('Unknown command. Run help for usage.');
    }
} catch (Throwable $e) {
    $error = $e instanceof DomainException || $e instanceof RuntimeException
        ? $e->getMessage() : 'Invalid input or unavailable service.';
    fwrite(STDERR, json_encode(['error'=>$error]) . "\n");
    exit(1);
}

function manageGrants(array $argv): void
{
    $argc = count($argv);
    $command = $argv[1] ?? 'help';
    if ($command === 'help' && $argc <= 2) {
        echo <<<'HELP'
        Set OS_PRIVATE_HOME to the absolute path of an initialized instance.
        Supply the current founder key through standard input using file redirection.

        php bin/private.php grants list < "$OS_PRIVATE_HOME/keys/founder.key"
        php bin/private.php grants issue ID ROLE CONTROLLER MISSION EXPIRES OP [OP ...] < "$OS_PRIVATE_HOME/keys/founder.key"
        php bin/private.php grants revoke ID < "$OS_PRIVATE_HOME/keys/founder.key"

        EXPIRES is an integer Unix timestamp in the next 24 hours.
        ID and CONTROLLER are lowercase slugs beginning with a letter.
        The IDs founder, author, reviewer, validator and worker are reserved.
        Include list explicitly for a browser session. Its scoped view is read-only.
        The new credential is available only in the instance's keys/delegate.ID/key file.

        HELP;
        exit;
    }

    $mode = match (true) {
        $command === 'issue' && $argc >= 8, $command === 'revoke' && $argc === 3 => LOCK_EX,
        $command === 'list' && $argc === 2 => LOCK_SH,
        default => throw new DomainException('Invalid command or arguments. Run help for usage.'),
    };

    $home = getenv('OS_PRIVATE_HOME');
    if ($home === false || !str_starts_with($home, '/') || realpath($home) !== rtrim($home, '/')) {
        throw new DomainException('Set OS_PRIVATE_HOME to an absolute, canonical instance directory.');
    }
    new Service($home);
    $input = stream_get_contents(STDIN, 67);
    if ($input === false || preg_match('/\A[0-9a-f]{64}(?:\r?\n)?\z/', $input) !== 1) {
        throw new DomainException('The current founder key is required on standard input.');
    }
    $founderKey = rtrim($input, "\r\n");
    unset($input);

    // Match Service::locked: lock the instance directory inode before touching keys or data.
    $root = @fopen($home, 'r');
    if ($root === false) {
        throw new DomainException('Cannot open the instance directory.');
    }
    try {
        if (!@flock($root, $mode)) {
            throw new DomainException('Cannot lock the instance directory.');
        }
        clearstatcache(true);
        $named = @lstat(rtrim($home, '/'));
        $opened = @fstat($root);
        if ($named === false || $opened === false || $opened['dev'] !== $named['dev']
            || $opened['ino'] !== $named['ino'] || ($named['mode'] & 0170000) !== 0040000) {
            throw new DomainException('The instance directory changed.');
        }
        new Service($home);
        $access = new Access($home . '/keys');
        if ($command === 'issue') {
            if ($access->authenticate($founderKey)['role'] !== 'founder') {
                throw new DomainException('Founder access required.');
            }
            [, , $id, $role, $controller, $mission, $timestamp] = $argv;
            $expires = filter_var($timestamp, FILTER_VALIDATE_INT);
            if (!ctype_digit($timestamp) || $expires === false) {
                throw new DomainException('Expiry must be an integer Unix timestamp.');
            }
            (new Store($home . '/data'))->transaction(static function (array $state) use ($mission): array {
                $row = $state['missions'][$mission] ?? null;
                if (($row['id'] ?? null) !== $mission || isset($row['research'])) {
                    throw new DomainException('A native Workflow mission is required.');
                }
                return [];
            });
            $result = $access->issueDelegation($founderKey, $id, $role, $controller, $mission, array_slice($argv, 7), $expires);
            $result['keyFile'] = 'keys/delegate.' . $id . '/key';
        } elseif ($command === 'revoke') {
            $result = $access->revokeDelegation($founderKey, $argv[2]);
        } else {
            $result = $access->listDelegations($founderKey);
        }
    } finally {
        fclose($root);
    }
    echo json_encode($result, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR), "\n";
}
