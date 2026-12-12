import csv
import io
import unittest
from tools.experiment.checkpoint_snapshot_csv import write
from tools.experiment.schelling_checkpoint import advance, create, restore


class SnapshotCSV(unittest.TestCase):
    def test_positions_and_order(self):
        state=advance(create(8,8,80,40,17),4)['checkpoint'];model=restore(state)
        out=io.StringIO(newline='');write(state,out)
        rows=list(csv.DictReader(io.StringIO(out.getvalue())))
        positions=model.agent_positions();cells=model.snapshot()
        self.assertEqual(len(rows),len(positions))
        for ident,row in enumerate(rows):
            cell=positions[ident]
            self.assertEqual((int(row['agent_id']),int(row['x']),int(row['y']),int(row['attribute'])),(ident,cell%8,cell//8,cells[cell]))
            self.assertEqual(row['tick'],'4')


if __name__ == '__main__': unittest.main()
