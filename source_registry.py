"""Unified source identities; extensions cannot block required core channels."""
import json
from pathlib import Path
from observatory import registry as extension_registry
ROOT=Path(__file__).resolve().parent

def sources():
    core=json.loads((ROOT/"sources.json").read_text())
    combined=[dict(s,tier="CORE") for s in core]+[
        dict(s,hosts=[s["host"]],tier="EXTENSION") for s in extension_registry()]
    result={s["name"]:s for s in combined}
    if len(result)!=len(combined):raise ValueError("duplicate publisher identity")
    return result
