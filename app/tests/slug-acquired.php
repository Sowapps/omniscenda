<?php
declare(strict_types=1);

use App\PrivateV1\{InstalledCatalogue, PagePaths, ReviewedNames};

require __DIR__.'/slug-fixture.php';

// No ambient installation. A projection is tied to the exact public subject and cited opening.
$root = sys_get_temp_dir().'/os-naming-'.bin2hex(random_bytes(8));
mkdir($root.'/navigation', 0700, true);
$id = 'article-'.str_repeat('c', 24);
$file = $root.'/navigation/cc.json';
try {
    InstalledCatalogue::follow($root);
    $row = ['id'=>$id, 'title'=>'Acoustique appliquée', 'type'=>'Article',
            'lead'=>'Dans une salle, les surfaces modifient le son.', '_leadRefs'=>['source']];
    $labels = ['title'=>'Applied acoustics', 'fr'=>'discipline', 'en'=>'discipline',
        'proof'=>hash('sha256', $row['title']."\n".$row['lead'])];
    file_put_contents($file, json_encode([$id=>['title'=>$row['title'], 'naming'=>$labels]], JSON_THROW_ON_ERROR));
    slugExpect(PagePaths::portable($row,'en') === 'applied-acoustics-discipline', 'Reviewed English usage');
    slugExpect(PagePaths::portable($row,'fr') === 'acoustique-appliquee-discipline', 'French title preserved');
    foreach (['title'=>'Autre', 'lead'=>'Autre.', '_leadRefs'=>[]] as $field=>$change) {
        $other = array_replace($row, [$field=>$change]);
        slugExpect(ReviewedNames::acquired($other) === null, 'No stale or restricted evidence: '.$field);
    }
    InstalledCatalogue::follow($root.'/other');
    slugExpect(ReviewedNames::acquired($row) === null, 'No stale navigation between editions');
} finally {
    InstalledCatalogue::forget();
    if (is_file($file)) {
        unlink($file);
    }
    rmdir($root.'/navigation');
    rmdir($root);
}
echo "Acquired naming OK\n";
