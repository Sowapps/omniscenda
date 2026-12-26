<?php

declare(strict_types=1);

// One revision must read the same whether its surroundings or the whole catalogue are projected.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{SectionAnchors, Visitor};

$terms = ['read'=>true,'reference'=>true,'quote'=>true,'export'=>true,'revoked'=>false,'attribution'=>'Fixture'];
$row = static fn(int $n, int $revision, array $relations, string $link): array => [
    'id'=>"subject-$n",'slug'=>"subject-$n",'title'=>"Subject $n",'kind'=>'subject','type'=>'Article','lang'=>'fr',
    'revision'=>$revision,'published'=>true,'allowed'=>true,'lead'=>"Lead $n.",'leadRefs'=>['s'],
    'sections'=>[['heading'=>'A','text'=>"Text $revision. [voir]($link)",'refs'=>['s']],['heading'=>'B','text'=>"Plain $n.",'refs'=>['s']]],
    'facts'=>[],'relations'=>$relations,'policy'=>$terms,
    'sources'=>[['id'=>'s','title'=>"Source $n",'locator'=>'p. 1','url'=>"https://example.org/$n",'policy'=>$terms]],
];
$edge = static fn(int $n, string $kind): array => ['kind'=>$kind,'target'=>"subject-$n",'label'=>'Lien'];
mt_srand(11);
$size = 40;
$catalog = $archive = [];
for ($n = 0; $n < $size; ++$n) {
    [$near, $far] = [mt_rand(0, $size - 1), mt_rand(0, $size - 1)];
    $catalog["subject-$n"] = $row($n, 2, [$edge($near, 'related_to')], "subject-$near");
    // The earlier text links to a subject that only links back, that it names, or that it never named.
    $archive["subject-$n"] = [$row($n, 1, $n % 3 ? [$edge($far, 'part_of')] : [], 'subject-' . ($n % 2 ? $far : $near))];
}
foreach ([5, 12, 23] as $n) {
    $catalog["subject-$n"]['allowed'] = false;
}
foreach ([7=>8, 15=>31] as $n=>$other) {
    $catalog["subject-$n"]['slug'] = "subject-$other";
}
$archive['subject-20'][0]['slug'] = 'subject-21';

[$slugs, $incoming] = (new ReflectionMethod(SectionAnchors::class, 'links'))->invoke(null, $catalog);
$near = new ReflectionMethod(SectionAnchors::class, 'surroundings');
$sections = static fn(array $records, string $id): ?array => array_column(Visitor::project($records, 'fr', false, true), 'sections', 'id')[$id] ?? null;
$largest = $visible = $linked = 0;
foreach ($archive as $id=>[$old]) {
    $around = $near->invoke(null, $catalog, $id, $old, $slugs, $incoming);
    $whole = $sections(array_replace($catalog, [$id=>$old]), $id);
    if ($sections($around, $id) !== $whole) {
        throw new RuntimeException("The surroundings of $id do not read as the catalogue does.");
    }
    $largest = max($largest, count($around));
    $visible += $whole !== null;
    $linked += count($whole ?? []) === 2;
}
// The comparison must meet hidden, unlinked and linked texts, and stay far from the whole catalogue.
if ($visible === $size || $linked === 0 || $linked === $visible || $largest > $size / 2) {
    throw new RuntimeException("Weak comparison: $visible visible, $linked linked, $largest records.");
}
echo "OK\n";
