import concurrent.futures
import unittest
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from events.translate import Translator
from evidence.export import LocalSink, export


class Api:
    count = 0
    last = None

    def authorize(self, route, kind):
        if kind != "Check":
            raise PermissionError()

    def stack(self, route):
        return dict(apiVersion="iacstack.io/v1alpha1", kind="IaCStack", spec={},
                    metadata=dict(namespace="payments", name="web", uid="one", generation=1),
                    status=dict(observedGeneration=1, capabilities=dict(
                        version="v1", alias="web", check=True, generation=1,
                        intentHash="b"*64, integrationHash="a"*64, resolutionHash="c"*64)))

    def create_check(self, body):
        self.count += 1
        self.last = dict(body, metadata=dict(body["metadata"], uid="receipt"))
        raise TimeoutError()

    def get_check(self, route, name):
        return self.last


class Integration(unittest.TestCase):
    def test_replay(self):
        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        route = dict(namespace="payments", name="web", uid="one", integrationHash="a"*64,
                     destination="payments-prod-web")
        routes = {("local", "ops", "web"): route}
        event = dict(source="ops", version="v1", eventId="evt", occurredAt=now.isoformat(),
                     targetKey="web", eventType="configuration.changed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"events.db"
            api = Api()
            first = Translator(path, routes, api)
            self.assertEqual(first.deliver("local", event, now), "receipt")
            first.db.close()
            api.last = None
            again = Translator(path, routes, api)
            self.assertEqual(again.deliver("local", event, now), "receipt")
            self.assertEqual(api.count, 1)
            with self.assertRaisesRegex(ValueError, "Conflict"):
                again.deliver("local", dict(event, occurredAt="2026-12-25T11:59:59Z"), now)
            for i in range(99):
                again.deliver("local", dict(event, eventId=str(i)), now)
            with self.assertRaisesRegex(ValueError, "RateLimited"):
                again.deliver("local", dict(event, eventId="excess"), now)
            again.db.close()

    def test_parallel_events(self):
        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        for spread in (False, True):
            class Scoped(Api):
                def stack(self, route):
                    obj = super().stack(route)
                    obj["metadata"]["name"] = route["name"]
                    return obj

                def create_check(self, body):
                    return dict(body, metadata=dict(body["metadata"], uid=body["metadata"]["name"]))

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"parallel.db"
                routes = {}
                for i in range(100):
                    name = "web-" + str(i if spread else 0)
                    routes["local", "ops", name] = dict(namespace="payments", name=name, uid="one",
                                                       integrationHash="a"*64, destination=name)
                Translator(path, routes, Scoped()).db.close()

                def deliver(i):
                    t = Translator(path, routes, Scoped())
                    name = "web-" + str(i if spread else 0)
                    event = dict(source="ops", version="v1", eventId=str(i), occurredAt=now.isoformat(),
                                 targetKey=name, eventType="configuration.changed")
                    try:
                        return t.deliver("local", event, now)
                    finally:
                        t.db.close()
                with concurrent.futures.ThreadPoolExecutor(12) as pool:
                    receipts = list(pool.map(deliver, range(100)))
                self.assertEqual(len(set(receipts)), 100)
                if not spread:
                    with self.assertRaisesRegex(ValueError, "RateLimited"):
                        deliver(100)

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            sink = LocalSink(Path(tmp)/"audit.db")
            obj = dict(metadata=dict(uid="test", resourceVersion="1"), spec=dict(inputs={"x":"excluded"}))
            seen = []
            for _ in range(2):
                self.assertTrue(export("lab", obj, "Started", sink, lambda *v: seen.append(v), 50))
            rows = sink.db.execute("SELECT body FROM events").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertNotIn("excluded", rows[0][0])
            self.assertEqual(sink.expire(51), 1)
            sink.db.close()
            sink.put = lambda *args: None
            self.assertFalse(export("lab", obj, "HistoryGap", sink, lambda *v: seen.append(v), 51))
            self.assertEqual(len(seen), 2)
