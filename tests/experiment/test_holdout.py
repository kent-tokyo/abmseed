import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.calibration_score import score
from tools.experiment.rank_calibration import rank
from tools.experiment.holdout import evaluate_holdout


class Holdout(unittest.TestCase):
    def test_new_seeds_and_rejection(self):
        d = design({'samples':2,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        training = evaluate({'design':d, 'width':8, 'height':8, 'steps':2, 'seeds':[1,2]})
        ranking = rank(score(training, .5), 2)
        result = evaluate_holdout(ranking, training, [3, 4])
        self.assertEqual(result['seeds'], ['3','4'])
        self.assertEqual(len(result['candidates']), 2)
        for seeds in ([2,3], [3,3], [], [True], [2**64]):
            with self.assertRaises(ValueError): evaluate_holdout(ranking, training, seeds)
        bad = dict(ranking, engine_version='wrong')
        with self.assertRaises(ValueError): evaluate_holdout(bad, training, [3])
        with self.assertRaises(ValueError): evaluate_holdout(dict(ranking, ranked=[]), training, [3])
        dup = dict(ranking, ranked=ranking['ranked'] * 2)
        with self.assertRaises(ValueError): evaluate_holdout(dup, training, [3])
        bad_training = dict(training, candidates=training['candidates'] * 2)
        with self.assertRaises(ValueError): evaluate_holdout(ranking, bad_training, [3])


if __name__ == '__main__': unittest.main()
