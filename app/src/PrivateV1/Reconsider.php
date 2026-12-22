<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

final class Reconsider
{
    private const FIELDS = ['id', 'version', 'requestId', 'reason', 'published', 'sourceId', 'assetRevision'];

    public static function mediaRevisions(?array $bundle = null): array
    {
        return array_map(static fn(array $asset): int => $asset['revision'], PageMedia::assets('en'))
            + BundledKnowledge::illustrationRevisions($bundle);
    }

    /** A backup cannot prove that a later human withdrawal did not happen. */
    public static function onRestore(array $state): array
    {
        unset($state['researchConfig']);
        ResearchPlan::restore($state);
        foreach ($state['researchRuns'] ?? [] as $id => $case) {
            if (in_array($case['status'], ['queued', 'running', 'blocked', 'paused'], true)) {
                unset($state['researchRuns'][$id]['pauseRequested']);
                $reason = 'Backup restored. Reconcile consumption and permissions before commissioning again.';
                ResearchQueue::stop($state, $case['job'], $reason, time());
                $state['researchRuns'][$id]['status'] = 'cancelled';
                $state['researchRuns'][$id]['reason'] = $reason;
                Research::log($state, $state['researchRuns'][$id], 'restore',
                    ['role'=>'operator','id'=>'local-operator'], ['reason'=>$reason]);
            }
        }
        $held = [];
        foreach ($state['catalog'] ?? [] as $key => $article) {
            if (($article['published'] ?? false) === true) {
                $state['catalog'][$key]['published'] = false;
                $held[] = $key;
            }
        }
        $bundle = null;
        if (isset($state['catalog']['omniscenda'])) {
            $bundle = BundledKnowledge::read();
            foreach (array_diff_key($bundle, $state['catalog']) as $id => $entry) {
                $state['bundleHolds'][$id] = true;
                $held[] = $id;
            }
        }
        $media = self::mediaRevisions($bundle);
        foreach (array_keys($media) as $id) {
            $state['mediaHolds'][$id] = true;
        }
        if ($held || $media) {
            $state['version'] = ($state['version'] ?? 0) + 1;
            $state['history'][] = [
                'version'=>$state['version'], 'op'=>'restore', 'actor'=>'local-operator', 'role'=>'operator',
                'id'=>'catalog', 'at'=>gmdate(DATE_ATOM), 'status'=>'held', 'articles'=>$held,
                'media'=>$media, 'reason'=>'Check later decisions before restoring articles and media.',
            ];
        }
        return $state;
    }

