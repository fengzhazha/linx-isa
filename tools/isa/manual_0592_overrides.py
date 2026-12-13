"""Project-level display overrides for the 0.59.2 offline manual.

These overrides are applied by the generator, not by editing build output.
They do not change ASL owners or the machine catalog.
"""

from __future__ import annotations

REMOVED_MNEMONICS = frozenset({
    "SB.PCR", "SH.PCR", "SW.PCR", "SD.PCR",
    "LR.B", "LR.H", "LR.W", "LR.D",
    "SC.B", "SC.H", "SC.W", "SC.D",
    "SB.SUB", "SH.SUB", "SW.SUB", "SD.SUB",
    "DMA", "BWT", "ASSERT", "LSRGET",
    "DC.CVA", "DC.CIVA", "DC.ISW", "DC.CSW", "DC.CISW",
    "TLB.IA", "TLB.IV", "TLB.IAV", "TLB.IALL",
    "XB", "MCOPY.DS", "MCOPY.DL", "DMA.FREE.S", "DMA.FREE.L",
})

DISPLAY_ALU_PREFIXES = ("CMP.", "SETC.", "C.CMP.", "C.SETC.")

EXCLUDED_ARCH_SOURCES = frozenset({
    "docs/zh/isa/register/common/ltar.md",
    "docs/zh/isa/register/common/lgpr.md",
})


def is_removed(mnemonic: str) -> bool:
    return mnemonic in REMOVED_MNEMONICS


def display_key(mnemonic: str, key: str) -> str:
    if mnemonic == "ADDTPC" or any(mnemonic.startswith(p) for p in DISPLAY_ALU_PREFIXES):
        return "ALU"
    return key


def is_hl_store(mnemonic: str) -> bool:
    return mnemonic.startswith(("HL.SB", "HL.SH", "HL.SW", "HL.SD"))


def hl_scope_html(mnemonic: str) -> str:
    if not is_hl_store(mnemonic):
        return ""
    # .U, .UPO and .UPR all select the unscaled byte-literal offset.
    unscaled = ".U" in mnemonic
    text = (
        "作用域说明：.U 变体的地址偏移按字节字面值使用，不按元素宽度缩放。"
        if unscaled
        else "作用域说明：非 .U 变体的地址偏移按元素宽度缩放。"
    )
    return f'<p class="scope-note">{text}</p>'

def is_removed_support(path: str) -> bool:
    stem = path.rsplit('/', 1)[-1].removesuffix('.html')
    return is_removed(stem.rsplit('--', 1)[-1])

