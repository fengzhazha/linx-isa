#!/usr/bin/env python3
"""Build the LinxISA 0.59.2 catalog from the signed 0.59.1 catalog."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from build_linxisa_v0591_candidate import compile_encoding, raw_parts


ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "isa/v0.59/linxisa-v0.59.json"
COMMAND_FORMS = ROOT / "isa/v0.59/state/pto_command_forms.json"
RESERVATIONS = ROOT / "isa/v0.59/state/extension_encoding_reservations.json"
OUTPUT = ROOT / "isa/v0.59.2/linxisa-v0.59.2.json"
BASELINE_SHA256 = "490defb827d2aecd5c63fe231467d2a3416e5ce0361b65a65f507d9fab08079c"

OBSOLETE_BLOCKS = {
    "BSTART.MPAR",
    "BSTART.MSEQ",
    "C.BSTART.MPAR",
    "C.BSTART.MSEQ",
    "BSTART.VPAR",
    "BSTART.VSEQ",
    "C.BSTART.VPAR",
    "C.BSTART.VSEQ",
    "B.TEXT",
}
ENCODING_ONLY = {"DMA.FREE.L", "DMA.FREE.S", "MCOPY.DL", "MCOPY.DS"}

SCALAR_AMO_AND = {"LD.AND", "LW.AND", "SD.AND", "SW.AND"}

REMOVED_0592 = {
    "LR.B", "LR.H", "LR.W", "LR.D",
    "SC.B", "SC.H", "SC.W", "SC.D",
    "SB.PCR", "SH.PCR", "SW.PCR", "SD.PCR",
    "SB.SUB", "SH.SUB", "SW.SUB", "SD.SUB",
    "DMA", "BWT", "ASSERT", "LSRGET",
    "DC.CVA", "DC.CIVA", "DC.ISW", "DC.CSW", "DC.CISW",
    "TLB.IA", "TLB.IV", "TLB.IAV", "TLB.IALL",
}

B_HINT_FORM_ID = "b_hint_32_br_likely"


def _redefine_scalar_amo_clear(item: dict[str, Any]) -> bool:
    """Rename the scalar AMO AND families to CLR and invert the operand."""
    mnemonic = str(item["mnemonic"])
    if mnemonic not in SCALAR_AMO_AND:
        return False
    clear = mnemonic[: -len(".AND")] + ".CLR"
    item["mnemonic"] = clear
    item["asm"] = re.sub(r"\.and\b", ".clr", str(item["asm"]))
    for key in ("id", "pto_source_form_id", "pto_base_form_id"):
        value = item.get(key)
        if isinstance(value, str):
            item[key] = value.replace("_and_", "_clr_")
    note = str(item.get("note", "")).replace(mnemonic, clear)
    note = note.replace("bitwise AND with SrcR", "bitwise clear of SrcR")
    note = note.replace("bitwise AND", "bitwise clear")
    item["note"] = note
    return True


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON document must be an object: {path}")
    return value


def render(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _encoded_part_matches_reservation(
    part: dict[str, Any], reserved: dict[str, Any]
) -> bool:
    mask = int(reserved["mask"], 16)
    return (
        int(part["width_bits"]) == int(reserved["width_bits"])
        and int(part["mask"], 16) & mask == mask
        and int(part["match"], 16) & mask == int(reserved["match"], 16)
    )


def _status(mnemonic: str) -> tuple[str, str]:
    if mnemonic.startswith("V.") or mnemonic in OBSOLETE_BLOCKS:
        return "obsolete", "reserved-in-pto"
    if mnemonic in ENCODING_ONLY:
        return "reserved-unimplemented", "reserved-in-pto"
    return "retained", "reserved-in-pto"


def build() -> dict[str, Any]:
    if hashlib.sha256(BASELINE.read_bytes()).hexdigest() != BASELINE_SHA256:
        raise ValueError("0.59.1 baseline differs from the signed release catalog")
    document = copy.deepcopy(load(BASELINE))
    if document.get("version") != "0.59.1" or document.get("instruction_count") != 1499:
        raise ValueError("0.59.2 requires the published 0.59.1 catalog baseline")

    document["instructions"] = [
        item
        for item in document["instructions"]
        if item.get("mnemonic") not in REMOVED_0592
    ]

    reservations = load(RESERVATIONS)["reservations"]
    counts = {"obsolete": 0, "retained": 0, "reserved-unimplemented": 0}
    reservation_names: set[str] = set()
    for item in document["instructions"]:
        if item.get("pto_source_form_id"):
            continue
        state, ownership = _status(str(item["mnemonic"]))
        item["architecture_status"] = {
            "state": state,
            "encoding_ownership": ownership,
        }
        if state == "obsolete":
            item["architecture_status"]["since"] = "0.59.2"
            item["architecture_status"]["replacement"] = None
        elif state == "reserved-unimplemented":
            item["architecture_status"]["execution"] = (
                "reject-before-operand-read-or-architectural-effect"
            )
        counts[state] += 1

        encoded_parts = item["encoding"]["parts"]
        matches = [
            reservation
            for reservation in reservations
            if reservation.get("status") == "reserved-in-pto"
            and len(encoded_parts) == len(reservation["encoding"])
            and all(
                _encoded_part_matches_reservation(actual, expected)
                for actual, expected in zip(
                    encoded_parts, reservation["encoding"], strict=True
                )
            )
        ]
        if len(matches) != 1:
            raise ValueError(
                f"{item['id']}: expected one PTO reservation, found {len(matches)}"
            )
        reservation_name = matches[0]["mnemonic"]
        reservation_names.add(reservation_name)

    if counts != {
        "obsolete": 193,
        "retained": 19,
        "reserved-unimplemented": 4,
    }:
        raise ValueError(f"unexpected Linx-only status counts: {counts}")
    obsolete_reservations = {
        "V.*",
        *OBSOLETE_BLOCKS,
    }
    if (
        not obsolete_reservations <= reservation_names
        or len(obsolete_reservations) != 10
    ):
        raise ValueError("193 obsolete forms are not covered by ten PTO reservations")

    renamed = 0
    for item in document["instructions"]:
        renamed += _redefine_scalar_amo_clear(item)
    if renamed != 16:
        raise ValueError(f"expected 16 scalar AMO AND forms, found {renamed}")

    command = load(COMMAND_FORMS)
    hint_form = next(
        form for form in command["forms"] if form["form_id"] == B_HINT_FORM_ID
    )
    hint_prior = next(
        item
        for item in document["instructions"]
        if item.get("mnemonic") == "B.HINT"
        and str(item.get("asm", "")).startswith("B.HINT {BR.")
    )
    hint_parts = compile_encoding(hint_form)
    hint = copy.deepcopy(hint_prior)
    hint.update(
        {
            "id": hint_form["form_id"],
            "uid": hashlib.sha1(hint_form["form_id"].encode("utf-8")).hexdigest()[:12],
            "mnemonic": hint_form["mnemonic"],
            "asm": hint_form["asm"],
            "length_bits": int(hint_form["length_bits"]),
            "encoding_kind": hint_form["encoding_kind"],
            "parts": raw_parts(hint_parts, hint_form["form_id"]),
            "encoding": {
                "length_bits": int(hint_form["length_bits"]),
                "parts": hint_parts,
            },
            "pto_source_form_id": hint_form["form_id"],
            "pto_source_constraints": copy.deepcopy(
                hint_form.get("constraints", [])
            ),
            "source": {
                "file": "state/pto_command_forms.json",
                "form_id": hint_form["form_id"],
            },
            "note": hint_form.get("semantic_summary", hint_prior["note"]),
        }
    )
    hint_index = max(
        index
        for index, item in enumerate(document["instructions"])
        if item.get("mnemonic") == "B.HINT"
    )
    document["instructions"].insert(hint_index + 1, hint)
    document["field_definitions"]["fields"].setdefault(
        "simm16",
        {
            "namespace": "immediate",
            "scale": 1,
            "signed": True,
            "widths": [16],
        },
    )
    fields = document["field_definitions"]["fields"]
    fields.setdefault("LSR_ID", {})["documented_only"] = True
    fields["simm"]["widths"] = [12, 17, 25, 29]

    instructions = document["instructions"]
    form_counts = {
        "instructions": len(instructions),
        "common_forms": sum(
            1
            for item in instructions
            if item.get("pto_source_form_id")
            and item.get("encoding_kind") != "SCOPED64"
        ),
        "scoped_forms": sum(
            1 for item in instructions if item.get("encoding_kind") == "SCOPED64"
        ),
        "linx_only_forms": sum(
            1
            for item in instructions
            if not item.get("pto_source_form_id")
            and item.get("encoding_kind") != "SCOPED64"
        ),
    }
    document["instruction_count"] = form_counts["instructions"]

    document["version"] = "0.59.2"
    document["release_status"] = {
        **document["release_status"],
        "state": "published-specification-catalog",
        "source_catalog": "isa/v0.59/linxisa-v0.59.json",
        "source_version": "0.59.1",
        "architecture_status_schema": "linxisa.instruction-status.v1",
        "linx_only_status_counts": counts,
        "form_counts": form_counts,
        "obsolete_encoding_reservations": sorted(obsolete_reservations),
        "decision": "docs/architecture/linx-two-level-block-obsolescence.md",
        "scalar_amo_and_to_clr": {
            "since": "0.59.2",
            "forms": sorted(SCALAR_AMO_AND),
            "operation": "old_value AND NOT(operand)",
        },
        "removed_forms_0592": sorted(REMOVED_0592),
        "b_hint_br_likely_form_id": B_HINT_FORM_ID,
    }
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = render(build())
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != expected:
            raise SystemExit(f"stale LinxISA 0.59.2 catalog: {OUTPUT}")
        print(f"LinxISA 0.59.2 catalog is current: {OUTPUT}")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(expected, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
