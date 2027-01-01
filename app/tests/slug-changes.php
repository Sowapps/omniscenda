<?php

declare(strict_types=1);

use App\PrivateV1\{AddressChange, PageLibrary, SlugEdit};

require __DIR__.'/slug-fixture.php';
putenv('OS_PAGE_CACHE=/dev/null');

function installEdit(array &$state, ?array $input = null, bool $reverse = false): array
{
    $proposal = AddressChange::propose($state, [], $reverse, $input);
    SlugEdit::install($state, $proposal, 'test');
    return $proposal;
}

function refuseEdit(array $state, array $input): void
{
    try {
        AddressChange::propose($state, [], false, $input);
    } catch (RuntimeException|InvalidArgumentException) {
        return;
    }
    throw new LogicException('Rejected edit was accepted.');
}

$blank = slugExample();
$original = $blank['catalog']['one'];
$blank['catalog']['two'] = array_replace($original, ['id'=>'two','title'=>'Lumière','type'=>'Phénomène','slug'=>'light']);
$start = PageLibrary::build($blank,'fr',false)['registry']['byId']['two'];
$select = ['action'=>'activate','revision'=>1,'reason'=>'Enable custom rules'];
$impact = installEdit($blank, $select);
slugExpect(array_column($impact['report']['fr'],'id') === ['one']
    && $blank['pageRegistry']['fr']['byId']['two'] === $start, 'Unrelated type remains untouched');
$blank['slugRules'][] = array_replace($blank['slugRules'][0], ['revision'=>2,'reason'=>'Shorter label']);
$rev = &$blank['slugRules'][1]['types'][0];
$rev['labels']['fr'] = 'entité';
$rev['examples'][0]['expected']['fr'] = 'Athéna entité Hellas';
unset($rev);
installEdit($blank, array_replace($select, ['revision'=>2]));
slugExpect($blank['pageRegistry']['fr']['byId']['one'] === 'athena-entite-hellas'
    && $blank['pageRegistry']['en']['byId']['one'] === 'athena-hellas-deity', 'Rule version affects only its own language');
installEdit($blank, null, true);
slugExpect($blank['pageRegistry']['fr']['byId']['one'] === 'athena-divinite-hellas'
    && $blank['slugRevision'] === 1, 'Restore previous rule and primary together');
$state = slugExample();
$enable = ['action'=>'activate','revision'=>1,'reason'=>'Use the new type'];
$proposal = installEdit($state, $enable);
$auto = 'athena-divinite-hellas';
slugExpect($state['pageRegistry']['fr']['byId']['one'] === $auto, 'Activation changes the matching type');
slugExpect($state['slugRevision'] === 1 && $state['portableVersion'] === 1, 'Active after review');
$base = ['id'=>'one','lang'=>'fr','reason'=>'Documented exception'];
$correct = ['action'=>'correct'] + $base;
$alias = ['action'=>'alias','slug'=>'athena-deesse'] + $base;
$pinned = $state;
installEdit($pinned, $correct + ['slug'=>$auto]);
$pinned['catalog']['one']['facts'][0]['value'] = 'Changed';
installEdit($pinned);
slugExpect($pinned['pageRegistry']['fr']['byId']['one'] === $auto && count($pinned['slugLog']) === 3
    && $pinned['pageRegistry']['en']['byId']['one'] === 'athena-changed-deity',
    'Confirming the live name records and protects it');
installEdit($pinned, null, true); // English changed automatically.
installEdit($pinned, null, true);
slugExpect(!$pinned['slugExceptions'], 'Undo a policy-only change');
$restricted = $state;
$restricted['catalog']['one']['sources'][1]['policy']['export'] = false;
$beforeCorrection = $restricted;
refuseEdit($restricted, array_replace($alias, ['slug'=>'athena']));
installEdit($restricted, $correct + ['slug'=>'athena-deesse']);
installEdit($restricted, array_replace($alias, ['slug'=>'athena']));
slugExpect($restricted['pageRegistry']['fr']['aliases']['athena'] === 'one', 'Public title alias independent of restricted fact');
refuseEdit($restricted, array_replace($alias, ['slug'=>'athena-hellas']));
installEdit($state, $alias);
installEdit($state, $alias);
slugExpect(count($state['slugLog']) === 2, 'Alias replay is a no-op');
foreach (['athena-first','athena-second'] as $name) {
    installEdit($state, $correct + ['slug'=>$name]);
}
$replay = installEdit($state);
slugExpect(count($state['slugLog']) === 4 && $replay['report']['fr'][0]['reason'] === 'exception', 'A manual exception survives recalculation');
foreach (['athena-first',$auto,'athéna'] as $prior) {
    installEdit($state, null, true);
    $fr = $state['pageRegistry']['fr'];
    slugExpect($fr['byId']['one'] === $prior, "Reverse to $prior");
    foreach (['athena-first','athena-second','athena-deesse',$auto,'athéna'] as $name) {
        slugExpect(($fr['bySlug'][$name] ?? $fr['aliases'][$name] ?? null) === 'one', 'Every previous owner persists');
    }
}
slugExpect(!$state['slugUndo'] && !$state['slugRevision'], 'No active custom rule');
foreach (['2027','2027-01-01','Invalid','a/b','a--b',str_repeat('a',65)] as $slug) {
    refuseEdit($state, $correct + compact('slug'));
}
refuseEdit($state, array_replace($alias, ['id'=>'missing']));
refuseEdit($state, $enable + ['untrusted'=>true]);
$hidden = $state;
$hidden['pageRegistry']['fr']['aliases']['retired'] = 'withdrawn';
$hidden['legacyPaths']['legacy'] = 'other';
$hidden['pageRegistry']['fr']['byId']['withdrawn'] = 'withdrawn-only';
foreach (['retired','legacy','withdrawn-only'] as $slug) {
    refuseEdit($hidden, $correct + compact('slug'));
    refuseEdit($hidden, array_replace($alias, compact('slug')));
}
installEdit($state, $enable);
$state['catalog']['one']['facts'][0]['value'] = 'Second';
installEdit($state);
$second = 'athena-divinite-second';
slugExpect($state['pageRegistry']['fr']['byId']['one'] === $second, 'Second automatic change');
installEdit($state, $correct + ['slug'=>'athena-special']);
installEdit($state, ['action'=>'release'] + $base);
slugExpect($state['pageRegistry']['fr']['byId']['one'] === $second && !$state['slugExceptions'], 'Release an exception');
installEdit($state, null, true);
slugExpect(isset($state['slugExceptions']['fr']['one']), 'Undo restores exception');
$withdrawn = $state;
unset($withdrawn['catalog']['one']);
try {
    installEdit($withdrawn, null, true);
    throw new LogicException('Cannot undo a withdrawn page');
} catch (RuntimeException) {
}
$empty = slugExample();
$empty['catalog'] = [];
installEdit($empty, $enable);
$empty['catalog'] = slugExample()['catalog'];
PageLibrary::reserve($empty);
slugExpect($empty['pageRegistry']['fr']['byId']['one'] === $auto, 'Activate before first arrival');
echo "Verified activation, aliases, exceptions, successive corrections, rollback and withheld claims.\n";
