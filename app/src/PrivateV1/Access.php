<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use JsonException;
use Random\RandomException;
use SensitiveParameter;

final readonly class Access
{
    private const ROLES = ['founder', 'author', 'reviewer', 'validator', 'worker'];
    private const KEY_PATTERN = '/\A[0-9a-f]{64}\z/';
    private const NAME = '[a-z][a-z0-9-]{0,62}';
    private const DELEGATION_PREFIX = 'delegate.';
    private const SIGNING_SEED = 'delegation-signing.key';
    private const DELEGATION_FORMAT = 'os-private-delegation/1';
    public const MAX_DELEGATION_SECONDS = 86400;
    private const DELEGATED_OPERATIONS = [
        'author' => ['list', 'submit'],
        'reviewer' => ['list', 'assess'],
        'validator' => ['list', 'allow', 'approve', 'changes', 'reject', 'withdraw'],
    ];

    private string $directory;

    public function __construct(string $directory)
    {
        if ($directory === '' || str_contains($directory, "\0")) {
            throw new DomainException('Invalid key directory.');
        }

        if (!str_starts_with($directory, '/')) {
            $workingDirectory = getcwd();
            if ($workingDirectory === false) {
                throw new DomainException('Cannot locate the key directory.');
            }
            $directory = $workingDirectory . '/' . $directory;
        }

        $this->directory = $directory;
        $this->privateDirectory();
    }

    public function issue(string $role): void
    {
        $this->requireRole($role);
        $this->withDirectoryLock(LOCK_EX, function (string $directory) use ($role): void {
            $path = $directory . '/' . $role . '.key';
            // Check the link itself before PHP resolves the path for fopen().
            if (@lstat($path) !== false) {
                throw new DomainException('A role key entry already exists.');
            }
            try {
                $key = bin2hex(random_bytes(32));
            } catch (RandomException) {
                throw new DomainException('Cannot generate an access key.');
            }

            $previousMask = umask(0077);
            try {
                $file = @fopen($path, 'xb');
            } finally {
                umask($previousMask);
            }
            if ($file === false) {
                throw new DomainException('Cannot create the role key exclusively.');
            }

            $written = false;
            try {
                $stat = @fstat($file);
                $this->requirePrivateFile($stat);
                if (@fwrite($file, $key) !== strlen($key) || !@fsync($file)) {
                    throw new DomainException('Cannot write the role key.');
                }
                $written = true;
            } finally {
                fclose($file);
                if (!$written) {
                    @unlink($path);
                }
            }
        });
    }

    public function revoke(string $role): void
    {
        $this->requireRole($role);
        $this->withDirectoryLock(LOCK_EX, function (string $directory) use ($role): void {
            $path = $directory . '/' . $role . '.key';
            $stat = @lstat($path);
            if ($stat === false) {
                return;
            }
            $this->requirePrivateFile($stat);
            if (!@unlink($path)) {
                throw new DomainException('Cannot revoke the role key.');
            }
        });
    }

    /**
     * The caller must enforce mission and operation scope at the point of use.
     * @return array{id: string, role: string, controller?: string, mission?: string, operations?: list<string>, expires?: int}
     */
    public function authenticate(#[SensitiveParameter] string $key): array
    {
        if (preg_match(self::KEY_PATTERN, $key) === 1) {
            return $this->withDirectoryLock(LOCK_SH, fn (string $directory): array =>
                $this->roleActor($directory, $key));
        }
        if (preg_match('/\Ad1\.(' . self::NAME . ')\.[0-9a-f]{64}\z/', $key, $parts) !== 1) {
            throw new DomainException('Invalid access key.');
        }
        $id = $parts[1];
        return $this->withDirectoryLock(LOCK_SH, function (string $directory) use ($key, $id): array {
            $path = $directory . '/' . self::DELEGATION_PREFIX . $id;
            if (@lstat($path) === false) {
                throw new DomainException('Invalid access key.');
            }
            $grant = $this->readDelegation($path, $id, $this->signingKeys($directory));
            if ($grant['revoked'] !== null || $grant['expires'] <= time()
                || !hash_equals($grant['keyDigest'], hash('sha256', $key))) {
                throw new DomainException('Invalid access key.');
            }
            return array_intersect_key($grant, array_flip(['id', 'role', 'controller', 'mission', 'operations', 'expires']));
        });
    }

    /**
     * The administrator must hold the instance lock and verify the mission exists
     * in Workflow before issuing a key.
     * @param list<string> $operations
     */
    public function issueDelegation(
        #[SensitiveParameter] string $founderKey,
        string $id,
        string $role,
        string $controller,
        string $mission,
        array $operations,
        int $expires,
    ): array {
        return $this->withDirectoryLock(LOCK_EX, function (string $directory, $lock) use (
            $founderKey, $id, $role, $controller, $mission, $operations, $expires
        ): array {
            $this->requireFounder($directory, $founderKey);
            $this->requireDelegationId($id);
            $issued = time();
            if (preg_match('/\A' . self::NAME . '\z/', $controller) !== 1
                || preg_match('/\AM[1-9][0-9]{0,18}\z/', $mission) !== 1
                || !isset(self::DELEGATED_OPERATIONS[$role])
                || $operations === [] || !array_is_list($operations)
                || array_filter($operations, static fn ($value) => !is_string($value)) !== []
                || count(array_unique($operations)) !== count($operations)
                || array_diff($operations, self::DELEGATED_OPERATIONS[$role]) !== []
                || $expires <= $issued || $expires > $issued + self::MAX_DELEGATION_SECONDS) {
                throw new DomainException('Invalid delegation scope or expiry.');
            }

            $path = $directory . '/' . self::DELEGATION_PREFIX . $id;
            if (@lstat($path) !== false) {
                throw new DomainException('This delegation identifier has already been used.');
            }
            $keys = $this->signingKeys($directory, $lock);
            foreach ($this->readDelegations($directory, $keys) as $existing) {
                // Keep group assignments after expiry and revocation so past work
                // cannot acquire a second role under the same controller.
                if ($existing['mission'] === $mission && $existing['controller'] === $controller
                    && $existing['role'] !== $role) {
                    throw new DomainException('This controller already holds an incompatible role for the mission.');
                }
            }

            $key = 'd1.' . $id . '.' . bin2hex(random_bytes(32));
            $grant = [
                'id' => $id, 'role' => $role, 'controller' => $controller, 'mission' => $mission,
                'operations' => $operations, 'expires' => $expires, 'issued' => $issued, 'revoked' => null,
                'keyDigest' => hash('sha256', $key),
            ];
            $stage = $directory . '/.delegation-' . bin2hex(random_bytes(16)) . '.pending';
            if (!@mkdir($stage, 0700)) {
                throw new DomainException('Cannot stage the delegation.');
            }
            try {
                $this->writePrivateFile($stage . '/key', $key);
                $this->writePrivateFile($stage . '/grant.json', $this->seal($grant, $keys));
                $this->syncDirectory($stage);
                if (!@rename($stage, $path)) {
                    throw new DomainException('Cannot publish the delegation.');
                }
            } finally {
                if (is_dir($stage)) {
                    @unlink($stage . '/key');
                    @unlink($stage . '/grant.json');
                    @rmdir($stage);
                }
            }
            $this->syncHandle($lock);
            unset($grant['keyDigest']);
            return $grant;
        });
    }

    /** The administrator must hold the exclusive instance lock. */
    public function revokeDelegation(#[SensitiveParameter] string $founderKey, string $id): array
    {
        return $this->withDirectoryLock(LOCK_EX, function (string $directory) use ($founderKey, $id): array {
            $this->requireFounder($directory, $founderKey);
            $this->requireDelegationId($id);
            $path = $directory . '/' . self::DELEGATION_PREFIX . $id;
            if (@lstat($path) === false) {
                throw new DomainException('Unknown delegation.');
            }
            $keys = $this->signingKeys($directory);
            $grant = $this->readDelegation($path, $id, $keys);
            if ($grant['revoked'] === null) {
                $grant['revoked'] = time();
                $this->replacePrivateFile($path . '/grant.json', $this->seal($grant, $keys));
            }
            // Make the signed revocation durable before removing the credential.
            $this->syncDirectory($path);
            if (@lstat($path . '/key') !== false && !@unlink($path . '/key')) {
                throw new DomainException('Delegation revoked. Cannot remove the credential file.');
            }
            $this->syncDirectory($path);
            unset($grant['keyDigest']);
            return $grant;
        });
    }

    public function listDelegations(#[SensitiveParameter] string $founderKey): array
    {
        return $this->withDirectoryLock(LOCK_SH, function (string $directory) use ($founderKey): array {
            $this->requireFounder($directory, $founderKey);
            $keys = @lstat($directory . '/' . self::SIGNING_SEED) === false
                ? null : $this->signingKeys($directory);
            $grants = $this->readDelegations($directory, $keys);
            foreach ($grants as &$grant) {
                unset($grant['keyDigest']);
            }
            return $grants;
        });
    }

    public function availableRoles(): array
    {
        return $this->withDirectoryLock(LOCK_SH, function (string $directory): array {
            $keys = [];
            foreach (self::ROLES as $role) {
                $keys[$role] = $this->readKey($directory . '/' . $role . '.key');
            }
            return array_map(static fn($key) => $key !== null && count(array_keys($keys, $key, true)) === 1, $keys);
        });
    }

    private function requireRole(string $role): void
    {
        if (!in_array($role, self::ROLES, true)) {
            throw new DomainException('Unknown access role.');
        }
    }

    private function roleActor(string $directory, #[SensitiveParameter] string $key): array
    {
        $actor = null;
        foreach (self::ROLES as $role) {
            $stored = $this->readKey($directory . '/' . $role . '.key');
            if ($stored !== null && hash_equals($stored, $key)) {
                if ($actor !== null) {
                    throw new DomainException('Invalid access key.');
                }
                $actor = ['id' => $role, 'role' => $role];
            }
        }
        return $actor ?? throw new DomainException('Invalid access key.');
    }

    private function requireFounder(string $directory, #[SensitiveParameter] string $key): void
    {
        if (preg_match(self::KEY_PATTERN, $key) !== 1 || $this->roleActor($directory, $key)['role'] !== 'founder') {
            throw new DomainException('Founder access required.');
        }
    }

    private function requireDelegationId(string $id): void
    {
        if (preg_match('/\A' . self::NAME . '\z/', $id) !== 1 || in_array($id, self::ROLES, true)) {
            throw new DomainException('Invalid delegation identifier.');
        }
    }

    private function signingKeys(string $directory, $creationLock = null): string
    {
        if (!extension_loaded('sodium')) {
            throw new DomainException('The sodium extension is required for delegations.');
        }
        $path = $directory . '/' . self::SIGNING_SEED;
        if (@lstat($path) === false && $creationLock !== null) {
            // Losing the authority file requires explicit recovery if grants exist.
            $this->readDelegations($directory, null);
            $this->replacePrivateFile($path, bin2hex(random_bytes(32)));
            $this->syncHandle($creationLock);
        }
        $seed = $this->readKey($path);
        if ($seed === null) {
            throw new DomainException('Delegation signing authority unavailable.');
        }
        return sodium_crypto_sign_seed_keypair(hex2bin($seed));
    }

    private function readDelegations(string $directory, #[SensitiveParameter] ?string $keys): array
    {
        $entries = @scandir($directory);
        if ($entries === false) {
            throw new DomainException('Cannot list delegations.');
        }
        $grants = [];
        foreach ($entries as $entry) {
            if (str_starts_with($entry, self::DELEGATION_PREFIX)) {
                $id = substr($entry, strlen(self::DELEGATION_PREFIX));
                $this->requireDelegationId($id);
                if ($keys === null) {
                    throw new DomainException('Delegation signing authority unavailable.');
                }
                $grants[] = $this->readDelegation($directory . '/' . $entry, $id, $keys);
            }
        }
        return $grants;
    }

    private function readDelegation(string $path, string $id, #[SensitiveParameter] string $keys): array
    {
        $this->requirePrivateDirectory(@lstat($path));
        $bytes = $this->readPrivateFile($path . '/grant.json', 4097);
        try {
            $record = json_decode($bytes ?? '', true, 8, JSON_THROW_ON_ERROR);
            $grant = $record['grant'] ?? null;
            $signature = $record['signature'] ?? null;
            if (is_array($grant) && ($grant['id'] ?? null) === $id && is_string($signature)
                && preg_match('/\A[0-9a-f]{128}\z/', $signature) === 1
                && sodium_crypto_sign_verify_detached(
                    hex2bin($signature), $this->signingMessage($grant), sodium_crypto_sign_publickey($keys)
                )) {
                return $grant;
            }
        } catch (JsonException) {
            // Malformed records and invalid signatures both fail closed.
        }
        throw new DomainException('Invalid signed delegation.');
    }

    private function signingMessage(array $grant): string
    {
        return self::DELEGATION_FORMAT . "\n" . json_encode($grant, JSON_THROW_ON_ERROR);
    }

    private function seal(array $grant, #[SensitiveParameter] string $keys): string
    {
        $signature = sodium_crypto_sign_detached($this->signingMessage($grant), sodium_crypto_sign_secretkey($keys));
        return json_encode(['grant' => $grant, 'signature' => bin2hex($signature)], JSON_THROW_ON_ERROR);
    }

    private function replacePrivateFile(string $path, #[SensitiveParameter] string $contents): void
    {
        $pending = dirname($path) . '/.delegation-' . bin2hex(random_bytes(16)) . '.pending';
        $this->writePrivateFile($pending, $contents);
        try {
            if (!@rename($pending, $path)) {
                throw new DomainException('Cannot publish the private delegation file.');
            }
        } finally {
            if (is_file($pending)) {
                @unlink($pending);
            }
        }
    }

    private function writePrivateFile(string $path, #[SensitiveParameter] string $contents): void
    {
        $previousMask = umask(0077);
        try {
            $file = @fopen($path, 'xb');
        } finally {
            umask($previousMask);
        }
        if ($file === false) {
            throw new DomainException('Cannot create a private delegation file.');
        }
        $written = false;
        try {
            $this->requirePrivateFile(@fstat($file));
            if (@fwrite($file, $contents) !== strlen($contents) || !@fsync($file)) {
                throw new DomainException('Cannot write the private delegation file.');
            }
            $written = true;
        } finally {
            fclose($file);
            if (!$written) {
                @unlink($path);
            }
        }
    }

    private function syncDirectory(string $path): void
    {
        $directory = @fopen($path, 'rb');
        if ($directory === false) {
            throw new DomainException('Cannot open a delegation directory.');
        }
        try {
            $this->syncHandle($directory);
        } finally {
            fclose($directory);
        }
    }

    private function syncHandle($directory): void
    {
        if (!@fsync($directory)) {
            throw new DomainException('Delegation durability is uncertain. Check the current grant before retrying.');
        }
    }

    private function privateDirectory(): string
    {
        clearstatcache(true);
        $path = '/';
        foreach (explode('/', $this->directory) as $part) {
            if ($part === '' || $part === '.') {
                continue;
            }
            if ($part === '..') {
                $path = dirname($path);
                continue;
            }
            $path = rtrim($path, '/') . '/' . $part;
            $stat = @lstat($path);
            if ($stat === false || ($stat['mode'] & 0170000) !== 0040000) {
                throw new DomainException('The key directory must exist without symbolic links.');
            }
        }
        $this->requirePrivateDirectory(@lstat($path));

        return $path;
    }

    private function withDirectoryLock(int $mode, callable $operation): mixed
    {
        $directory = $this->privateDirectory();
        $lock = @fopen($directory, 'rb');
        if ($lock === false) {
            throw new DomainException('Cannot open the key directory.');
        }
        try {
            if (!@flock($lock, $mode)) {
                throw new DomainException('Cannot lock the key directory.');
            }
            // Recheck the directory after obtaining the lock and refresh key metadata.
            $current = $this->privateDirectory();
            $named = @lstat($current);
            $opened = @fstat($lock);
            $this->requirePrivateDirectory($opened);
            if ($named === false || $opened['dev'] !== $named['dev'] || $opened['ino'] !== $named['ino']) {
                throw new DomainException('The key directory changed.');
            }

            return $operation($current, $lock);
        } finally {
            fclose($lock);
        }
    }

    private function requirePrivateDirectory(array|false $stat): void
    {
        if ($stat === false || ($stat['mode'] & 0177777) !== 0040700 || $stat['uid'] !== posix_geteuid()) {
            throw new DomainException('The key directory must be owned by this user with mode 0700.');
        }
    }

    private function requirePrivateFile(array|false $stat): void
    {
        if ($stat === false || ($stat['mode'] & 0177777) !== 0100600
            || $stat['uid'] !== posix_geteuid() || $stat['nlink'] !== 1) {
            throw new DomainException('The credential or grant must be a private regular file owned by this user.');
        }
    }

    private function readKey(string $path): ?string
    {
        $key = $this->readPrivateFile($path, 65);
        return $key !== null && preg_match(self::KEY_PATTERN, $key) === 1 ? $key : null;
    }

    private function readPrivateFile(string $path, int $limit): ?string
    {
        $named = @lstat($path);
        if ($named === false) {
            return null;
        }
        $this->requirePrivateFile($named);
        $file = @fopen($path, 'rb');
        if ($file === false) {
            throw new DomainException('Cannot open the private credential or grant.');
        }
        try {
            $opened = @fstat($file);
            $this->requirePrivateFile($opened);
            if ($opened['dev'] !== $named['dev'] || $opened['ino'] !== $named['ino']) {
                throw new DomainException('The private credential or grant changed.');
            }
            $contents = @stream_get_contents($file, $limit);
            if ($contents === false) {
                throw new DomainException('Cannot read the private credential or grant.');
            }

            return $contents;
        } finally {
            fclose($file);
        }
    }
}
