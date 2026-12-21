#!/usr/bin/env python3
"""Rehearse private-store migration and guarded fallback on synthetic data."""

import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[3] / "app"
sys.path.insert(0, str(ROOT / "bin"))
import recovery


STORE_WORK = r"""
require $argv[1] . '/vendor/autoload.php';

use App\PrivateV1\Store;
use App\PrivateV1\Workflow;

try {
    $result = (new Store($argv[2] . '/data'))->transaction(
        static function (array &$state) use ($argv): array {
            $op = $argv[3];
            $version = $state['catalogVersion'] ?? null;
            $unversioned = !array_key_exists('catalogVersion', $state)
                && !array_key_exists('catalog', $state);
            if ($op === 'migrate' && $unversioned) {
                $view = Workflow::run($state, 'list', [], ['id' => 'founder', 'role' => 'founder']);
                $state['catalog'] = [];
                foreach ($view['records'] as $record) {
                    $id = $record['id'];
                    $state['catalog'][$id] = [
                        'id' => $id,
                        'slug' => 'legacy-' . strtolower($id),
                        'title' => $record['title'],
                        'type' => 'article',
                        'lang' => null,
                        'revision' => $record['revision'],
                        'lead' => $record['description'],
                        'sections' => [],
                        'facts' => [],
                        'sources' => [],
                        'relations' => [],
                        'kind' => 'draft',
                        'published' => false,
                        'allowed' => false,
                    ];
                }
                $state['catalogVersion'] = 1;
            } elseif ($version !== 1 || !is_array($state['catalog'] ?? null)) {
                throw new DomainException('Unsupported catalog version or shape.');
            }

            foreach ($state['catalog'] as $id => $entry) {
                if (!is_string($id) || ($entry['id'] ?? null) !== $id
                    || !is_bool($entry['published'] ?? null) || !is_bool($entry['allowed'] ?? null)) {
                    throw new DomainException('Unsupported catalog entry.');
                }
            }
            if ($op === 'fallback') {
                $view = Workflow::run($state, 'list', [], ['id' => 'founder', 'role' => 'founder']);
                foreach ($view['records'] as $record) {
                    $entry = $state['catalog'][$record['id']] ?? [];
                    if (($entry['published'] ?? false) !== true || ($entry['allowed'] ?? false) !== true
                        || ($entry['kind'] ?? null) !== 'subject'
                        || ($entry['revision'] ?? null) !== $record['revision']) {
                        throw new DomainException('Legacy visibility conflicts with current catalog.');
                    }
                }
            } elseif ($op === 'fixture-admit') {
                // Simulate explicit admissions for the synthetic records only.
                foreach ($state['catalog'] as &$entry) {
                    $entry['published'] = $entry['allowed'] = true;
                    $entry['kind'] = 'subject';
                    $entry['lang'] = 'en';
                    $entry['policy'] = ['read'=>true,'reference'=>true,'export'=>true,
                        'quote'=>false,'revoked'=>false,'attribution'=>'Synthetic'];
                }
                unset($entry);
            } elseif ($op === 'fixture-withdraw') {
                $id = $argv[4];
                $state['catalog'][$id]['published'] = false;
            } elseif ($op === 'fixture-release') {
                $state['catalog'][$argv[4]]['published'] = true;
            }
            return ['catalog' => (object) $state['catalog']];
        }
    );
    echo json_encode($result, JSON_THROW_ON_ERROR);
} catch (DomainException $error) {
    fwrite(STDERR, $error->getMessage() . PHP_EOL);
    exit(2);
}
"""


class RehearsalError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise RehearsalError(message)


def store_work(home, operation, *args, refusal=None):
    result = subprocess.run(
        ["php", "-r", STORE_WORK, str(ROOT), str(home), operation, *args],
        capture_output=True, text=True,
    )
    if refusal is not None:
        require(result.returncode == 2 and result.stderr.strip() == refusal,
                "Expected a specific refusal from the store check.")
        return None
    require(result.returncode == 0, f"Store operation failed: {operation}.")
    return json.loads(result.stdout)["catalog"]


def call(home, operation, role="founder", **body):
    key = home / "keys" / f"{role}.key"
    return json.loads(recovery.php(home, "call", operation, key, body=body))


