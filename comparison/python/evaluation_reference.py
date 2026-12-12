"""Generate the evaluator's expected answers for the two reproduction tasks."""
import argparse
import json

import abmseed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("A", "B"))
    case = parser.parse_args().case
    start, thresholds, trace_seed = (0, [30, 40], 75) if case == "A" else (100, [25, 45], 175)
    seeds = list(range(start, start + 100))
    comparison = abmseed.compare(256, 256, 80, thresholds, seeds, 100)
    assert comparison["valid"] == 100
    record = abmseed.create_record(256, 256, 80, thresholds, trace_seed, 100)
    replay = abmseed.replay_record(record)
    assert replay["baseline"] == comparison["pairs"][trace_seed - start]["baseline"]
    assert replay["treatment"] == comparison["pairs"][trace_seed - start]["treatment"]
    print(json.dumps({
        "case": case,
        "mean_and_ci95": comparison["mean_and_ci95"],
        "record": record,
        "first_decision": replay["first_decision"],
        "first_movement": replay["first_movement"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
