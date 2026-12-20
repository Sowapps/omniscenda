<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

final class OpticsHost
{
    public static function context(string $profile = 'optics'): HostContext
    {
        $bindings = [
            'BLUE-CLAIM' => new RecordBinding('blue-claim-r1', '88f0f2fd9dcfa586e8bee2be5be42bf7221a1ef400ad0dd341768a27e34cf79a'),
            'BLUE-EDITION' => new RecordBinding('blue-edition-r1', '8bad92cba13392e6dcd33e852140f2678c17128e960e559f3936f83a8e017f28'),
            'BLUE-LINE' => new RecordBinding('blue-line-r1', '889ac9a8913a5d0eddaded291e9cb532aab472c3c6049499058e72c6e22fe1e0'),
            'HELD-CLAIM' => new RecordBinding('held-claim-r1', 'c935a1c2dbc264d297678637face7cc62030fe4502323e0cebb8b2e45c4704b5'),
            'HELD-EDITION' => new RecordBinding('held-edition-r1', '844472ead0907738cb1a41467fd66b43dfc45f6f8cd338da3ea4efad5b8d4419'),
            'HELD-LINE' => new RecordBinding('held-line-r1', 'd15f66d53f84cc0f44d3904679d72a20dff5a3817ed9bd7ea9c6f0c2d92951cb'),
            'OPT-SCOPE' => new RecordBinding('opt-scope-r1', 'a005912b83723179bdb02ac8d01db6738f74b3e60f86f5da6a061e098eacd9f8'),
        ];
        $rules = [];
        foreach ($bindings as $id => $binding) {
            $rules[$id][$binding->revision]['display'] = Decision::Allow;
        }
        foreach (['BLUE-LINE', 'BLUE-EDITION', 'HELD-LINE', 'HELD-EDITION'] as $id) {
            $rules[$id][$bindings[$id]->revision]['reference'] = Decision::Allow;
        }
        foreach (['BLUE-LINE', 'BLUE-EDITION'] as $id) {
            $rules[$id][$bindings[$id]->revision] += ['inspect' => Decision::Allow, 'quote' => Decision::Allow];
        }

        $currentRules = $rules;
        switch ($profile) {
            case 'wire':
            case 'optics':
            case 'policy-unverified':
            case 'integrity-mismatch':
                break;
            case 'quote-withheld':
                $currentRules['BLUE-LINE']['blue-line-r1']['quote'] = Decision::Deny;
                break;
            case 'display-withdrawn':
                $currentRules['BLUE-LINE']['blue-line-r1']['display'] = Decision::Deny;
                break;
            default:
                throw new \InvalidArgumentException('Unknown synthetic host profile.');
        }

        $snapshot = 'optics-2035';
        $time = new \DateTimeImmutable('2035-02-01T00:00:00Z');
        $cut = new PolicyCut($time, $time);
        $audience = 'demo-reader';
        $purpose = 'local-demonstration';
        $scope = 'OPT-SCOPE';
        return new HostContext(
            dirname(__DIR__, 2) . '/fixtures/optics',
            $profile === 'integrity-mismatch' ? str_repeat('0', 64)
                : 'e52904c0975622065ff04628d6e1d8245869c0d5360098c4d743b3988e1cd005',
            $snapshot, $audience, $purpose, $scope, 'optics-policy-1', 'optics-policy-1',
            $cut, $cut, array_keys($bindings), $bindings,
            new PolicyFrame(true, $snapshot, $cut, $audience, $purpose, $scope, $rules),
            new PolicyFrame($profile !== 'policy-unverified', null, $cut, $audience, $purpose, $scope, $currentRules),
        );
    }
}
