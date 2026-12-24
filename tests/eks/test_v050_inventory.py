"""Owned inventory never treats unavailable/missing data as healthy absence."""
import unittest
from v050.inventory import QUERIES, capture, exact_ids, owned_vpc, remaining

class Inventory(unittest.TestCase):
    def snapshot(self):
        return {"vpcId":"vpc-01234", **{name:[] for name in QUERIES}}

    def test_queries_are_all_bounded_to_the_exact_recorded_vpc(self):
        calls = []
        def aws(operation, *args):
            calls.append((operation, args))
            key = next(row[1] for row in QUERIES.values() if row[0] == operation)
            return {key:[]}
        data = capture("vpc-01234", aws)
        self.assertEqual(len(calls), 8)
        self.assertTrue(all("Values=vpc-01234" in call[1][-1] for call in calls))
        self.assertEqual(remaining(data)[1], False)
        with self.assertRaises(ValueError): capture("vpc-01234", lambda *args: {})
        with self.assertRaises(ValueError): owned_vpc({"StackResourceSummaries":[]})

    def test_live_or_unknown_compute_and_network_block_success(self):
        data = self.snapshot()
        data["instances"] = [{"Instances":[{"State":{"Name":"running"}}]}]
        self.assertTrue(remaining(data)[1])
        data["instances"] = [{"Instances":[{}]}]
        self.assertTrue(remaining(data)[1])
        data["instances"] = [{"Instances":[{"State":{"Name":"terminated"}}]}]
        counts, blocked = remaining(data)
        self.assertFalse(blocked)
        self.assertEqual(counts["terminatedInstancesObserved"], 1)
        data["securityGroups"] = [{"GroupId":"sg-01234"}]
        self.assertTrue(remaining(data)[1])

    def test_node_volumes_and_detached_gateways_keep_exact_id_checks(self):
        data = self.snapshot()
        data["instances"] = [{"Instances":[{"BlockDeviceMappings":[{"Ebs":{"VolumeId":"vol-01234"}}]}]}]
        data["gateways"] = [{"InternetGatewayId":"igw-01234"}]
        self.assertEqual(exact_ids(data), {"volumes":["vol-01234"],"gateways":["igw-01234"]})
        data["gateways"] = [{"InternetGatewayId":"other"}]
        with self.assertRaises(ValueError): exact_ids(data)

if __name__ == "__main__": unittest.main()
