<?php

declare(strict_types=1);

namespace App\PrivateV1 {
    // All readers see the same clock, so the exact expiry boundary needs no sleep.
    function microtime(bool $asFloat = false): string|float
    {
        return $asFloat ? $GLOBALS['editionClock'] : \microtime();
    }

    function time(): int
    {
        return (int)$GLOBALS['editionClock'];
    }

    function hash_file(string $algo, string $filename, bool $binary = false): string|false
    {
        if (str_ends_with($filename, '/catalogue/knowledges.sha256')
            && --$GLOBALS['editionInventoryReads'] === 0) {
            ++$GLOBALS['editionClock'];
        }
        return \hash_file($algo, $filename, $binary);
    }
}

namespace {
    use App\PrivateV1\{PageEdition, PageHttp, PageLibrary, PageMedia, ReusePolicy, StoragePath, Store};

    function check(bool $condition, string $message): void
    {
        if (!$condition) {
            throw new RuntimeException($message);
        }
    }

    function article(string $id, array $policy, array $sourcePolicy): array
    {
        return [
            'id'=>$id, 'slug'=>$id, 'title'=>"Fixture $id", 'kind'=>'subject', 'type'=>'Article', 'lang'=>'en',
            'revision'=>1, 'published'=>true, 'allowed'=>true, 'lead'=>"Lead for $id.",
            'leadRefs'=>['source'], 'sections'=>[['heading'=>'Evidence','text'=>"Passage for $id.",'refs'=>['source']]],
            'facts'=>[], 'relations'=>[], 'policy'=>$policy,
            'sources'=>[['id'=>'source','title'=>"Source for $id",'locator'=>'Page 1',
                'url'=>"https://example.invalid/$id",'policy'=>$sourcePolicy]],
        ];
    }

    function removeTree(string $directory): void
    {
        foreach (new FilesystemIterator($directory) as $entry) {
            $path = $entry->getPathname();
            if ($entry->isDir() && !$entry->isLink()) {
                removeTree($path);
            } else {
                unlink($path);
            }
        }
        rmdir($directory);
    }

    $started = hrtime(true);
    set_error_handler(static function (int $severity, string $message, string $file, int $line): bool {
        if ((error_reporting() & $severity) !== 0) {
            throw new ErrorException($message, 0, $severity, $file, $line);
        }
        return false;
    });
    $fixture = sys_get_temp_dir() . '/os-edition-cache-' . bin2hex(random_bytes(8));
    $app = dirname(__DIR__);
    $home = "$fixture/home";
    $src = "$fixture/app/src/PrivateV1";
    $catalogue = "$fixture/app/catalogue";
    $GLOBALS['editionClock'] = 1_800_000_000.0;
    $GLOBALS['editionInventoryReads'] = -1;
    $start = (int)$GLOBALS['editionClock'];
    $policy = ['read'=>true,'reference'=>true,'quote'=>false,'export'=>true,'revoked'=>false,'attribution'=>'Test'];
    $end = $start + 10;
    $timed = $policy + ['expires_at'=>$end];
    $timedIso = $policy + ['expires_at'=>gmdate('Y-m-d\TH:i:s\Z', $end)];
    $undated = $policy + ['expires_at'=>null];
    $mediaRights = ['withdrawn'=>false,'expires_at'=>$end,'display'=>true,'download'=>true,'redistribute'=>true];
    $failures = [];
    $checks = 0;
    $run = static function (string $name, callable $case) use (&$failures, &$checks): void {
        ++$checks;
        try {
            $case();
        } catch (Throwable $error) {
            $failures[] = "$name: " . $error->getMessage();
        }
    };

