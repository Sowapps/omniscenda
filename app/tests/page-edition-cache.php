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
    use App\PrivateV1\{InstalledCatalogue, PageEdition, PageHttp, PageShelf, ProjectArticle, ReusePolicy, StoragePath, Store};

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

    /** Everything that a visit can read of these pages. */
    function plain(PageShelf $shelf, bool $export): array
    {
        $library = ['edition'=>$shelf['edition'], 'pages'=>iterator_to_array($shelf['pages']), 'about'=>[]];
        foreach (['urls', 'registry', 'assets', 'legacy', ...$export ? [] : ['markdown', 'domains']] as $name) {
            $library[$name] = $shelf[$name];
        }
        foreach ($shelf->keys('about') as $id) {
            $library['about'][$id] = $shelf->about($id);
        }
        return $library;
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
        ];
        $store = new Store("$home/data");
        $save = static fn(array $next): array => $store->transaction(static function (array &$value) use ($next): array {
            $value = $next;
            return [];
        });
        $save($state);
        $stateBytes = file_get_contents("$home/data/state.json");
        $count = &PageEdition::$prepared;
        $read = static fn(bool $export = false, string $lang = 'en'): array => plain(PageHttp::library($home, $lang, $export), $export);
        $directory = StoragePath::editionCache();
        check($directory !== null, 'Expected a private cache in the fixture.');
        $lock = "$directory/en.lock";
        $coldTime = hrtime(true);
        $cold = $read();
        $coldMs = (hrtime(true) - $coldTime) / 1e6;
        $warmTime = hrtime(true);
        $warm = $read();
        $warmMs = (hrtime(true) - $warmTime) / 1e6;
        check($warm === $cold && $count === 1, 'Warm read must avoid rebuilding.');
        $portable = $read(true);
        check($count === 1, 'Reading and export share one preparation.');
        [$slot] = glob("$directory/en-*.shelf");
        $before = file_get_contents($slot);

        $run('pre-expiry rights', static function () use ($cold, $portable, $undated): void {
            check(ReusePolicy::allows($undated, 'visitor', 'export'), 'Nullable expiry is open-ended.');
            foreach ([$cold, $portable] as $edition) {
                foreach (['stable', 'undated', 'timed-source', 'timed-article'] as $id) {
                    check(isset($edition['pages'][$id]), "Expected visible article $id.");
                }
                check(!isset($edition['pages']['invalid']) && !isset($edition['pages']['missing-revoked']),
                    'An invalid date or missing article-policy revocation flag must deny reading.');
            }
            check(isset($cold['pages']['read-only']) && !isset($portable['pages']['read-only']),
                'Read and export must apply their own permissions.');
        });

        $run('missing and corrupt entries', static function () use ($home, $slot, $read, $cold, $before, &$count): void {
            unlink($slot);
            $footer = static fn(string $index): string => sprintf("%020d %018d %s\n", strlen(PageShelf::MAGIC), strlen($index), hash(PageEdition::SEAL, $index));
            $of = static fn(mixed $index): string => PageShelf::MAGIC . ($packed = gzdeflate(serialize($index))) . $footer($packed);
            foreach ([null, 'truncated', str_repeat('0', 32) . "\n{}", PageShelf::MAGIC . $footer(''), substr($before, 0, -9), substr_replace($before, 'x', -9, 1),
                $of(null), $of(new ArrayObject(['meta'=>[], 'sections'=>[]])), $of(['meta'=>[], 'sections'=>'Invalid']), $of(['meta'=>['lang'=>'en'], 'sections'=>[]])] as $bytes) {
                if ($bytes !== null) {
                    file_put_contents($slot, $bytes);
                }
                $previous = $count;
                check($read() === $cold && $count === $previous + 1, 'Missing or corrupt slot must rebuild.');
                check($read() === $cold && $count === $previous + 1, 'Rebuilt slot must be reusable.');
            }
            // A part damaged later closes these pages. The next visit prepares them again.
            [$at] = explode(',', PageHttp::library($home, 'en', false)->section('read places')['stable']);
            file_put_contents($slot, substr_replace(file_get_contents($slot), str_repeat('x', 40), (int)$at, 40));
            $previous = $count;
            try {
                $read();
                $refused = false;
            } catch (RuntimeException) {
                $refused = true;
            }
            check($refused && $read() === $cold && $count === $previous + 1, 'A damaged part must never be shown, and must not last.');
        });

        $run('installed bytes stay proved on a warm visit', static function () use ($home, $catalogue, $id, $bundle, $read, $cold, &$count): void {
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
            // A consistent new release is another catalogue: the slot is not reused.
            file_put_contents("$catalogue/knowledges/$id.json", $changed);
            file_put_contents("$catalogue/knowledges.sha256", hash('sha256', $changed) . "  $id.json\n");
            $previous = $count;
            $read();
            check($count === $previous + 1, 'A new release must prepare its pages.');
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
                check($hit === $cold && $miss === $cold && $count === $previous + 1 && !file_exists($slot),
                    'An unsafe lock must disable publication.');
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
            foreach ([dirname($slot) . '/en.pending', $slot] as $obstruction) {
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
            $end, $start, $read, $slot, $before, &$count,
        ): void {
            $GLOBALS['editionClock'] = (float)$end;
            try {
                foreach ([false, true] as $export) {
                    file_put_contents($slot, $before);
                    $previous = $count;
                    $after = $read($export);
                    foreach (['timed-article', 'timed-source'] as $id) {
                        check(!isset($after['pages'][$id]), "Expired article or evidence leaked: $id.");
                    }
                    check(isset($after['pages']['stable']), 'Unaffected pages survive.');
                    check($count === $previous + 1 && $read($export) === $after && $count === $previous + 1,
                        'Crossing a deadline must rebuild once.');
                    unlink($slot);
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
                    check($GLOBALS['editionClock'] >= $end && !isset($after['pages']['timed-source']), "Final $mode verification crossed expiry.");
                } finally {
                    $GLOBALS['editionClock'] = (float)$start;
                    $GLOBALS['editionInventoryReads'] = -1;
                    chmod($directory, 0700);
                }
            }
        });

        $run('late restriction and normal entry point', static function () use (
            $home, $read, $save, $state, $slot, $before, $directory,
        ): void {
            file_put_contents($slot, $before);
            $restricted = $state;
            $restricted['catalog']['timed-source']['sources'][0]['held'] = true;
            $restricted['catalog']['timed-article']['policy']['revoked'] = true;
            $save($restricted);
            try {
                // A regional tag uses a separate slot from the test builder.
                $library = PageHttp::library($home, 'en-gb', false);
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
            $british = plain(PageHttp::library($home, 'en-gb', false), false);
            $australian = plain(PageHttp::library($home, 'en-au', false), false);
            check(str_ends_with($british['urls']['stable'], '?lang=en-gb')
                && str_ends_with($australian['urls']['stable'], '?lang=en-au')
                && plain(PageHttp::library($home, 'en-gb', false), false) === $british,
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

        $run('instances share pages only when they would be the same', static function () use ($home, $state, $directory, $read, $cold, $save, &$count): void {
            $twin = "$home-twin";
            mkdir("$twin/data", 0700, true);
            copy("$home/data/state.json", "$twin/data/state.json");
            chmod("$twin/data/state.json", 0600);
            $read();
            $previous = $count;
            check($read() === $cold && plain(PageHttp::library($twin, 'en', false), false) === $cold && $count === $previous, 'The same records give the same pages.');
            $closed = $state;
            $closed['catalog']['stable']['policy']['read'] = false;
            (new Store("$twin/data"))->transaction(static function (array &$value) use ($closed): array {
                $value = $closed;
                return [];
            });
            check(!isset(PageHttp::library($twin, 'en', false)['pages']['stable']) && isset(PageHttp::library($home, 'en', false)['pages']['stable']),
                'A restriction of one instance belongs to it alone.');
            touch("$directory/en-old.shelf", time() - 4 * 86400);
            mkdir($former = dirname($directory) . '/page-editions-' . str_repeat('0', 64));
            touch("$former/fr-read.cache", time() - 4 * 86400);
            $save(['calendarReviews'=>['1900'=>[]]] + $state);
            try {
                $read();
            } finally {
                $save($state);
            }
            check(!file_exists("$directory/en-old.shelf") && !file_exists($former) && $read() === $cold, 'Unused pages must leave the disk.');
            // A long series of studies writes many files. Only the last used ones stay.
            foreach (range(1, 20) as $n) {
                touch("$directory/fr-study$n.shelf", (int)$GLOBALS['editionClock'] - 60 * $n);
            }
            $save(['calendarReviews'=>['1901'=>[]]] + $state);
            try {
                $read();
                check(count(glob("$directory/*.shelf")) === 12 && file_exists("$directory/fr-study1.shelf") && !file_exists("$directory/fr-study20.shelf"), 'The number of files must stay bounded.');
            } finally {
                array_map(unlink(...), glob("$directory/fr-study*.shelf"));
                $save($state);
            }
            check($read() === $cold, 'The pages in use come back.');
        });

        $run('only a catalogue that has grown keeps its former pages', static function () use ($catalogue, $app, $id, $bundle, $policy, $save, $state, $home, &$received, &$deliver): void {
            copy("$app/catalogue/omniscenda.json", "$catalogue/omniscenda.json");
            $other = 'article-' . str_repeat('2', 24);
            $linked = json_decode($bundle, true);
            $linked['article']['relations'] = [['kind'=>'related_to', 'target'=>$other, 'label'=>'Other', 'refs'=>['source']]];
            $second = json_encode(['article'=>['slug'=>$other] + article($other, $policy, $policy), 'versions'=>[], 'history'=>[['id'=>$other,'revision'=>1]]], JSON_THROW_ON_ERROR);
            // Editions received beside the instance, each one named by its content.
            $received = "$home-knowledge";
            putenv("OS_KNOWLEDGE_HOME=$received");
            $deliver = static function (array $files) use (&$received, $catalogue): void {
                ksort($files, SORT_STRING);
                $list = '';
                foreach ($files as $name => $bytes) {
                    $list .= hash('sha256', $bytes) . "  $name.json\n";
                }
                $edition = substr(hash('sha256', $list), 0, 24);
                if (!is_dir("$received/editions/$edition")) {
                    mkdir("$received/editions/$edition/knowledges", 0700, true);
                    foreach ($files as $name => $bytes) {
                        file_put_contents("$received/editions/$edition/knowledges/$name.json", $bytes);
                    }
                    file_put_contents("$received/editions/$edition/knowledges.sha256", $list);
                    copy("$catalogue/omniscenda.json", "$received/editions/$edition/omniscenda.json");
                }
                file_put_contents("$received/current", "$edition\n");
                InstalledCatalogue::forget();
            };
            // The file of a release is named by the address of its subject, and written on several lines.
            $first = ['first-subject'=>json_encode($linked, JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT)];
            $deliver($first + [$other=>$second]);
            $save(['catalog'=>$state['catalog'] + ['omniscenda'=>ProjectArticle::record()]] + $state);
            $source = null;
            try {
                $shelf = PageEdition::prepare($home, 'en');
                $source = $shelf->sourceKey("$other:1:source");
                check(isset($shelf['pages'][$other], $shelf['urls'][$other]) && $source !== null && $shelf->source($source) !== null, 'The fixture must show both subjects.');
                // The same subject under stricter rights.
                $closed = json_decode($second, true);
                $closed['article']['policy']['export'] = $closed['article']['sources'][0]['policy']['export'] = false;
                $deliver($first + [$other=>json_encode($closed, JSON_THROW_ON_ERROR)]);
                $previous = PageEdition::$prepared;
                $shelf = PageHttp::library($home, 'en', true);
                check(!isset($shelf['pages'][$other]) && isset($shelf['pages'][$id]) && PageEdition::$prepared === $previous + 1, 'A restricted subject stayed in the export.');
                // One subject less.
                $deliver($first);
                $previous = PageEdition::$prepared;
                foreach ([false, true] as $export) {
                    $shelf = PageHttp::library($home, 'en', $export);
                    check(isset($shelf['pages'][$id]) && !isset($shelf['pages'][$other]) && !isset($shelf['urls'][$other]) && !isset($shelf['pages']->light()[$other])
                        && !isset(iterator_to_array($shelf['pages'])[$other]) && $shelf->source($source) === null && $shelf->about($other) === [], 'A withdrawn subject stayed readable.');
                }
                check(PageEdition::$prepared === $previous + 1, 'A withdrawal waits for its own pages.');
                $partial = plain(PageEdition::prepare($home, 'en'), false);
                foreach (glob(StoragePath::editionCache() . '/en-*.shelf') as $file) {
                    unlink($file);
                }
                check($partial === plain(PageEdition::prepare($home, 'en'), false), 'A partial preparation must give the same pages as a whole one.');
                // The catalogue of another instance is never a former edition of this one, even when it only holds more.
                $mine = $received;
                $received = "$home-other-knowledge";
                putenv("OS_KNOWLEDGE_HOME=$received");
                $deliver($first + [$other=>$second]);
                $previous = PageEdition::$prepared;
                check(isset(PageHttp::library($home, 'en', false)['pages'][$other]) && PageEdition::$prepared === $previous + 1, 'Pages of another instance were served.');
                // One subject more: this visit is answered at once with the former pages.
                $deliver($first + [$other=>$second, 'article-' . str_repeat('3', 24)=>str_replace(str_repeat('2', 24), str_repeat('3', 24), $second)]);
                $previous = PageEdition::$prepared;
                check(count(PageHttp::library($home, 'en', false)['pages']->light()) > 1 && PageEdition::$prepared === $previous, 'A new subject must not delay a visit.');
                $received = $mine;
                putenv("OS_KNOWLEDGE_HOME=$received");
                InstalledCatalogue::forget();
            } finally {
                putenv('OS_KNOWLEDGE_HOME');
                InstalledCatalogue::forget();
                $save($state);
            }
        });

        $run('a page taken again still tells what it includes', static function () use ($policy, $save, $state, $home, &$received, &$deliver): void {
            putenv("OS_KNOWLEDGE_HOME=$received");
            $own = static fn(string $id, array $relations = []): array => ['relations'=>$relations] + article($id, $policy, $policy);
            // A page of this site includes another one. Only its own records can.
            $save(['catalog'=>['omniscenda'=>ProjectArticle::record(), 'osdemo-001'=>$own('osdemo-001', [['kind'=>'subject_of', 'target'=>'osdemo-015', 'label'=>'History', 'refs'=>['source']]]), 'osdemo-015'=>$own('osdemo-015')]] + $state);
            $file = static fn(string $id, array $relations = []): string => json_encode(['article'=>['slug'=>$id, 'relations'=>$relations] + article($id, $policy, $policy), 'versions'=>[], 'history'=>[['id'=>$id,'revision'=>1]]], JSON_THROW_ON_ERROR);
            $files = [];
            for ($n = 100; $n < 145; ++$n) {
                $files[$name = 'article-' . str_repeat('0', 21) . $n] = $file($name);
            }
            try {
                $deliver($files);
                $shown = static fn(PageShelf $shelf): array => array_column($shelf['pages']['osdemo-015']['parents'], 'id');
                check($shown(PageEdition::prepare($home, 'en')) === ['osdemo-001'], 'The fixture must include a page in another one.');
                $files['article-' . str_repeat('7', 24)] = $file('article-' . str_repeat('7', 24));
                $deliver($files);
                $partial = PageEdition::prepare($home, 'en');
                check($shown($partial) === ['osdemo-001'] && isset($partial['pages']->light()['osdemo-015']['parents']['osdemo-001']), 'The way back to the page that includes it was lost.');
                $partial = [plain($partial, false), plain($partial->for(true), true)];
                foreach (glob(StoragePath::editionCache() . '/en-*.shelf') as $kept) {
                    unlink($kept);
                }
                $whole = PageEdition::prepare($home, 'en');
                check($partial === [plain($whole, false), plain($whole->for(true), true)], 'A partial preparation must give the same pages as a whole one.');
            } finally {
                putenv('OS_KNOWLEDGE_HOME');
                InstalledCatalogue::forget();
                $save($state);
            }
        });

        $run('a page taken again keeps the end of its rights', static function () use ($id, $bundle, $policy, $save, $state, $home, $end, &$received, &$deliver): void {
            $before = $GLOBALS['editionClock'];
            $limited = 'article-' . str_repeat('5', 24);
            $timed = $policy + ['expires_at'=>$end];
            $files = [$id=>$bundle, $limited=>json_encode(['article'=>['slug'=>$limited] + article($limited, $timed, $timed), 'versions'=>[], 'history'=>[['id'=>$limited,'revision'=>1]]], JSON_THROW_ON_ERROR)];
            putenv("OS_KNOWLEDGE_HOME=$received");
            $save(['catalog'=>['omniscenda'=>ProjectArticle::record()] + array_intersect_key($state['catalog'], ['stable'=>true])] + $state);
            try {
                $GLOBALS['editionClock'] = $end - 1;
                $deliver($files);
                check(isset(PageEdition::prepare($home, 'en')['pages'][$limited]), 'The fixture must show the subject before its end.');
                $new = 'article-' . str_repeat('6', 24);
                $deliver($files + [$new=>str_replace($limited, $new, json_encode(['article'=>['slug'=>$limited] + article($limited, $policy, $policy), 'versions'=>[], 'history'=>[['id'=>$limited,'revision'=>1]]], JSON_THROW_ON_ERROR))]);
                check(isset(PageEdition::prepare($home, 'en')['pages'][$limited]), 'A partial preparation keeps the subject before its end.');
                $GLOBALS['editionClock'] = $end;
                foreach ([false, true] as $export) {
                    check(!isset(PageHttp::library($home, 'en', $export)['pages'][$limited]), 'A subject stayed readable after the end of its rights.');
                }
            } finally {
                $GLOBALS['editionClock'] = $before;
                putenv('OS_KNOWLEDGE_HOME');
                InstalledCatalogue::forget();
                $save($state);
            }
        });

        $run('a subject that closes another one changes the pages that name it', static function () use ($id, $bundle, $policy, $save, $state, $home, &$received, &$deliver): void {
            [$local, $needed] = ['local-subject', 'article-' . str_repeat('4', 24)];
            $named = json_decode($bundle, true);
            $named['article']['relations'] = [['kind'=>'related_to', 'target'=>$local, 'label'=>'Local', 'refs'=>['source']]];
            $row = ['slug'=>$needed] + article($needed, $policy, $policy);
            $files = [$id=>json_encode($named, JSON_THROW_ON_ERROR)];
            putenv("OS_KNOWLEDGE_HOME=$received");
            $deliver($files + [$needed=>json_encode(['article'=>$row, 'versions'=>[], 'history'=>[['id'=>$needed,'revision'=>1]]], JSON_THROW_ON_ERROR)]);
            $record = ['id'=>$local, 'revision'=>1];
            $binding = ['proposal'=>'p', 'mission'=>'m', 'recordDigest'=>hash('sha256', serialize($record)), 'requires'=>$needed];
            $save(['catalog'=>['omniscenda'=>ProjectArticle::record(), $local=>article($local, $policy, $policy) + ['admission'=>$binding]] + $state['catalog'],
                'queue'=>['p'=>['record'=>$record, 'mission'=>'m', 'status'=>'approved', 'sourceStatus'=>'allowed']], 'heads'=>[$local=>'p'], 'generation'=>[$local=>1]] + $state);
            $targets = static fn(): array => array_column(PageEdition::prepare($home, 'en')['pages'][$id]['technical']['relations'], 'target');
            try {
                check(in_array($local, $targets(), true), 'The fixture must show the subject of this site.');
                $deliver($files);
                check(!in_array($local, $targets(), true) && !isset(PageEdition::prepare($home, 'en')['pages'][$local]), 'A page still names a subject that lost what it requires.');
            } finally {
                putenv('OS_KNOWLEDGE_HOME');
                InstalledCatalogue::forget();
                $save($state);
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
