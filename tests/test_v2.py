import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.checkout_v1 import checkout as checkout_v1
from src.checkout_v2 import checkout


SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPT = SUBMISSION_ROOT / "src" / "checkout_v2.py"


class CheckoutV2Tests(unittest.TestCase):
    def test_eligible_controls_discount_threshold_and_amount(self):
        cases = [(0, 0), (500_000, 0), (500_001, 40_000), (600_013, 48_001)]
        for eligible, discount in cases:
            with self.subTest(eligible=eligible):
                result = checkout({"id": "A", "subtotal": 1_050_000, "shipping": 30_000, "eligible": eligible})
                self.assertEqual(result, {
                    "id": "A",
                    "automatic_discount": discount,
                    "voucher_discount": 0,
                    "shipping": 0,
                    "total": 1_050_000 - discount,
                })

    def test_shipping_and_total_use_full_subtotal(self):
        below = checkout({"id": "A", "subtotal": 1_049_999, "eligible": 600_000, "shipping": 30_000})
        at = checkout({"id": "B", "subtotal": 1_050_000, "eligible": 600_000, "shipping": 30_000})
        self.assertEqual((below["shipping"], below["total"]), (30_000, 1_031_999))
        self.assertEqual((at["shipping"], at["total"]), (0, 1_002_000))

    def test_discount_cap_uses_eligible(self):
        cases = [(1_124_999, 89_999), (1_125_000, 90_000), (1_500_000, 90_000)]
        for eligible, discount in cases:
            with self.subTest(eligible=eligible):
                result = checkout({"id": "A", "subtotal": 2_000_000, "eligible": eligible, "shipping": 30_000})
                self.assertEqual((result["automatic_discount"], result["total"]), (discount, 2_000_000 - discount))

    def test_eligible_is_required_and_must_be_an_integer_within_subtotal(self):
        order = {"id": "A", "subtotal": 100, "shipping": 0}
        self.assertEqual(checkout(order), {"id": "A", "error": "INVALID_INPUT"})
        for value in (True, False, "100", None, 100.0, 99.5, -1, 101):
            with self.subTest(value=value):
                self.assertEqual(checkout({**order, "eligible": value}), {"id": "A", "error": "INVALID_INPUT"})

    def test_matches_v1_when_eligible_equals_subtotal(self):
        subtotals = (
            0, 499_999, 500_000, 500_001, 500_013, 1_049_999, 1_050_000,
            1_124_999, 1_125_000, 1_000_000_000, 1_000_000_001, True, "500000",
        )
        for subtotal in subtotals:
            for shipping in (0, 30_000, 1_000_000_000, 1_000_000_001, True):
                with self.subTest(subtotal=subtotal, shipping=shipping):
                    order = {"id": "A", "subtotal": subtotal, "shipping": shipping}
                    self.assertEqual(checkout({**order, "eligible": subtotal}), checkout_v1(order))

    def test_cli_file_and_stdin_match_and_keep_processing_after_invalid_order(self):
        sample_path = SUBMISSION_ROOT / "data" / "input" / "sample_v2.json"
        file_result = subprocess.run(
            [sys.executable, "-B", str(CHECKOUT_SCRIPT), str(sample_path)],
            check=True, capture_output=True, text=True,
        )
        sample_rows = json.loads(sample_path.read_text(encoding="utf-8"))
        bad_order = {"id": "bad", "subtotal": 1, "shipping": 0}
        stdin_result = subprocess.run(
            [sys.executable, "-B", str(CHECKOUT_SCRIPT)],
            input=json.dumps([sample_rows[0], bad_order, *sample_rows[1:]]),
            check=True, capture_output=True, text=True,
        )
        results = json.loads(stdin_result.stdout)
        self.assertEqual(results.pop(1), {"id": "bad", "error": "INVALID_INPUT"})
        self.assertEqual(results, json.loads(file_result.stdout))
        self.assertEqual([row["total"] for row in results], [30_000, 30_001, 529_999])

    def test_cli_keeps_processing_after_oversized_integers(self):
        oversized = "9" * 5_000
        orders = (
            "["
            f'{{"id":"bad-subtotal","subtotal":{oversized},"shipping":0,"eligible":0}},'
            f'{{"id":"bad-shipping","subtotal":1,"shipping":-{oversized},"eligible":1}},'
            f'{{"id":"bad-eligible","subtotal":1,"shipping":0,"eligible":{oversized}}},'
            '{"id":"ok","subtotal":1,"shipping":10,"eligible":1}'
            "]"
        )
        expected = [
            {"id": "bad-subtotal", "error": "INVALID_INPUT"},
            {"id": "bad-shipping", "error": "INVALID_INPUT"},
            {"id": "bad-eligible", "error": "INVALID_INPUT"},
            {"id": "ok", "automatic_discount": 0, "voucher_discount": 0, "shipping": 10, "total": 11},
        ]

        with TemporaryDirectory() as temp:
            input_path = Path(temp) / "orders.json"
            input_path.write_text(orders, encoding="utf-8")
            cases = [("file", [str(input_path)], None), ("stdin", [], orders)]
            for mode, args, stdin in cases:
                with self.subTest(mode=mode):
                    result = subprocess.run(
                        [sys.executable, "-B", str(CHECKOUT_SCRIPT), *args],
                        input=stdin, capture_output=True, encoding="utf-8",
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), expected)


if __name__ == "__main__":
    unittest.main()
