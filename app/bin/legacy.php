<?php

declare(strict_types=1);

use App\PrivateV1\ArticleOverlay;

if (PHP_SAPI !== 'cli') {
    exit(1);
}

try {
    require dirname(__DIR__) . '/vendor/autoload.php';
    $input = json_decode(stream_get_contents(STDIN, 1024), true, 4, JSON_THROW_ON_ERROR);
    $id = $input['id'] ?? null;
    if (!is_string($id) || !preg_match('/\A[A-Za-z0-9-]{1,64}\z/', $id)) {
        echo '{"status":404}';
        return;
    }
    $home = getenv('OS_PRIVATE_HOME');
    if (!is_string($home) || realpath($home) !== $home) {
        throw new RuntimeException('Private instance unavailable.');
    }
    $data = $home . '/data';
    foreach ([$home, $data] as $directory) {
        if (!is_dir($directory) || is_link($directory) || fileowner($directory) !== posix_geteuid()
            || (fileperms($directory) & 0077) !== 0) {
            throw new RuntimeException('Private directory unavailable.');
        }
    }
    $path = $data . '/state.json';
    if (!file_exists($path) && !is_link($path)) {
        echo '{"status":404}';
        return;
    }
    // Store publishes complete state files by atomic rename. Read one immutable inode
    // without holding the PHP directory lock across a SQLite write transaction.
    if (is_link($path) || !is_file($path) || ($handle = @fopen($path, 'rb')) === false) {
        throw new RuntimeException('Private snapshot unavailable.');
    }
    try {
        $info = fstat($handle);
        if ($info === false || ($info['mode'] & 0170077) !== 0100000 || $info['uid'] !== posix_geteuid()) {
            throw new RuntimeException('Private snapshot unavailable.');
        }
        $bytes = stream_get_contents($handle);
    } finally {
        fclose($handle);
    }
    $envelope = json_decode($bytes, true, 512, JSON_THROW_ON_ERROR);
    $payload = $envelope['payload'] ?? null;
    if (!is_array($envelope) || count($envelope) !== 3 || ($envelope['version'] ?? null) !== 1
        || !is_string($payload) || !is_string($envelope['sha256'] ?? null)
        || !hash_equals(hash('sha256', "1\n" . $payload), $envelope['sha256'])) {
        throw new RuntimeException('Invalid legacy snapshot.');
    }
    $state = json_decode($payload, true, 512, JSON_THROW_ON_ERROR);
    $state = App\PrivateV1\BundledKnowledge::includeIn($state, []);
    $origin = ArticleOverlay::origin($state, $id);
    echo json_encode($origin === null ? ['status'=>404] : ['status'=>200, 'origin'=>$origin], JSON_THROW_ON_ERROR);
} catch (Throwable) {
    echo '{"status":503}';
}
