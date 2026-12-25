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

class WorkerTests(unittest.TestCase):
    def test_eventbridge_and_gap(self):
        from events.worker import Worker
        from datetime import timedelta

        class Delivery(Api):
            def stack(self, route):
                s = super().stack(route)
                s["metadata"]["labels"] = {"iacstack.io/environment":"lab"}
                return s

            def get_check(self, route, name):
                raise FileNotFoundError()

        now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
        route = dict(namespace="payments", name="web", uid="one", integrationHash="a"*64,
                     destination="payments-lab-web", environment="lab", busAccount="lab", region="local")
        routes = {("bus", "ops", "web"): route}
        raw = {"source":"ops","version":"0","id":"evt","account":"lab","region":"local",
               "detail-type":"configuration.changed","time":now.isoformat(),
               "detail":{"version":"v1","targetKey":"web","extra":"ignored"}}
        with tempfile.TemporaryDirectory() as tmp:
            api = Delivery()
            db = Path(tmp)/"events.db"
            worker = Worker(db,routes,api,"lab")
            with self.assertRaises(PermissionError):
                worker.receive("bus",dict(raw,region="other"),now)
            key = worker.receive("bus",raw,now)
            self.assertEqual(worker.pump(now)[key],"UnknownDelivery")
            worker.db.close()
            worker = Worker(db,routes,api,"lab")
            for offset in (1,3,7):
                worker.pump(now+timedelta(seconds=offset))
            self.assertEqual(api.count,1)
            self.assertEqual(worker.db.execute("SELECT reason FROM dead").fetchone()[0],"UnknownDelivery")
            self.assertEqual(worker.db.execute("SELECT count(*) FROM inbox").fetchone()[0],0)
            self.assertNotIn("ignored",str(api.last))
            worker.db.close()

    def test_outbox_restart_and_expiry(self):
        from evidence.journal import Outbox
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"outbox.db"
            sink = LocalSink(Path(tmp)/"sink.db")
            real = sink.put
            def lose(item, now):
                real(item,now)
                raise TimeoutError()
            sink.put = lose
            queue = Outbox(db)
            event = dict(transition="Started",resource={"metadata":{"uid":"r","resourceVersion":"v1"}})
            self.assertFalse(queue.follow("lab",lambda v:[event],sink,lambda:10))
            self.assertIsNone(queue.resume("lab"))
            queue.db.close()
            queue = Outbox(db)
            sink.put = real
            def events(version):
                self.assertEqual(version,"v1")
                yield {"expired":True,"relistVersion":"v5"}
            self.assertTrue(queue.follow("lab",events,sink,lambda:15))
            self.assertEqual(queue.resume("lab"),"v5")
            self.assertEqual(sink.db.execute("SELECT count(*) FROM events").fetchone()[0],2)
            queue.db.close()
            sink.db.close()


class Correlation(unittest.TestCase):
    def test_chain(self):
        from evidence.journal import Outbox
        with tempfile.TemporaryDirectory() as root:
            db=Outbox(Path(root)/"outbox.db")
            sink=LocalSink(Path(root)/"history.db")
            run=dict(workflowUID="run-a", grant=dict(id="grant-a"), approval=dict(planID="plan-a"),
                     acceptedApproval=dict(recordUID="approval-a"),runRequest=dict(uid="request-a"))
            status=dict(execution=run, claim=dict(uid="claim-a",workflowUID="run-a"),
                        outputEvidence=dict(workflowUID="run-a",sha256="a"*64))
            item=dict(metadata=dict(uid="stack-a",resourceVersion="1"),status=status)
            links=dict(pullRequest="private-pr",businessDecision="private-review",
                       actorRef="private-actor",postcondition="private-check")
            db.accept("lab",item,"Verified",1,links)
            item["metadata"]["resourceVersion"]="2"
            run["workflowUID"]="run-b"
            db.accept("lab",item,"Started",2)
            self.assertTrue(db.flush("lab",sink))
            first,second=list(sink.history("stack-a"))
            self.assertEqual(len(first[1]["refs"]),12)
            self.assertNotIn("private-",str(first))
            self.assertNotIn("proof",second[1]["refs"])
            self.assertNotIn("claim",second[1]["refs"])
            self.assertEqual(list(sink.history("other")),[])
            db.db.close()
            sink.db.close()
