<?php

declare(strict_types=1);

use App\PrivateV1\{AddressChange, PagePaths, SlugEdit};

require __DIR__.'/slug-fixture.php';
putenv('OS_PAGE_CACHE=/dev/null');

$state = slugExample();
$types = json_decode(file_get_contents(dirname(__DIR__).'/manual/slug-definitions.json'), true, 32, JSON_THROW_ON_ERROR);
$state['slugRules'] = [['revision'=>1,'types'=>$types['types'],'reason'=>$types['reason']]];
$rules = PagePaths::rules($state + ['slugRevision'=>1]);
$row = ['title'=>'Alpha', 'type'=>'Article', '_leadRefs'=>['main'], 'lead'=>'Alpha est un langage de requête pour un système de test.'];
slugExpect(PagePaths::portable($row,'fr',$rules) === 'alpha-langage-de-requete', 'Whole registered phrase');
slugExpect(PagePaths::portable($row,'en',$rules) === 'alpha-query-language', 'English type from an approved French definition');
slugExpect(PagePaths::portable(array_replace($row, ['_leadRefs'=>[]]),'fr',$rules) === null, 'Never infer from an uncited lead');
$paragraphs = array_replace($row, ['lead'=>"Alpha est l’interaction fondamentale qui relie ces objets.\n\nDeuxième paragraphe."]);
slugExpect(PagePaths::portable($paragraphs, 'fr', $rules) === 'alpha-interaction-fondamentale',
    'A second paragraph does not hide a cited opening class');
slugExpect(PagePaths::portable(array_replace($row, ['lead'=>"Contexte.\nAlpha est un langage de requête pour le test."]),
    'fr', $rules) === null, 'Never infer from a later paragraph');
$api = array_replace($row, ['lead'=>'Alpha est un langage de requête pour les interfaces, ou API, de test.']);
slugExpect(PagePaths::portable($api,'fr',$rules) === 'alpha-langage-de-requete', 'A later acronym is not a retraction');
$list = array_replace($row, ['lead'=>'Alpha est un langage de requête pour les comptes ou les produits.']);
slugExpect(PagePaths::portable($list,'fr',$rules) === 'alpha-langage-de-requete', 'Enumeration in a qualifier');
$limit = array_replace($row, ['lead'=>'Alpha est un langage de requête pour les comptes. Les données ne sont pas publiques.']);
slugExpect(PagePaths::portable($limit,'fr',$rules) === 'alpha-langage-de-requete', 'Separate limitation after the definition');
foreach (['Alpha est un langage de requête, ou plus exactement un format de données.',
    'Alpha est un lac, ou plutôt une lagune.',
    'Alpha est un langage de requête ; plus exactement un format de données.',
    'Alpha est un langage de requête — plus exactement un format de données.',
    'Alpha est un langage de requête pour la version 2.0, ou plutôt un format de données.',
    'Alpha est un langage de requête pour la version 2.0. Ou un format de données.',
    'Alpha est un langage de requête pour des tests… ou un format de données.',
    'Alpha est un langage de requête pour les comptes etc., mais cette définition est erronée.',
    'Alpha est un langage de requête pour le test, ou plutôt un format de données.',
    'Alpha est un langage de requête, mais cette définition est erronée.', 'Beta est un langage de requête pour Alpha.', 'Alpha ressemble à un langage de requête pour un système.',
    'Alpha est un langage de requête fictif pour un système.', 'Alpha ne désigne pas un langage de requête.',
    'Alpha est un langage de requête ou un programme.'] as $lead) {
    slugExpect(PagePaths::portable(array_replace($row, compact('lead')),'fr',$rules) === null,
        'No keyword matching or partial class: '.$lead);
}
$state['catalog']['one'] = array_replace($state['catalog']['one'], $row);
unset($state['catalog']['one']['_leadRefs']);
$unknown = $state;
$unknown['catalog']['one']['lead'] = 'Description sans classe précise.';
$kept = AddressChange::propose($unknown, [], false, ['action'=>'activate','revision'=>1,'reason'=>'Check unknown']);
slugExpect($kept['report']['fr'] === [] && $kept['pending']['fr']['unknown-type'] === ['one'],
    'An unchanged missing type appears outside the move list');
$proposal = AddressChange::propose($state, [], false, ['action'=>'activate','revision'=>1,'reason'=>'Use the new class']);
slugExpect($proposal['registry']['fr']['byId']['one'] === 'alpha-langage-de-requete', 'Real reader projections');
SlugEdit::install($state, $proposal, 'test');
$replay = AddressChange::propose($state, [], false);
slugExpect($replay['summary']['fr'] === ['unchanged'=>1], 'No repeated change');
$rollback = AddressChange::propose($state, [], true);
slugExpect($rollback['registry']['fr']['byId']['one'] === 'alpha'
    && $rollback['registry']['fr']['aliases']['alpha-langage-de-requete'] === 'one', 'Undo keeps direct owner');
echo "Verified registered definition boundaries, activation, replay and reversal.\n";
