#!/usr/bin/env python3

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/isa"))

from build_linxisa_v0592_catalog import (
    B_HINT_FORM_ID,
    REMOVED_0592,
    SCALAR_AMO_AND,
    build,
)
from build_linxisa_v0592_release_prep import build as build_release


class LinxISAV0592CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((ROOT / "isa/v0.59/linxisa-v0.59.json").read_text())
        cls.new = build()

    def test_exact_status_inventory(self):
        states = {"obsolete": [], "retained": [], "reserved-unimplemented": []}
        for row in self.new["instructions"]:
            status = row.get("architecture_status")
            if status:
                states[status["state"]].append(row)
        self.assertEqual(
            {key: len(value) for key, value in states.items()},
            {"obsolete": 193, "retained": 19, "reserved-unimplemented": 4},
        )
        self.assertEqual(
            sum(row["mnemonic"].startswith("V.") for row in states["obsolete"]), 184
        )
        self.assertEqual(
            {row["mnemonic"] for row in states["reserved-unimplemented"]},
            {"DMA.FREE.L", "DMA.FREE.S", "MCOPY.DL", "MCOPY.DS"},
        )

    def test_only_expected_release_delta(self):
        old = {row["id"]: row for row in self.old["instructions"]}
        new = {row["id"]: row for row in self.new["instructions"]}
        removed = set(old) - set(new)
        added = set(new) - set(old)
        expected_removed = {
            identity
            for identity, row in old.items()
            if row["mnemonic"] in REMOVED_0592 | SCALAR_AMO_AND
        }
        expected_added = {
            identity
            for identity, row in new.items()
            if row["mnemonic"].endswith(".CLR")
        } | {B_HINT_FORM_ID}
        self.assertEqual(removed, expected_removed)
        self.assertEqual(added, expected_added)

        for identity in old.keys() & new.keys():
            actual = dict(new[identity])
            actual.pop("architecture_status", None)
            self.assertEqual(actual, old[identity], identity)

        for identity in added:
            row = new[identity]
            if not row["mnemonic"].endswith(".CLR"):
                continue
            prior = old[identity.replace("_clr_", "_and_")]
            self.assertEqual(row["encoding"], prior["encoding"])
            self.assertEqual(row["encoding_kind"], prior["encoding_kind"])
            self.assertEqual(
                row["mnemonic"], prior["mnemonic"].replace(".AND", ".CLR")
            )

        hint = new[B_HINT_FORM_ID]
        self.assertEqual(hint["asm"], "B.HINT BR.LIKELY <simm16>")
        self.assertEqual(hint["encoding"]["parts"][0]["mask"], "0x00007fff")
        self.assertEqual(hint["encoding"]["parts"][0]["match"], "0x00002033")

        expected_fields = copy.deepcopy(self.old["field_definitions"])
        expected_fields["fields"]["LSR_ID"]["documented_only"] = True
        expected_fields["fields"]["simm"]["widths"] = [12, 17, 25, 29]
        expected_fields["fields"]["simm16"] = {
            "namespace": "immediate",
            "scale": 1,
            "signed": True,
            "widths": [16],
        }
        self.assertEqual(self.new["field_definitions"], expected_fields)
        self.assertEqual(self.new["registers"], self.old["registers"])
        self.assertEqual(self.new["state"], self.old["state"])

    def test_release_metadata_binds_catalog_lock_and_decision(self):
        meta, manifest = build_release()
        self.assertEqual(meta["version"], "0.59.2")
        self.assertEqual(manifest["version"], "0.59.2")
        self.assertEqual(manifest["identity"]["release"], "0.59.1")
        self.assertEqual(manifest["cardinality"]["linx_only_obsolete_forms"], 193)
        self.assertTrue(manifest["policy"]["obsolete_encodings_remain_reserved"])
        self.assertTrue(manifest["qualification"]["release_qualified"])
        self.assertTrue(manifest["qualification"]["sail_package_qualified"])
        self.assertFalse(manifest["qualification"]["linux_qualified"])
        self.assertEqual(
            manifest["authoritative_sources"]["tile_operations"]["count"], 119
        )
        self.assertEqual(
            manifest["authoritative_sources"]["system_registers"]["count"], 103
        )
        self.assertEqual(
            manifest["release_activation"]["sail_exporter"],
            "tools/isa/export_linxisa_v0592_sail.py",
        )


if __name__ == "__main__":
    unittest.main()
