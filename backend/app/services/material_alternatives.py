"""Suggest the nearest alternative for an out-of-stock inventory item.

Material names in this business carry their spec in the name itself
("CTP Plate 770mm", "300gsm Duplex"), so the nearest alternative is the
material of the same *type* whose numeric spec is closest and which actually
has stock on hand — e.g. CTP Plate 770mm -> CTP Plate 800mm.
"""
import math
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory import InventoryItem

# Numbers that carry a spec, with or without a unit suffix: 770mm, 300gsm, 23.
_SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(gsm|mm|cm|inch|in|kg|ltr|l)?\b", re.I)
# Words that say nothing about the material type.
_STOPWORDS = {"the", "of", "for", "and", "grade", "std", "standard", "new"}


def _spec_value(name: str) -> float | None:
    """First numeric spec in the name, if any."""
    m = _SPEC_RE.search(name or "")
    return float(m.group(1)) if m else None


def _type_tokens(name: str) -> set[str]:
    """Words describing the material type, with numeric specs stripped out."""
    without_numbers = _SPEC_RE.sub(" ", (name or "").lower())
    tokens = re.findall(r"[a-z]+", without_numbers)
    return {t for t in tokens if t not in _STOPWORDS and len(t) > 1}


def _overlap(a: set[str], b: set[str]) -> float:
    """Jaccard similarity of two token sets."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class Alternative:
    material: InventoryItem
    similarity: float
    spec_distance: float | None
    covers_requirement: bool
    reason: str

    def as_dict(self) -> dict:
        m = self.material
        return {
            "material_id": m.id,
            "name": m.name,
            "unit": m.unit,
            "available_stock": float(m.current_stock or 0),
            "similarity": round(self.similarity, 3),
            "spec_distance": self.spec_distance,
            "covers_requirement": self.covers_requirement,
            "reason": self.reason,
        }


def _reason(target_name: str, cand: InventoryItem,
            spec_distance: float | None, covers: bool) -> str:
    stock = f"{float(cand.current_stock or 0):g} {cand.unit or ''}".strip()
    if spec_distance is not None and spec_distance > 0:
        t_spec, c_spec = _spec_value(target_name), _spec_value(cand.name)
        bits = f"Closest spec to {target_name} ({t_spec:g} → {c_spec:g})"
    elif spec_distance == 0:
        bits = f"Same spec as {target_name}"
    else:
        bits = f"Same material type as {target_name}"
    return f"{bits}. {stock} in stock" + ("" if covers else " — still short of the requirement")


async def find_alternatives(
    db: AsyncSession,
    target_name: str,
    required_quantity: float = 0,
    exclude_material_id: int | None = None,
    limit: int = 5,
) -> list[dict]:
    """Rank in-stock materials by how well they substitute for `target_name`.

    Ordering: options that fully cover the requirement first, then by material
    type similarity, then by closeness of the numeric spec, then by stock held.
    """
    target_tokens = _type_tokens(target_name)
    target_spec = _spec_value(target_name)

    rows = (await db.execute(select(InventoryItem))).scalars().all()

    scored: list[Alternative] = []
    for cand in rows:
        if exclude_material_id is not None and cand.id == exclude_material_id:
            continue
        stock = float(cand.current_stock or 0)
        if stock <= 0:
            continue  # an alternative with no stock is no alternative

        similarity = _overlap(target_tokens, _type_tokens(cand.name))
        if similarity <= 0:
            continue  # unrelated material — never suggest it

        cand_spec = _spec_value(cand.name)
        spec_distance = (
            abs(target_spec - cand_spec)
            if target_spec is not None and cand_spec is not None
            else None
        )
        covers = stock >= float(required_quantity or 0)
        scored.append(Alternative(
            material=cand,
            similarity=similarity,
            spec_distance=spec_distance,
            covers_requirement=covers,
            reason=_reason(target_name, cand, spec_distance, covers),
        ))

    scored.sort(key=lambda a: (
        0 if a.covers_requirement else 1,
        -a.similarity,
        a.spec_distance if a.spec_distance is not None else math.inf,
        -float(a.material.current_stock or 0),
    ))
    return [a.as_dict() for a in scored[:limit]]
