#!/usr/bin/env python3
"""Static schema bounds and install parity for the additive run-request API.

CEL, immutability and RBAC are exercised by TestEnvtestRunRequestSchemaAndRBAC,
not by JSON Schema's treatment of Kubernetes extensions.
"""
from pathlib import Path
import unittest
import yaml
from jsonschema import Draft7Validator, ValidationError

ROOT = Path(__file__).resolve().parents[2]

class RunRequestContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text=(ROOT/'config/crd/run-request.yaml').read_text()
        cls.document=yaml.safe_load(text)
        cls.version=next(v for v in cls.document['spec']['versions'] if v['name']=='v1beta1' and v['storage'] and v['served'])
        cls.schema=cls.version['schema']['openAPIV3Schema']
        Draft7Validator.check_schema(cls.schema)
        cls.validator=Draft7Validator(cls.schema)

    def test_schema_and_install_contract(self):
        self.assertEqual(self.document['spec']['scope'],'Namespaced')
        self.assertEqual(self.version['subresources'],{'status':{}})
        self.assertEqual((ROOT/'config/crd/run-request.yaml').read_bytes(),(ROOT/'charts/iacstack-controller/crds/run-request.yaml').read_bytes())
        self.assertIn('crd/run-request.yaml',(ROOT/'config/kustomization.yaml').read_text())
        spec=self.schema['properties']['spec']
        self.assertIn({'rule':'self == oldSelf','message':'A submitted run request cannot be changed; create a different request.'},spec['x-kubernetes-validations'])
        self.assertEqual(spec['properties']['runtimeOverrides']['maxProperties'],32)
        self.assertEqual(spec['properties']['runtimeOverrides']['additionalProperties']['maxLength'],256)

    def test_basic_types_and_required_preconditions(self):
        self.validator.validate({'spec':{'stackRef':{'name':'agent','uid':'uid','generation':1}}})
        for invalid in [
            {'stackRef':{'name':'agent','uid':'uid'}},
            {'stackRef':{'name':'agent','uid':'uid','generation':0}},
            {'stackRef':{'name':'agent','uid':'uid','generation':1},'runtimeOverrides':[True]},
            {'stackRef':{'name':'agent','uid':'uid','generation':1},'runtimeOverrides':{'operation':'x'*257}},
        ]:
            with self.subTest(invalid=invalid),self.assertRaises(ValidationError):self.validator.validate({'spec':invalid})

if __name__=='__main__':unittest.main()
