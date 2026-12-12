"""Export checked multi-seed checkpoint comparisons as CSV."""
import csv
import sys
from .checkpoint_batch import compare
from .digest import load_json


def write(baseline, treatment, output):
    result = compare(baseline, treatment)
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['index', 'seed', 'tick', 'population', 'agents_moved', 'different_cells'])
    for row in result['pairs']:
        item = row['comparison']
        writer.writerow([row['index'], row['seed'], result['tick'], item['population'], item['agents_moved'], item['different_cells']])


def main():
    value = load_json(sys.stdin)
    write(value['baseline'], value['treatment'], sys.stdout)


if __name__ == '__main__':
    main()
