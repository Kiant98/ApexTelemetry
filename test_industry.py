import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from analysis_core import ordinal
from dossier import infrastructure
from industry_data import production, queue_rates
from industry_view import series, normalize, history
from insights import archived_changes, evidence, paired, report


class IndustryTests(unittest.TestCase):
    def setUp(self):
        self.tables = {}

    def add(self, name, cols, rows):
        self.tables[name] = (cols.split() if isinstance(cols, str) else cols, list(rows))

    def test_provinces_and_states_are_distinct(self):
        factory = ('arms_factory', [('$286c', 4), ('$4880', 3), ('$487f', 0.2)])
        states = [(1, [('$283e', 'AAA'), ('$2f59', [factory])]), (2, [('$283e', 'BBB')])]
        railway = ('$4cc1', [('$286c', 2), ('$4880', 2)])
        provinces = [('11', [('$2f59', [railway])]), ('13', [('$283f', 'BBB')]),
                     ('22', [('$283f', 'AAA')])]
        locations = {'11': 1, '12': 1, '13': 1, '21': 2, '22': 2}
        infrastructure([('$3361', [(None, 1)])], states, provinces, 'AAA', self.tables,
                       self.add, locations, str)
        cols, rows = self.tables['省份建筑']
        self.assertEqual([r[0] for r in rows], [11, 12, 22])
        self.assertEqual([r[cols.index('铁路')] for r in rows], [2, 0, 0])
        self.assertNotIn('军用工厂', cols)
        self.assertEqual(rows[-1][2], '非核心')
        totals = {r[0]: r[1:] for r in self.tables['建筑汇总'][1]}
        self.assertEqual(totals['军用工厂'][:5], [4, 4, 0, 3, 1])
        self.assertEqual(totals['民用工厂'][0], 0)
        self.assertEqual(len(self.tables['受损建筑'][1]), 1)

    def test_line_and_model_aggregation(self):
        line = [('$b', [('$b', 22)]), ('$3643', [('$b', 33)]), ('$35ce', 1),
                ('$35c9', 2), ('$6e', 0.4), ('$2853', 0.8), ('$2fac', 0.2),
                ('$35b3', [(None, 1638400), (None, 0)])]
        production([('$2fb0', line), ('$2fb0', line)], {33: ('infantry_equipment_1', [])}, str, {}, self.add)
        row = self.tables['生产线'][1][0]
        self.assertEqual(row[1:6], [1, 2, 4, 0.5, 33])
        self.assertEqual(row[8:13], [50, 4, 2, 8, 25])
        self.assertEqual(row[-1], 22)
        self.assertEqual(self.tables['型号汇总'][1][0][1:6], [2, 2, 4, 8, 1])
        production([('$2fb1', line)], {}, str, {}, self.add)
        self.assertIsNone(self.tables['生产线'][1][0][8])

    def test_queue_weighted_rate_and_missing_values(self):
        rates = list(queue_rates([['a', 1, 2, 5], ['a', 2, 3, 15], ['b', 3, 2, None]]))
        self.assertEqual(rates, [['a', 2, 5, 20, 4], ['b', 1, 2, None, None]])

    def test_counter_reset_and_no_leap_day(self):
        data = [('1936.02.28', {'x': 2}), ('1936.03.01', {'x': 6}),
                ('1936.03.03', {'x': 1}), ('1936.03.05', {'x': 7})]
        self.assertEqual(series(data, 'x', True), {'1936.03.01': 4, '1936.03.05': 3})
        self.assertEqual(normalize({'a': 2, 'b': 2}), [('a', 50), ('b', 50)])
        self.assertEqual(paired({'a': 1}, {'b': 2}), (0, None))
        self.assertEqual(paired(dict(enumerate([1, 2, 3])), dict(enumerate([6, 4, 2]))), (3, -1))

    def test_context_run_tag_and_dates(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / 'test.db'
            with contextlib.closing(sqlite3.connect(db)) as c:
                c.execute('CREATE TABLE records (id INTEGER PRIMARY KEY,run,tag,stamp,kind,code,data)')
                for run, tag, code in [(1, 'AAA', 'matching'), (2, 'AAA', 'wrongrun'), (1, 'BBB', 'wrongtag')]:
                    c.execute("INSERT INTO records VALUES(NULL,?,?,'1936.01.03','event',?,'{}')", (run, tag, code))
                for i in [1, 4]:
                    c.execute("INSERT INTO records VALUES(NULL,1,'AAA',?,'sample','',?)",
                              (f'1936.01.0{i}', json.dumps({'MIL': i, 'STATES': i})))
                c.commit()
            ctx = (str(db), 1, 'AAA')
            self.assertEqual(len(history(*ctx, 1)), 2)
            clues = ' '.join(evidence(ctx, '1936.01.01', '1936.01.04'))
            self.assertIn('matching', clues)
            self.assertNotIn('wrong', clues)
            self.assertIn('1 → 4', clues)
            self.assertFalse(evidence(ctx, '1936.02.01', '1936.02.05'))

    def test_chart_modes_and_bounds(self):
        days = ['1936.01.01', '1936.01.02', '1936.01.03']
        data = [('Metric', [(ordinal(d), x, d) for d, x in zip(days, [1, 3, 5])])]
        self.assertIn('n = 2', report(data, 'line', {'xmin': days[1]}))
        self.assertIn('r = 1', report(data, 'scatter', {}))
        self.assertIn('Δ 4', report(data, 'bar', {}))
        self.assertTrue(report([], 'line', {}))

    def test_daily_output_breakdown(self):
        details = {'a': {'分配工厂': 2, '每厂日产IC': 3, '日产IC': 6},
                   'b': {'分配工厂': 3, '每厂日产IC': 2.5, '日产IC': 7.5}}
        result = archived_changes(details, 'a', 'b', '日产IC')
        self.assertIn('+3.000 IC', result[-1])
        self.assertIn('-1.500 IC', result[-1])
        self.assertEqual(archived_changes(details, 'a', 'c', '日产IC'), [])