    umask(0077);
    try {
        foreach ([$src, "$catalogue/knowledges", "$home/data"] as $path) {
            check(mkdir($path, 0700, true), 'Cannot create disposable fixture.');
        }
        foreach (glob("$app/src/PrivateV1/*.php") as $file) {
            check(copy($file, "$src/" . basename($file)), 'Cannot copy fixture code.');
        }
        foreach (['Knowledge/JsonCodec.php', 'Knowledge/LosslessJsonCodec.php', 'ExactJson.php'] as $file) {
            require "$app/packages/php-service/src/$file";
        }
        spl_autoload_register(static function (string $class) use ($src): void {
            if (str_starts_with($class, 'App\\PrivateV1\\')) {
                require "$src/" . substr($class, strlen('App\\PrivateV1\\')) . '.php';
            }
        });

        $id = 'article-' . str_repeat('1', 24);
        $bundle = json_encode(['article'=>article($id, $policy, $policy), 'versions'=>[],
            'history'=>[['id'=>$id,'revision'=>1]]], JSON_THROW_ON_ERROR);
        file_put_contents("$catalogue/knowledges/$id.json", $bundle);
        file_put_contents("$catalogue/knowledges.sha256", hash('sha256', $bundle) . "  $id.json\n");

        $state = [
            'catalog'=>[
                'stable'=>article('stable', $policy, $policy),
                'undated'=>article('undated', $policy, $undated),
                'timed-source'=>article('timed-source', $policy, $timedIso),
                'timed-article'=>article('timed-article', $timed, $policy),
                'read-only'=>article('read-only', array_replace($policy, ['export'=>false]), $policy),
                'invalid'=>article('invalid', $policy, $policy + ['expires_at'=>'invalid']),
                'missing-revoked'=>article('missing-revoked', $policy, array_diff_key($timed, ['revoked'=>true])),
            ],
            'mediaHolds'=>['guide-tones'=>true,'guide-citation'=>true],
            'placementRights'=>$mediaRights,
        ];
        $store = new Store("$home/data");
        $save = static fn(array $next): array => $store->transaction(static function (array &$value) use ($next): array {
            $value = $next;
            return [];
        });
        $save($state);
        $stateBytes = file_get_contents("$home/data/state.json");
        $count = 0;
        $read = static function (bool $export = false, string $lang = 'en') use ($home, &$count): array {
            return PageEdition::read($home, $lang, $export, static function (array $view) use ($lang, $export, &$count): array {
                ++$count;
                $library = PageLibrary::build($view, $lang, $export);
                $library['placement'] = PageMedia::resolve(PageMedia::assets('en'), [
                    'kind'=>'figure','source'=>['provider'=>'media.asset','asset_id'=>'guide-citation'],
                    'select'=>['rendition'=>'responsive_image'],'_media_placement_rights'=>$view['placementRights'],
                ], 'en', $export);
                return $library;
            });
        };
        $directory = StoragePath::editionCache($home);
        check($directory !== null, 'Expected a private cache in the fixture.');
        $slot = "$directory/en-read.cache";
        $exportSlot = "$directory/en-export.cache";
        $lock = "$directory/en-read.lock";
        $coldTime = hrtime(true);
        $cold = $read();
        $coldMs = (hrtime(true) - $coldTime) / 1e6;
        $warmTime = hrtime(true);
        $warm = $read();
        $warmMs = (hrtime(true) - $warmTime) / 1e6;
        check($warm === $cold && $count === 1, 'Warm read must avoid rebuilding.');
        $portable = $read(true);
        $before = file_get_contents($slot);
        $beforeExport = file_get_contents($exportSlot);

        $run('pre-expiry rights', static function () use ($cold, $portable, $undated): void {
            check(ReusePolicy::allows($undated, 'visitor', 'export'), 'Nullable expiry is open-ended.');
            foreach ([$cold, $portable] as $edition) {
                foreach (['stable', 'undated', 'timed-source', 'timed-article'] as $id) {
                    check(isset($edition['pages'][$id]), "Expected visible article $id.");
                }
                check(!isset($edition['pages']['invalid']) && !isset($edition['pages']['missing-revoked']),
                    'An invalid date or missing article-policy revocation flag must deny reading.');
                check($edition['placement'] !== null, 'Media rights do not require a revocation flag.');
            }
            check(isset($cold['pages']['read-only']) && !isset($portable['pages']['read-only']),
                'Read and export must apply their own permissions.');
        });

        $run('missing and corrupt entries', static function () use ($slot, $read, $cold, $before, &$count): void {
            $envelope = unserialize(explode("\n", $before, 2)[1], ['allowed_classes'=>false]);
            $envelope['result']['assets'] = 'Invalid assets';
            $wrongShape = serialize($envelope);
            $envelope['result'] = new ArrayObject(['assets'=>[]]);
            $object = serialize($envelope);
            unlink($slot);
            foreach ([null, 'truncated', str_repeat('0', 32) . "\n{}", hash(PageEdition::SEAL, '{') . "\n{", substr_replace($before, 'x', -9, 1),
                hash(PageEdition::SEAL, 'N;') . "\nN;", hash(PageEdition::SEAL, $object) . "\n" . $object, hash(PageEdition::SEAL, $wrongShape) . "\n" . $wrongShape] as $bytes) {
                if ($bytes !== null) {
                    file_put_contents($slot, $bytes);
                }
                $previous = $count;
                check($read() === $cold && $count === $previous + 1, 'Missing or corrupt slot must rebuild.');
                check($read() === $cold && $count === $previous + 1, 'Rebuilt slot must be reusable.');
            }
        });

        $run('installed bytes stay proved on a warm visit', static function () use ($catalogue, $id, $bundle, $read, $cold, &$count): void {
            $previous = $count;
            check($read() === $cold && $count === $previous, 'The slot must be warm.');
            $inventory = file_get_contents("$catalogue/knowledges.sha256");
            $changed = str_replace('Lead for', 'Leaf for', $bundle);
            foreach ([[$changed, $inventory], [$bundle, str_replace('article-', 'article_', $inventory)], [null, $inventory]] as [$bytes, $listed]) {
                $bytes === null ? unlink("$catalogue/knowledges/$id.json") : file_put_contents("$catalogue/knowledges/$id.json", $bytes);
                file_put_contents("$catalogue/knowledges.sha256", $listed);
                try {
                    $read();
                    $refused = false;
                } catch (RuntimeException) {
                    $refused = true;
                }
                check($refused, 'Bytes that differ from the inventory must never be served, even from the cache.');
            }
            // A consistent new delivery is another catalogue: the slot is not reused.
            file_put_contents("$catalogue/knowledges/$id.json", $changed);
            file_put_contents("$catalogue/knowledges.sha256", hash('sha256', $changed) . "  $id.json\n");
            $previous = $count;
            $read();
            check($count === $previous + 1, 'A new delivery must rebuild.');
            file_put_contents("$catalogue/knowledges/$id.json", $bundle);
            file_put_contents("$catalogue/knowledges.sha256", $inventory);
            check($read() === $cold, 'The first catalogue must read as before.');
        });

        $run('over-permissive cache file', static function () use ($slot, $read, $cold, &$count): void {
            chmod($slot, 0644);
            try {
                $previous = $count;
                check($read() === $cold && $count === $previous + 1, 'Entry must be ignored and rebuilt.');
                clearstatcache(true, $slot);
                check((fileperms($slot) & 0777) === 0600, 'Rebuilt entries must be private.');
            } finally {
                chmod($slot, 0600);
            }
        });

        $run('over-permissive cache directories', static function () use ($directory, $read, $cold, &$count): void {
            foreach ([dirname($directory)=>0777, $directory=>0755] as $path=>$mode) {
                chmod($path, $mode);
                $previous = $count;
                try {
                    check($read() === $cold && $count === $previous + 1, 'Unsafe directory must disable the cache.');
                } finally {
                    chmod($path, 0700);
                }
            }
        });

        $run('unsafe lock on hit and miss', static function () use ($slot, $lock, $read, $cold, &$count): void {
            chmod($lock, 0664);
            try {
                $previous = $count;
                $hit = $read();
                unlink($slot);
                $miss = $read();
                check($hit === $cold && $miss === $cold && $count === $previous + 2 && !file_exists($slot),
                    'An unsafe lock must disable both lookup and publication.');
            } finally {
                chmod($lock, 0600);
            }
        });

        $run('non-regular and multiply linked slots', static function () use (
            $fixture, $slot, $lock, $read, $cold, $before, &$count,
        ): void {
            $target = "$fixture/cache-surrogate";
            file_put_contents($target, $before);
            foreach ([true, false] as $symbolic) {
                foreach ([$slot, $lock] as $path) {
                    if (is_file($path)) {
                        unlink($path);
                    }
                    check($symbolic ? symlink($target, $path) : link($target, $path), 'Cannot create link fixture.');
                    try {
                        $previous = $count;
                        check($read() === $cold && $count === $previous + 1, 'Linked cache component must be bypassed.');
                        check(file_get_contents($target) === $before, 'The target of a link must not be changed.');
                    } finally {
                        unlink($path);
                    }
                }
            }
            check(posix_mkfifo($lock, 0600), 'Cannot create non-regular lock fixture.');
            try {
                $previous = $count;
                check($read() === $cold && $count === $previous + 1 && !file_exists($slot),
                    'Non-regular lock must disable the cache.');
            } finally {
                unlink($lock);
            }
        });

        $run('publication problems', static function () use ($slot, $read, $cold, &$count): void {
            foreach ([$slot . '.pending', $slot] as $obstruction) {
                if (is_file($slot)) {
                    unlink($slot);
                }
                mkdir($obstruction, 0700);
                try {
                    $previous = $count;
                    check($read() === $cold && $count === $previous + 1, 'Failed publication must serve the rebuild.');
                } finally {
                    rmdir($obstruction);
                }
            }
        });

        $run('expiry on hot and cold paths', static function () use (
            $end, $start, $read, $slot, $exportSlot, $before, $beforeExport, &$count,
        ): void {
            $GLOBALS['editionClock'] = (float)$end;
            try {
                foreach ([false, true] as $export) {
                    $path = $export ? $exportSlot : $slot;
                    file_put_contents($path, $export ? $beforeExport : $before);
                    $previous = $count;
                    $after = $read($export);
                    foreach (['timed-article', 'timed-source'] as $id) {
                        check(!isset($after['pages'][$id]), "Expired article or evidence leaked: $id.");
                    }
                    check($after['placement'] === null && isset($after['pages']['stable']),
                        'Expired placement must disappear while unaffected pages survive.');
                    check($count === $previous + 1 && $read($export) === $after && $count === $previous + 1,
                        'Crossing a deadline must rebuild once.');
                    unlink($path);
                    check($read($export) === $after, 'Cold and rebuilt warm projections must agree.');
                }
            } finally {
                $GLOBALS['editionClock'] = (float)$start;
            }
        });

        $run('expiry during final warm, cold and memory verification', static function () use (
            $end, $start, $read, $slot, $before, $directory,
        ): void {
            foreach (['warm', 'cold', 'memory'] as $mode) {
                file_put_contents($slot, $before);
                if ($mode === 'cold') {
                    unlink($slot);
                } elseif ($mode === 'memory') {
                    chmod($directory, 0755);
                }
                $GLOBALS['editionClock'] = $end - 0.5;
                $GLOBALS['editionInventoryReads'] = 2;
                try {
                    $after = $read();
                    check($GLOBALS['editionClock'] >= $end && $after['placement'] === null
                        && !isset($after['pages']['timed-source']), "Final $mode verification crossed expiry.");
                } finally {
                    $GLOBALS['editionClock'] = (float)$start;
                    $GLOBALS['editionInventoryReads'] = -1;
                    chmod($directory, 0700);
                }
            }
        });

        $run('late restriction and normal entry point', static function () use (
            $home, $read, $save, $state, $slot, $exportSlot, $before, $beforeExport, $directory,
        ): void {
            file_put_contents($slot, $before);
            file_put_contents($exportSlot, $beforeExport);
            $restricted = $state;
            $restricted['catalog']['timed-source']['sources'][0]['held'] = true;
            $restricted['catalog']['timed-article']['policy']['revoked'] = true;
            $save($restricted);
            try {
                // A regional tag uses a separate slot from the test builder.
                $library = PageHttp::library($home, 'en-gb', false);
                check(!isset($library['near']) && isset(PageHttp::library($home, 'en-gb', false, true)['near']), 'Only a page carries its neighbours.');
                check(isset($library['pages']['stable']) && !isset($library['pages']['timed-source'])
                    && !isset($library['pages']['timed-article']), 'Normal reading must apply the new restrictions.');
                foreach ([false, true] as $export) {
                    $updated = $read($export);
                    check(!isset($updated['pages']['timed-source']) && !isset($updated['pages']['timed-article']),
                        'A prior cache must not restore restricted material.');
                    chmod($directory, 0755);
                    try {
                        check($read($export) === $updated, 'Memory projection must preserve the same restrictions.');
                    } finally {
                        chmod($directory, 0700);
                    }
                }
            } finally {
                $save($state);
            }
        });

        $run('exact tag in the regional slot', static function () use ($home): void {
            $british = PageHttp::library($home, 'en-gb', false);
            $australian = PageHttp::library($home, 'en-au', false);
            check(str_ends_with($british['urls']['stable'], '?lang=en-gb')
                && str_ends_with($australian['urls']['stable'], '?lang=en-au')
                && PageHttp::library($home, 'en-gb', false) === $british,
                'A regional slot must not reuse a different language tag.');
        });

        $run('authoritative data stays mandatory', static function () use ($home, $read): void {
            foreach (["$home/data"=>0700, "$home/data/state.json"=>0600] as $path=>$mode) {
                if ($mode === 0700) {
                    chmod($path, 0755);
                } else {
                    rename($path, $path . '.saved');
                    symlink($path . '.saved', $path);
                }
                try {
                    try {
                        $read();
                    } catch (RuntimeException) {
                        continue;
                    }
                    throw new LogicException('An unsafe authoritative path must prevent delivery.');
                } finally {
                    if ($mode === 0700) {
                        chmod($path, $mode);
                    } else {
                        unlink($path);
                        rename($path . '.saved', $path);
                    }
                }
            }
        });

        check(file_get_contents("$home/data/state.json") === $stateBytes, 'The fixture state must be preserved.');
        foreach ($failures as $failure) {
            fwrite(STDERR, "$failure\n");
        }
        printf("%d/%d cases passed. Cold %.3f ms, warm %.3f ms, elapsed %.3f ms.\n",
            $checks - count($failures), $checks, $coldMs, $warmMs, (hrtime(true) - $started) / 1e6);
    } finally {
        if (is_dir($fixture)) {
            removeTree($fixture);
        }
    }
    exit($failures === [] ? 0 : 1);
}
