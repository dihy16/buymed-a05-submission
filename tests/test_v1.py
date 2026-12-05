import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.checkout_v1 import checkout


SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPT = SUBMISSION_ROOT / "src" / "checkout_v1.py"


class CheckoutV1Tests(unittest.TestCase):
    def test_discount_starts_above_500000_and_rounds_down(self):
        cases = [(499_999, 0), (500_000, 0), (500_001, 40_000), (500_013, 40_001)]
        for subtotal, discount in cases:
            with self.subTest(subtotal=subtotal):
                result = checkout({"id": "A", "subtotal": subtotal, "shipping": 30_000})
                self.assertEqual(result, {
                    "id": "A",
                    "automatic_discount": discount,
                    "voucher_discount": 0,
                    "shipping": 30_000,
                    "total": subtotal - discount + 30_000,
                })

    def test_free_shipping_uses_subtotal_before_discount(self):
        below = checkout({"id": "A", "subtotal": 1_049_999, "shipping": 30_000})
        at = checkout({"id": "B", "subtotal": 1_050_000, "shipping": 30_000})
        self.assertEqual((below["shipping"], below["total"]), (30_000, 996_000))
        self.assertEqual((at["shipping"], at["total"]), (0, 966_000))

    def test_discount_cap_and_maximum_amounts(self):
        cases = [(1_124_999, 89_999), (1_125_000, 90_000), (1_000_000_000, 90_000)]
        for subtotal, discount in cases:
            with self.subTest(subtotal=subtotal):
                result = checkout({"id": "A", "subtotal": subtotal, "shipping": 1_000_000_000})
                self.assertEqual((result["automatic_discount"], result["total"]), (discount, subtotal - discount))

    def test_invalid_or_missing_amounts_return_only_id_and_error(self):
        bad_values = (True, False, "0", None, 0.0, 0.5, -1, 1_000_000_001)
        for field in ("subtotal", "shipping"):
            order = {"id": "A", "subtotal": 1_050_000, "shipping": 500}
            del order[field]
            self.assertEqual(checkout(order), {"id": "A", "error": "INVALID_INPUT"})
            for value in bad_values:
                with self.subTest(field=field, value=value):
                    order[field] = value
                    self.assertEqual(checkout(order), {"id": "A", "error": "INVALID_INPUT"})

    def test_extra_fields_are_ignored(self):
        order = {"id": "A", "subtotal": 0, "shipping": 0, "voucher_discount": 90_000}
        self.assertEqual(checkout(order), {
            "id": "A",
            "automatic_discount": 0,
            "voucher_discount": 0,
            "shipping": 0,
            "total": 0,
        })

    def test_cli_file_and_stdin_match_and_keep_processing_after_invalid_order(self):
        sample_path = SUBMISSION_ROOT / "data" / "input" / "sample_v1.json"
        file_result = subprocess.run(
            [sys.executable, "-B", str(CHECKOUT_SCRIPT), str(sample_path)],
            check=True, capture_output=True, text=True,
        )
        sample_rows = json.loads(sample_path.read_text(encoding="utf-8"))
        bad_order = {"id": "đơn-sai", "subtotal": True, "shipping": 0}
        stdin_result = subprocess.run(
            [sys.executable, "-B", str(CHECKOUT_SCRIPT)],
            input=json.dumps([sample_rows[0], bad_order, *sample_rows[1:]], ensure_ascii=False),
            check=True, capture_output=True, encoding="utf-8",
        )
        results = json.loads(stdin_result.stdout)
        self.assertEqual(results.pop(1), {"id": "đơn-sai", "error": "INVALID_INPUT"})
        self.assertEqual(results, json.loads(file_result.stdout))
        self.assertEqual([row["total"] for row in results], [30_000, 30_001, 529_999])

    def test_cli_keeps_processing_after_oversized_integers(self):
        oversized = "9" * 5_000
        orders = (
            "["
            f'{{"id":"bad-subtotal","subtotal":{oversized},"shipping":0}},'
            f'{{"id":"bad-shipping","subtotal":1,"shipping":-{oversized}}},'
            '{"id":"ok","subtotal":1,"shipping":10}'
            "]"
        )
        expected = [
            {"id": "bad-subtotal", "error": "INVALID_INPUT"},
            {"id": "bad-shipping", "error": "INVALID_INPUT"},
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