def change(home, operation, role="founder", **body):
    body.setdefault("requestId", str(uuid.uuid4()))
    return call(home, operation, role=role, version=call(home, "list")["version"], **body)


def approve(home, mission, title, source):
    proposal = change(home, "submit", role="author", mission=mission, record={
        "id": "", "title": title, "description": "Synthetic rehearsal record.",
        "claim": "Synthetic claim.", "date": "2000-01-01", "source": source,
        "edition": "1", "locator": "1", "quote": "Synthetic quotation.", "relation": "",
    })["id"]
    change(home, "allow", id=proposal, reason="Synthetic source admitted.")
    change(home, "assess", role="reviewer", id=proposal, verdict="supported", reason="Synthetic record reviewed.")
    change(home, "approve", id=proposal, reason="Synthetic record approved.")
    view = call(home, "list")
    record = next(item["record"] for item in view["queue"] if item["id"] == proposal)
    return proposal, record["id"]


def snapshot(archive):
    # Call only on archives produced by recovery.backup in this run.
    with ZipFile(archive) as package:
        return json.loads(package.read(recovery.SNAPSHOT))["payload"]


def same_snapshot(candidate_archive, current_archive):
    return snapshot(candidate_archive) == snapshot(current_archive)


def require_refusal(home, operation, expected_error, **body):
    result = subprocess.run(
        ["php", str(recovery.PRIVATE_CLI), "call", operation, str(home / "keys" / "founder.key")],
        input=json.dumps(body), capture_output=True, text=True,
        env=dict(os.environ, OS_PRIVATE_HOME=str(home)),
    )
    require(result.returncode == 1 and json.loads(result.stderr) == {"error": expected_error},
            f"Expected a specific refusal for historical {operation}.")


def require_hidden(home, *ids):
    visible = {record["id"] for record in call(home, "list")["records"]}
    require(visible.isdisjoint(ids), "A hidden record appears in the historical list.")
    for record_id in ids:
        require_refusal(home, "export", "Record unavailable.", id=record_id)