    /** Apply a founder decision within the caller's Store transaction. */
    public static function apply(array &$state, array $input, array $actor): array
    {
        self::check(($actor['role'] ?? null) === 'founder', 'Action outside grant.');
        $who = self::field($actor, 'id');
        self::check(array_diff(array_keys($input), self::FIELDS) === [], 'Unexpected field.');

        $id = self::field($input, 'id');
        $reason = self::field($input, 'reason');
        $request = self::field($input, 'requestId');
        self::check(preg_match('/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/iD', $request) === 1,
            'Invalid request identifier.');
        self::check(is_int($input['version'] ?? null) && $input['version'] >= 0, 'Invalid version.');
        self::check(is_bool($input['published'] ?? null), 'Invalid field published.');
        $published = $input['published'];

        // Share Workflow's receipt namespace and bind the request ID to the original intent.
        $request = strtolower($request);
        $receipt = $who . '/' . $request;
        $intent = $input;
        unset($intent['version']);
        $intent['requestId'] = $request;
        ksort($intent, SORT_STRING);
        $digest = hash('sha256', serialize(['reconsider', $intent]));
        if (isset($state['receipts'][$receipt])) {
            [$original, $response] = $state['receipts'][$receipt];
            self::check(hash_equals($original, $digest), 'Request identifier already used.');
            return $response;
        }

        $version = $state['version'] ?? 0;
        self::check($input['version'] === $version, 'Stale version. Reload and review the current state.');
        self::check($version < PHP_INT_MAX, 'Version limit reached.');
        if (array_key_exists('assetRevision', $input)) {
            self::check(!array_key_exists('sourceId', $input), 'Choose one review target.');
            $revision = $input['assetRevision'];
            self::check(is_int($revision) && (self::mediaRevisions()[$id] ?? null) === $revision,
                'Unknown media revision.');
            $status = $published ? 'media-released' : 'media-held';
            $response = ['id'=>$id, 'assetRevision'=>$revision, 'version'=>++$version, 'status'=>$status];
            $state['history'][] = $response + [
                'op'=>'reconsider-media', 'actor'=>$who, 'role'=>'founder', 'at'=>gmdate(DATE_ATOM),
                'reason'=>$reason, 'previousPublished'=>empty($state['mediaHolds'][$id]), 'published'=>$published,
            ];
            $state['mediaHolds'][$id] = !$published;
            $state['version'] = $version;
            $state['receipts'][$receipt] = [$digest, $response];
            return $response;
        }
        $article = $state['catalog'][$id] ?? null;
        $bundled = $article === null && isset($state['catalog']['omniscenda']);
        if ($bundled) {
            $article = BundledKnowledge::read()[$id]['article'] ?? null;
            if ($article !== null && ($state['bundleHolds'][$id] ?? false)) {
                $article['published'] = false;
            }
        }
        self::check(is_array($article), 'Unknown article.');
        $wasPublished = $article['published'] ?? null;
        self::check(is_bool($wasPublished), 'Invalid article publication state.');
        $reference = null;
        $sourceId = null;
        if (array_key_exists('sourceId', $input)) {
            $sourceId = self::field($input, 'sourceId');
            foreach ($article['sources'] as $source) {
                if ($source['id'] === $sourceId) {
                    $reference = $source['url'];
                    break;
                }
            }
            self::check(is_string($reference) && $reference !== '', 'Unknown online reference.');
        } elseif ($published) {
            self::check(($article['allowed'] ?? null) === true && ($article['kind'] ?? null) === 'subject',
                'Article cannot be published.');
            self::check(Citations::project($article, false) !== null, 'Article rights unavailable.');
        }

        $status = $published ? 'published' : 'withdrawn';
        ++$version;
        $response = ['id' => $id, 'version' => $version, 'status' => $status];
        $next = $state;
        if ($reference === null) {
            if ($bundled) {
                $next['bundleHolds'][$id] = !$published;
            } else {
                $next['catalog'][$id]['published'] = $published;
            }
        } else {
            $status = $published ? 'reference-released' : 'reference-held';
            $response['status'] = $status;
            $previousHold = PageAdmission::heldUrl($state, $reference);
            foreach ($state['catalog'] as $key => $record) {
                foreach ($record['sources'] ?? [] as $i => $item) {
                    if (ResearchImpact::sameOriginal($item['url'] ?? '', $reference)) {
                        $previousHold = $previousHold || ($item['held'] ?? false);
                        if ($published) {
                            unset($next['catalog'][$key]['sources'][$i]['held']);
                        } else {
                            $next['catalog'][$key]['sources'][$i]['held'] = true;
                        }
                    }
                }
            }
            $wasPublished = !$previousHold;
        }
        $next['version'] = $version;
        $next['history'][] = [
            'version' => $version, 'actor' => $who, 'role' => 'founder', 'op' => 'reconsider', 'id' => $id,
            'reason' => $reason, 'status' => $status, 'at' => gmdate(DATE_ATOM),
            'previousPublished' => $wasPublished, 'published' => $published,
            'revision' => $article['revision'] ?? null,
        ] + ($reference === null ? [] : ['url'=>$reference,'sourceId'=>$sourceId]);
        $next['receipts'][$receipt] = [$digest, $response];
        $state = $next;
        return $response;
    }

    private static function field(array $input, string $key): string
    {
        $value = $input[$key] ?? null;
        self::check(is_string($value) && strlen($value) <= 5000 && preg_match('//u', $value) === 1
            && !preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/', $value), 'Invalid field ' . $key . '.');
        $value = trim($value);
        self::check(preg_match('/\S/u', $value) === 1, 'Required field ' . $key . '.');
        return $value;
    }

    private static function check(bool $ok, string $message): void
    {
        if (!$ok) {
            throw new DomainException($message);
        }
    }
}
