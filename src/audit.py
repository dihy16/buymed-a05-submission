import csv
import json
from pathlib import Path


def writeCSV(filename, header, data):
    with open(filename, 'w', encoding='utf-8', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)
        writer.writerows(data)


def writeJSON(filename, data):
    with open(filename, 'w', encoding='utf-8') as jsonfile:
        json.dump(data, jsonfile, indent=4)
        jsonfile.write('\n')


def usdToVND(usd):
    return usd * 24_500


def classifyOrder(order, seen_order_ids, row_number):
    order_id = order['order_id']
    if order_id in seen_order_ids:
        return None, 'DUPLICATE'

    # A rejected first occurrence still makes later rows duplicates.
    seen_order_ids.add(order_id)
    if order.get('status') != 'COMPLETED':
        return None, 'STATUS'

    amount_text = (order.get('amount') or '').strip()
    if not amount_text:
        return None, 'MISSING_AMOUNT'
    try:
        amount = int(amount_text)
    except ValueError as error:
        raise ValueError(f'Row {row_number} ({order_id}) has a non-integer amount: {amount_text!r}') from error

    if amount < 0:
        return None, 'NEGATIVE_AMOUNT'

    if order.get('currency') not in ('VND', 'USD'):
        return None, 'CURRENCY'

    return amount, None


def cleanOrders(path, output_dir='.'):
    clean_orders = []
    excluded_orders = []
    total_revenue_vnd = 0
    revenue_by_customer = {}
    seen_order_ids = set()

    with open(path, encoding='utf-8-sig', newline='') as csvfile:
        reader = csv.reader(csvfile)
        header = next(reader, ())
        previous_line = reader.line_num

        for fields in reader:
            row_number = previous_line + 1
            previous_line = reader.line_num
            if not fields:
                continue

            order = dict(zip(header, fields))
            order_id = order['order_id']
            amount, reason = classifyOrder(order, seen_order_ids, row_number)
            if reason is not None:
                excluded_orders.append([row_number, order_id, reason])
                continue

            customer_id = order['customer_id']
            revenue_vnd = usdToVND(amount) if order['currency'] == 'USD' else amount
            clean_orders.append([order_id, customer_id, revenue_vnd])
            total_revenue_vnd += revenue_vnd
            revenue_by_customer[customer_id] = revenue_by_customer.get(customer_id, 0) + revenue_vnd

    summary = {
        'valid_orders': len(clean_orders),
        'revenue_vnd': total_revenue_vnd,
        'revenue_by_customer': revenue_by_customer,
    }
    output_dir = Path(output_dir)
    writeCSV(output_dir / 'clean.csv', ('order_id', 'customer_id', 'revenue_vnd'), clean_orders)
    writeCSV(output_dir / 'excluded.csv', ('row', 'order_id', 'reason'), excluded_orders)
    writeJSON(output_dir / 'summary.json', summary)


def main():
    data_dir = Path(__file__).resolve().parents[1] / 'data'
    orders_path = data_dir / 'input' / 'orders.csv'
    output_dir = data_dir / 'output'
    output_dir.mkdir(parents=True, exist_ok=True)
    cleanOrders(orders_path, output_dir=output_dir)


if __name__ == '__main__':
    main()