def rehearse(work):
    source = work / "source"
    recovery.php(source, "init")
    for role in ("author", "reviewer"):
        recovery.php(source, "issue", role)
    mission = change(source, "project", topic="Synthetic recovery rehearsal")["id"]
    _, kept = approve(source, mission, "Kept", "Synthetic source A")
    retired_proposal, retired = approve(source, mission, "Later retired", "Synthetic source B")
    blocked_proposal, blocked = approve(source, mission, "Excluded", "Synthetic source C")
    withdrawn_proposal, withdrawn = approve(source, mission, "Previously withdrawn", "Synthetic source D")
    change(source, "exclude", id=blocked_proposal, reason="Synthetic edition excluded.")
    change(source, "withdraw", id=withdrawn_proposal, reason="Synthetic decision withdrawn before backup.")
    require_hidden(source, blocked, withdrawn)

    legacy = work / "legacy.zip"
    recovery.backup(source, legacy)
    copy = work / "copy"
    require(recovery.restore(copy, legacy) == 1, "Restore must pause the open acquisition.")
    store_work(copy, "fallback", refusal="Unsupported catalog version or shape.")
    restored = work / "restored.zip"
    recovery.backup(copy, restored)
    before = json.loads(snapshot(restored))
    require("catalog" not in before and before["restricted"], "Invalid historical fixture.")
    catalog = store_work(copy, "migrate")
    require(set(catalog) == {kept, retired}, "Migration must use the eligible historical heads.")
    require(all(a["id"] == key and a["published"] is False and a["allowed"] is False
                and a["kind"] == "draft" and a["sources"] == []
                for key, a in catalog.items()), "Migrated entries must remain private drafts.")
    migrated = work / "migrated.zip"
    recovery.backup(copy, migrated)
    migrated_state = json.loads(snapshot(migrated))
    require(migrated_state.pop("catalogVersion") == 1 and migrated_state.pop("catalog") == catalog
            and migrated_state == before, "Migration changed historical state.")

    store_work(copy, "fixture-admit")
    stale = work / "before-withdrawal.zip"
    recovery.backup(copy, stale)
    store_work(copy, "fixture-withdraw", retired)
    after_withdrawal = work / "after-catalog-withdrawal.zip"
    recovery.backup(copy, after_withdrawal)
    store_work(copy, "fallback", refusal="Legacy visibility conflicts with current catalog.")
    tombstones = store_work(copy, "migrate")
    require(tombstones[retired]["published"] is False and tombstones[kept]["published"] is True,
            "Rerunning migration changed publication decisions.")
    retry = work / "retry.zip"
    recovery.backup(copy, retry)
    require(same_snapshot(retry, after_withdrawal), "Migration retry changed the stored payload.")

    # Reconcile through an actual historical founder action on the disposable copy.
    withdrawal_request = str(uuid.uuid4())
    withdrawal = {"id": retired_proposal, "reason": "Reconcile the synthetic catalog withdrawal.",
                  "requestId": withdrawal_request}
    receipt = change(copy, "withdraw", **withdrawal)
    current = work / "current.zip"
    recovery.backup(copy, current)
    stale_copy = work / "stale"
    require(recovery.restore(stale_copy, stale) == 0, "Stale fixture must have no open acquisitions.")
    store_work(stale_copy, "fallback", refusal="Legacy visibility conflicts with current catalog.")
    require_refusal(stale_copy, "export", "Record unavailable.", id=retired)
    require_hidden(stale_copy, retired, kept)
    stale_candidate = work / "stale-candidate.zip"
    recovery.backup(stale_copy, stale_candidate)
    require(not same_snapshot(stale_candidate, current), "An older snapshot passed the current-state check.")

    fallback = work / "fallback"
    started = int(time.time())
    require(recovery.restore(fallback, current) == 0, "Fallback must preserve paused acquisitions.")
    finished = int(time.time())
    candidate = work / "candidate.zip"
    recovery.backup(fallback, candidate)
    # Restoration holds every previously published subject before the store becomes visible.
    store_work(fallback, "fallback", refusal="Legacy visibility conflicts with current catalog.")
    restored_state = json.loads(snapshot(candidate))
    trusted = json.loads(snapshot(current))
    hold = restored_state["history"].pop()
    require(hold["op"] == "restore" and hold["articles"] == [kept]
            and not restored_state["catalog"][kept]["published"], "Missing restoration hold.")
    restored_state["version"] -= 1
    restored_state["catalog"][kept]["published"] = True
    boundary = restored_state["researchRestoreThrough"]
    require(max(started, trusted["researchRestoreThrough"]) <= boundary <= finished,
            "Recovery did not advance the schedule boundary to the restore time.")
    trusted["researchRestoreThrough"] = boundary
    require(restored_state == trusted, "Unexpected changes beyond the restoration hold.")
    store_work(fallback, "fixture-release", kept)
    require(store_work(fallback, "fallback") == tombstones, "Fallback lost the catalog or tombstone.")
    require_hidden(fallback, retired, blocked, withdrawn)
    require(call(fallback, "export", id=kept)["id"] == kept, "Fallback lost the retained record.")
    require(change(fallback, "withdraw", **withdrawal) == receipt, "Fallback lost the withdrawal receipt.")
    opened = change(fallback, "resume", id=mission, reason="Exercise the historical action.")
    require(opened["status"] == "open", "Historical resume failed after fallback.")
    require_refusal(fallback, "approve", "Decision superseded or closed.", id=retired_proposal,
                    reason="Replay approval after withdrawal.", requestId=str(uuid.uuid4()),
                    version=opened["version"])
    store_work(fallback, "fallback")
    require_hidden(fallback, retired, blocked, withdrawn)
    latest = work / "after-rehearsal.zip"
    recovery.backup(fallback, latest)
    require(json.loads(snapshot(latest))["restricted"] == before["restricted"],
            "Fallback changed the historical source exclusions.")
    original = work / "original-recheck.zip"
    recovery.backup(source, original)
    require(same_snapshot(original, legacy), "Rehearsal changed the source instance.")


def main():
    local = ROOT.parent / "local"
    try:
        local.mkdir(exist_ok=True)
        require(local.is_dir() and not local.is_symlink(),
                "Create a real local/ directory in the disposable platform tree.")
        os.umask(0o077)
        with tempfile.TemporaryDirectory(prefix="rehearse-", dir=local) as work:
            rehearse(Path(work))
    except (RehearsalError, recovery.RecoveryError, OSError, BadZipFile, ValueError) as error:
        print(f"Rehearsal failed: {error}", file=sys.stderr)
        return 1
    print("PASS: restore, migration, withdrawal conflict, guarded fallback and historical actions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
