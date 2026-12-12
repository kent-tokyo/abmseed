import csv
import io
import unittest
from tools.experiment.checkpoint_agents import write
from tools.experiment.checkpoint_compare import compare
from tools.experiment.checkpoint_fork import fork
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointAgents(unittest.TestCase):
    def test_ids_and_counts(self):
        original=advance(create(16,16,80,30,17),3)['checkpoint']
        a=advance(original,5)['checkpoint'];b=advance(fork(original,80),5)['checkpoint']
        output=io.StringIO(newline='');write(a,b,output)
        rows=list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual(len(rows),compare(a,b)['agents_moved'])
        self.assertGreater(len(rows),0)
        self.assertEqual([int(r['agent_id']) for r in rows],sorted(int(r['agent_id']) for r in rows))
        with self.assertRaises(ValueError): write(a,original,io.StringIO())


if __name__ == '__main__': unittest.main()
