"""A small event-driven market using the installed abmseed wheel."""
import json
from abmseed import EventQueue

def run():
    queue = EventQueue()
    queue.schedule(1, 0, json.dumps({"kind": "restock", "quantity": 2}))
    queue.schedule(1, 1, json.dumps({"kind": "buy", "buyer": 0}))
    queue.schedule(3, 1, json.dumps({"kind": "buy", "buyer": 1}))
    cancelled = queue.schedule(4, 1, json.dumps({"kind": "buy", "buyer": 2}))
    queue.cancel(cancelled)
    stock = 0
    sales = []
    while len(queue):
        time, _priority, _event_id, payload = queue.pop()
        event = json.loads(payload)
        if event["kind"] == "restock":
            stock += event["quantity"]
        elif stock:
            stock -= 1
            sales.append({"time": time, "buyer": event["buyer"]})
    return {"stock": stock, "sales": sales, "final_time": queue.now}

if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
