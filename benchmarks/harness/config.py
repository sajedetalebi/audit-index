from dataclasses import dataclass, field

from pathlib import Path


@dataclass
class VariantSpec:
    variant: str
    skill: str  # "cloudflare" | "bughunter"
    profile: str  # "" for bughunter (no skill profile)
    budget: int  # agent-invocation cap
    extra_parts: list[str] = field(default_factory=list)  # "repomap" | "adapter"
    db_path: Path | None = None
    model: str = ""  # empty = the platform's configured default model


VARIANT_SPECS = {
    "A": VariantSpec("A", "cloudflare", "standard", 10, []),
    "B": VariantSpec("B", "cloudflare", "quick", 6, []),
    "C": VariantSpec("C", "cloudflare", "standard", 10, ["repomap"]),
    "D": VariantSpec("D", "cloudflare", "standard", 10, ["adapter"]),
    "BH": VariantSpec("BH", "bughunter", "", 20, []),
}
