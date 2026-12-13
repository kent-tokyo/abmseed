"""Verify the shared fixed random vectors against the installed Python wheel."""
import json
from pathlib import Path
import abmseed

cases = json.loads(Path('tests/random_bindings/cases.json').read_text())
for case in cases:
    seed, tick = int(case['seed']), int(case['tick'])
    agent, stream, bound = case['agent'], case['stream'], case['bound']
    assert str(abmseed.random_draw(seed, tick, agent, stream)) == case['draw']
    assert abmseed.random_sample(seed, tick, agent, stream, bound) == case['sample']
    assert abmseed.random_draws(seed, tick, [agent, agent], stream) == [int(case['draw'])] * 2
    assert abmseed.random_samples(seed, tick, [agent, agent], stream, bound) == [case['sample']] * 2
print(f'Python random vectors passed ({len(cases)} cases)')
