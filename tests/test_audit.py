import csv
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from src.audit import classifyOrder, cleanOrders


SUBMISSION_ROOT = Path(__file__).resolve().parents[1]


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.reader(file))


class AuditTests(unittest.TestCase):
    def test_duplicate_priority(self):
        seen = set()
        first = {'order_id': 'A', 'status': 'CANCELLED', 'amount': '', 'currency': 'EUR'}
        duplicate = {**first, 'status': 'COMPLETED', 'amount': '-1'}

        self.assertEqual(classifyOrder(first, seen, 2), (None, 'STATUS'))
        self.assertEqual(classifyOrder(duplicate, seen, 3), (None, 'DUPLICATE'))

    def test_exclusion_priority(self):
        cases = [('', 'MISSING_AMOUNT'), ('-1', 'NEGATIVE_AMOUNT'), ('0', 'CURRENCY')]
        for amount, reason in cases:
            with self.subTest(amount=amount):
                order = {'order_id': 'A', 'status': 'COMPLETED', 'amount': amount, 'currency': 'EUR'}
                self.assertEqual(classifyOrder(order, set(), 2), (None, reason))

    def test_decimal_amount(self):
        order = {'order_id': 'A', 'status': 'COMPLETED', 'amount': '1.5', 'currency': 'VND'}

        with self.assertRaisesRegex(ValueError, r'Row 7 \(A\).*non-integer amount'):
            classifyOrder(order, set(), 7)

    def test_output_files(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            orders = folder / 'input.csv'
            orders.write_text(
                'order_id,customer_id,status,amount,currency\n'
                'A,C01,CANCELLED,,EUR\n'
                'A,C01,COMPLETED,-1,EUR\n'
                '\n'
                'Z,C02,COMPLETED,0,VND\n'
                'V,C03,COMPLETED,100,VND\n'
                'U,C03,COMPLETED,25,USD\n'
                'M,C04,COMPLETED,,VND\n',
                encoding='utf-8-sig',
            )
            cleanOrders(orders, folder)

            self.assertEqual(read_csv(folder / 'clean.csv'), [
                ['order_id', 'customer_id', 'revenue_vnd'],
                ['Z', 'C02', '0'],
                ['V', 'C03', '100'],
                ['U', 'C03', '612500'],
            ])
            self.assertEqual(read_csv(folder / 'excluded.csv'), [
                ['row', 'order_id', 'reason'],
                ['2', 'A', 'STATUS'],
                ['3', 'A', 'DUPLICATE'],
                ['8', 'M', 'MISSING_AMOUNT'],
            ])
            summary = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual(summary, {
                'valid_orders': 3,
                'revenue_vnd': 612_600,
                'revenue_by_customer': {'C02': 0, 'C03': 612_600},
            })
            self.assertIs(type(summary['revenue_vnd']), int)
            for amount in summary['revenue_by_customer'].values():
                self.assertIs(type(amount), int)


class AuditOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            script = folder / 'src' / 'audit.py'
            orders_path = folder / 'data' / 'input' / 'orders.csv'
            output = folder / 'data' / 'output'
            script.parent.mkdir()
            orders_path.parent.mkdir(parents=True)

            shutil.copyfile(SUBMISSION_ROOT / 'src' / 'audit.py', script)
            shutil.copyfile(SUBMISSION_ROOT / 'data' / 'input' / 'orders.csv', orders_path)
            subprocess.run([sys.executable, '-B', str(script)], cwd=folder, check=True)

            cls.orders = read_csv(orders_path)[1:]
            cls.clean = read_csv(output / 'clean.csv')[1:]
            cls.excluded = read_csv(output / 'excluded.csv')[1:]
            cls.summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))

    def test_all_rows_accounted_for(self):
        self.assertEqual(len(self.clean), 20)
        self.assertEqual(len(self.excluded), 30)
        self.assertEqual(len(self.orders), len(self.clean) + len(self.excluded))
        self.assertEqual(len({row[0] for row in self.clean}), len(self.clean))
        self.assertEqual(len({row[0] for row in self.excluded}), len(self.excluded))

    def test_reason_counts(self):
        counts = Counter(reason for _, _, reason in self.excluded)
        self.assertEqual(counts, {
            'DUPLICATE': 5, 'STATUS': 22, 'MISSING_AMOUNT': 1, 'NEGATIVE_AMOUNT': 1, 'CURRENCY': 1,
        })

    def test_currency_conversion(self):
        excluded_lines = {int(row[0]) for row in self.excluded}
        totals = Counter()
        for number, (_, _, _, amount, currency) in enumerate(self.orders, start=2):
            if number not in excluded_lines:
                totals[currency] += int(amount)

        converted = totals['VND'] + totals['USD'] * 24_500
        self.assertEqual(converted, self.summary['revenue_vnd'])

    def test_summary_totals(self):
        total = self.summary['revenue_vnd']
        self.assertEqual(len(self.clean), self.summary['valid_orders'])
        self.assertEqual(total, 9_582_500)
        self.assertEqual(sum(int(row[2]) for row in self.clean), total)
        self.assertEqual(sum(self.summary['revenue_by_customer'].values()), total)

    def test_customer_revenue(self):
        totals = Counter()
        for _, customer, revenue_vnd in self.clean:
            totals[customer] += int(revenue_vnd)

        expected = {
            'C01': 1_070_000, 'C02': 2_290_000, 'C03': 1_620_000, 'C04': 1_130_000,
            'C05': 710_000, 'C06': 970_000, 'C07': 1_792_500,
        }
        self.assertEqual(dict(totals), self.summary['revenue_by_customer'])
        self.assertEqual(dict(totals), expected)

    def test_matches_sql(self):
        clean, excluded = expected_rows_from_sql(self.orders)
        self.assertCountEqual(self.clean, clean)
        self.assertCountEqual(self.excluded, excluded)


def expected_rows_from_sql(orders):
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('''
            CREATE TABLE orders (
                source_row INTEGER PRIMARY KEY,
                order_id TEXT,
                customer_id TEXT,
                status TEXT,
                amount TEXT,
                currency TEXT
            )
        ''')
        db.executemany(
            'INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)',
            ((number, *order) for number, order in enumerate(orders, start=2)),
        )
        rows = db.execute('''
            WITH ranked AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_row) AS occurrence
                FROM orders
            )
            SELECT source_row, order_id, customer_id,
                CASE
                    WHEN occurrence > 1 THEN 'DUPLICATE'
                    WHEN status <> 'COMPLETED' THEN 'STATUS'
                    WHEN TRIM(amount) = '' THEN 'MISSING_AMOUNT'
                    WHEN CAST(amount AS INTEGER) < 0 THEN 'NEGATIVE_AMOUNT'
                    WHEN currency NOT IN ('VND', 'USD') THEN 'CURRENCY'
                END AS reason,
                CAST(amount AS INTEGER) * CASE WHEN currency = 'USD' THEN 24500 ELSE 1 END AS revenue_vnd
            FROM ranked
        ''').fetchall()

    clean = [[order_id, customer_id, str(vnd)] for _, order_id, customer_id, reason, vnd in rows if reason is None]
    excluded = [[str(number), order_id, reason] for number, order_id, _, reason, _ in rows if reason is not None]
    return clean, excluded


if __name__ == '__main__':
    unittest.main()
