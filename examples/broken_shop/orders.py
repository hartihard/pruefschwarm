def open_orders(orders):
    return [order for order in orders if order["status"] == "open"


def close(order):
    return {**order, "status": "closed"}
