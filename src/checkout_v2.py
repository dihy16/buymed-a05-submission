import argparse
import json
import sys
from pathlib import Path


MAX_AMOUNT = 1_000_000_000
DISCOUNT_THRESHOLD = 500_000
DISCOUNT_PERCENT = 8
MAX_AUTOMATIC_DISCOUNT = 90_000
FREE_SHIPPING_THRESHOLD = 1_050_000


def is_valid_amount(amount, upper_bound=MAX_AMOUNT):
    return type(amount) is int and 0 <= amount <= upper_bound


def calculate_payment(order_id, subtotal, shipping, eligible):
    automatic_discount = 0
    if eligible > DISCOUNT_THRESHOLD:
        automatic_discount = min(eligible * DISCOUNT_PERCENT // 100, MAX_AUTOMATIC_DISCOUNT)

    if subtotal >= FREE_SHIPPING_THRESHOLD:
        shipping = 0

    voucher_discount = 0
    return {
        "id": order_id,
        "automatic_discount": automatic_discount,
        "voucher_discount": voucher_discount,
        "shipping": shipping,
        "total": subtotal - automatic_discount - voucher_discount + shipping,
    }


def checkout(order):
    if not isinstance(order, dict):
        return {"id": None, "error": "INVALID_INPUT"}

    order_id = order.get("id")
    subtotal = order.get("subtotal")
    shipping = order.get("shipping")
    if not isinstance(order_id, str) or not is_valid_amount(subtotal) or not is_valid_amount(shipping):
        return {"id": order_id, "error": "INVALID_INPUT"}

    eligible = order.get("eligible")
    if not is_valid_amount(eligible, upper_bound=subtotal):
        return {"id": order_id, "error": "INVALID_INPUT"}

    return calculate_payment(order_id, subtotal, shipping, eligible)


def parse_json_integer(value):
    try:
        return int(value)
    except ValueError:
        # The JSON decoder has checked the syntax. An integer over Python's
        # conversion limit can be rejected by the usual order validation.
        return None


def run_cli():
    parser = argparse.ArgumentParser(description="Calculate checkout totals from a JSON array.")
    parser.add_argument("input", nargs="?", type=Path, help="JSON input file. Defaults to stdin.")
    args = parser.parse_args()

    try:
        if args.input is None:
            orders = json.load(sys.stdin.buffer, parse_int=parse_json_integer)
        else:
            with args.input.open(encoding="utf-8-sig") as input_file:
                orders = json.load(input_file, parse_int=parse_json_integer)

        if not isinstance(orders, list):
            raise ValueError("Expected a JSON array")
    except (OSError, ValueError) as error:
        parser.exit(1, f"INVALID_INPUT: {error}\n")

    results = [checkout(order) for order in orders]
    json.dump(results, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    run_cli()
