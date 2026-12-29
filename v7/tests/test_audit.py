"""Self-contained tests of public export and private replay auditing."""
import csv
import gzip
import json
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import audit7 as audit


class PairTest(unittest.TestCase):
    def test_pairs_and_ties(self):
        # A and B tie in total yet win distinct tasks. C loses to each.
        raw = struct.pack('<5H', 1, 2, 7, 3, 0)
        rows = audit.comparisons(raw, ['A', 'B', 'C'], dict(A=3, B=3, C=1), 5)
        self.assertEqual(rows, [('B', 'A', 5, 1, 1, 0), ('C', 'A', 5, 0, 2, -2),
                                ('C', 'B', 5, 0, 2, -2)])

    def test_invalid_masks(self):
        for data in [b'', b'\x01', b'\x01\x00\x00', b'\x00\x01', b'\x02\x00']:
            with self.subTest(data=data), self.assertRaises(ValueError):
                audit.comparisons(data, ['A', 'B'], dict(A=1, B=0), 1)

    def test_last_bit(self):
        methods = list(range(16))
        counts = dict.fromkeys(methods, 0)
        counts[15] = 1
        rows = audit.comparisons(b'\x00\x80', methods, counts, 1)
        self.assertEqual(len(rows), 120)
        self.assertEqual(rows[-1], (15, 14, 1, 1, 0, 1))

    def test_gzip(self):
        payload = audit.encode(['a', 'b'], [[0, 1]])
        self.assertEqual(payload, audit.encode(['a', 'b'], [[0, 1]]))
        self.assertEqual(payload[4:8], bytes(4))
        self.assertEqual(gzip.decompress(payload), b'a,b\n0,1\n')


class ReplayTest(unittest.TestCase):
    methods = ['local', 'off']
    spec = {'range': [8, 10], 'requests': {'single': 12}, 'mbps': [5, 25], 'caps': [0, 3600]}

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'private').mkdir()
        self.row = dict.fromkeys(audit.SCORES, 0)
        self.row.update(method='local', n=12, on_time=8, mean_ms=130, p95_ms=160, p99_ms=165,
                        requests=13, blocks=13, ind_mc=5200, base_mc=5200)
        for seed in range(*self.spec['range']):
            for cap in self.spec['caps']:
                for mbps in self.spec['mbps']:
                    env = f'single_{mbps}_{cap}'
                    stem = f'{env}_{seed}'
                    a = dict(self.row, seed=seed, env=env, hash=2**63+seed)
                    b = dict(a, method='off', fg_kb=200, fg_us=1600000//mbps, on_time=10)
                    path = self.root / f'scores_{stem}.csv'
                    with path.open('w', newline='') as f:
                        w = csv.DictWriter(f, audit.SCORES)
                        w.writeheader()
                        w.writerows([a, b])
                    raw = struct.pack('<12H', *([3]*7 + [1] + [2]*3 + [0]))
                    (self.root / 'private' / (stem+'.u16')).write_bytes(raw)

    def test_panel(self):
        scores, pairs, report = audit.audit(self.root, self.methods, self.spec)
        self.assertEqual((len(scores), len(pairs)), (16, 8))
        self.assertEqual(set(p[4:] for p in pairs), {(12, 3, 1, 2)})
        self.assertEqual(report['matched_input_groups'], 2)
        self.assertEqual(report['paired_tasks'], 96)
        self.assertEqual(report['negative_control_repeats'], 10)

    def test_negative_control(self):
        path = self.root / 'private' / 'single_5_3600_8.u16'
        # Swap one win and one loss while preserving both reported totals.
        path.write_bytes(struct.pack('<12H', *([3]*7 + [2, 1, 2, 2, 0])))
        with self.assertRaisesRegex(ValueError, 'negative control'):
            audit.audit(self.root, self.methods, self.spec)

    def test_public_export(self):
        suite = 'Synthetic'
        project = self.root / 'project'
        (project / 'runs').mkdir(parents=True)
        protocol = dict(methods=self.methods, suites={suite: self.spec})
        (project / 'protocol.json').write_text(json.dumps(protocol))
        dest = project / 'runs' / suite
        dest.mkdir()
        for p in list(self.root.glob('scores_*.csv')) + [self.root / 'private']:
            p.rename(dest / p.name)
        def run():
            subprocess.run([sys.executable, '-B', audit.__file__, suite], cwd=project,
                           stdout=subprocess.PIPE, check=True)
            return {p.name: p.read_bytes() for p in (project / 'results').iterdir()}
        first = run()
        self.assertEqual(first, run())
        self.assertEqual(len(first), 3)
        self.assertEqual(json.loads(first[suite+'_audit.json'])['flags'], 192)
        self.assertEqual(len(gzip.decompress(first[suite+'_scores.csv.gz']).splitlines()), 17)
        self.assertEqual(len(gzip.decompress(first[suite+'_pairs.csv.gz']).splitlines()), 9)

    def test_paper_accounting(self):
        row = dict(self.row, seed=8, env='single_5_3600', base_mc=4800, queries=1,
                   hits=1, lookup_mc=25, writes_kb=200)
        he = dict(row, method='he', bg_kb=200, bg_us=320000)
        zhu = dict(row, method='zhu', pre_count=1, pre_mc=400)
        for good in (he, zhu):
            audit.validate(good, 'single_5_3600', 8, 12, 5, 3600)
        for bad in [dict(he, writes_kb=0), dict(zhu, writes_kb=139), dict(zhu, hits=0),
                    dict(zhu, method='zhu_nopre'), dict(he, extra_mc=100)]:
            with self.subTest(row=bad), self.assertRaises(ValueError):
                audit.validate(bad, 'single_5_3600', 8, 12, 5, 3600)

    def test_wrong_hash_across_caps(self):
        p = self.root / 'scores_single_5_3600_8.csv'
        p.write_text(p.read_text().replace(str(2**63+8), str(2**63+10)))
        with self.assertRaisesRegex(ValueError, 'unmatched inputs'):
            audit.audit(self.root, self.methods, self.spec)

    def test_missing_flags(self):
        path = self.root / 'private' / 'single_25_3600_9.u16'
        other = self.root / 'private' / 'unmatched.u16'
        path.rename(other)
        with self.assertRaisesRegex(ValueError, 'outcome file set'):
            audit.audit(self.root, self.methods, self.spec)

    def test_invalid_bills(self):
        row = dict(self.row, seed=8, env='single_5_3600', method='joint')
        for change in [dict(base_mc=5201), dict(queries=1), dict(peak_kb=3601),
                       dict(writes_kb=3600*260+1), dict(bg_kb=1, bg_us=1599),
                       dict(base_mc=1600, extra_mc=1041), dict(mean_ms=float('inf')),
                       dict(peak_us=51201, direct_us=51201, bg_us=64000, bg_kb=40)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.validate(dict(row, **change), 'single_5_3600', 8, 12, 5, 3600)


if __name__ == '__main__':
    unittest.main()
