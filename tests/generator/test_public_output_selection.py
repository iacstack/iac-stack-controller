import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"examples/orchestration/v1/workflow"))
import runner

class PublicOutputSelection(unittest.TestCase):
    def test_cli_is_selection_boundary(self):
        raw = b'{"public":{"sensitive":false,"value":3},"private":{"sensitive":true,"value":"synthetic"}}'
        def iac(*args):
            self.assertEqual(args,("output","-json"))
            return raw,0
        with patch.object(runner,"call") as call:
            runner.cli_output_result({"outputs":["public"],"operation":"apply"},iac,"--outcome","Verified")
            call.assert_called_once_with("iacstack","execution","result","--outcome","Verified","--collect-outputs",payload=raw)

    def test_no_opt_in_or_individual(self):
        def never(*args):
            raise AssertionError("unexpected provider collection")
        with patch.object(runner,"cli") as cli:
            runner.cli_output_result({"operation":"apply"},never,"--outcome","Verified")
            runner.cli_output_result({"operation":"apply","outputs":["public"],"runRequest":{"name":"example"}},never,"--outcome","Verified")
            self.assertEqual(cli.call_count,2)

if __name__ == "__main__":
    unittest.main()
