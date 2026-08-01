"""
Official pawn-structure taxonomy (simplifychess.com / your outline).

Only structures listed here are valid classifier targets. Rules live in
chess_structure/structures/*.txt and are summarized in README.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FamilyId = Literal[
    "d4_d5",
    "open_sicilian",
    "benoni",
    "kings_indian",
    "french",
    "miscellaneous",
]

Status = Literal["implemented", "partial", "planned"]


@dataclass(frozen=True)
class StructureSpec:
    number: int
    id: str
    name: str
    family: FamilyId
    family_label: str
    status: Status
    source_file: str = ""
    notes: str = ""


FAMILY_LABELS: dict[FamilyId, str] = {
    "d4_d5": "Family One — d4 and …d5",
    "open_sicilian": "Family Two — Open Sicilian",
    "benoni": "Family Three — Benoni",
    "kings_indian": "Family Four — King's Indian",
    "french": "Family Five — French",
    "miscellaneous": "Miscellaneous",
}

# Official list only — no legacy / interim structures
PLANNED_STRUCTURES: tuple[StructureSpec, ...] = (
    # Family One — d4 …d5
    StructureSpec(1, "isolani", "The Isolani", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "queens_gambit_family_isolani.txt"),
    StructureSpec(2, "hanging_pawns", "Hanging Pawns", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "hanging_pawns.txt"),
    StructureSpec(3, "caro_kann_formation", "Caro-Kann Formation", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "caro_formation.txt"),
    StructureSpec(4, "slav_formation", "Slav Formation", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "slav_formation.txt"),
    StructureSpec(5, "carlsbad", "The Carlsbad Formation", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "orthodox_exchange_carlsbad.txt"),
    StructureSpec(6, "stonewall", "Stonewall", "d4_d5", FAMILY_LABELS["d4_d5"], "implemented", "stonewall_formation.txt"),
    StructureSpec(7, "grunfeld_centre", "Grünfeld Centre", "d4_d5", FAMILY_LABELS["d4_d5"], "planned"),
    # Family Two — Open Sicilian
    StructureSpec(8, "najdorf_type_i", "Najdorf Type I", "open_sicilian", FAMILY_LABELS["open_sicilian"], "implemented", "boleslavsky_hole.txt"),
    StructureSpec(9, "najdorf_type_i_i", "Najdorf Type II", "open_sicilian", FAMILY_LABELS["open_sicilian"], "implemented", "boleslavsky_hole.txt"),
    StructureSpec(10, "hedgehog", "The Hedgehog", "open_sicilian", FAMILY_LABELS["open_sicilian"], "implemented", "maroczy_bind_hedgehog.txt"),
    StructureSpec(11, "maroczy", "The Maroczy", "open_sicilian", FAMILY_LABELS["open_sicilian"], "implemented", "maroczy_bind_hedgehog.txt"),
    # Family Three — Benoni
    StructureSpec(12, "asymmetric_benoni", "Asymmetric Benoni", "benoni", FAMILY_LABELS["benoni"], "planned"),
    StructureSpec(13, "symmetric_benoni", "Symmetric Benoni", "benoni", FAMILY_LABELS["benoni"], "planned"),
    # Family Four — King's Indian
    StructureSpec(14, "kid_type_i", "KID Type I", "kings_indian", FAMILY_LABELS["kings_indian"], "planned"),
    StructureSpec(15, "kid_type_ii", "KID Type II", "kings_indian", FAMILY_LABELS["kings_indian"], "planned"),
    StructureSpec(16, "kid_type_iii", "KID Type III", "kings_indian", FAMILY_LABELS["kings_indian"], "planned"),
    StructureSpec(17, "open_kid", "Open KID", "kings_indian", FAMILY_LABELS["kings_indian"], "implemented", "boleslavsky_wall.txt"),
    StructureSpec(18, "kid_complex", "KID Complex", "kings_indian", FAMILY_LABELS["kings_indian"], "implemented", notes="White c4+d5+e4 vs Black d6+e5"),
    # Family Five — French
    StructureSpec(19, "french_type_i", "French Type I", "french", FAMILY_LABELS["french"], "implemented", notes="White d4+c3+e5 vs Black e6+d5"),
    StructureSpec(20, "french_type_ii", "French Type II", "french", FAMILY_LABELS["french"], "planned"),
    StructureSpec(21, "french_type_iii", "French Type III", "french", FAMILY_LABELS["french"], "planned"),
    # Miscellaneous
    StructureSpec(22, "various_structures", "Various Structures", "miscellaneous", FAMILY_LABELS["miscellaneous"], "planned"),
    StructureSpec(0, "structure_3_3_vs_4_2", "The 3-3 vs. 4-2 Structure", "miscellaneous", FAMILY_LABELS["miscellaneous"], "planned"),
    StructureSpec(0, "panov", "The Panov Structure", "miscellaneous", FAMILY_LABELS["miscellaneous"], "implemented", "panov_formation.txt"),
    StructureSpec(0, "rauzer_formation", "Rauzer Formation", "miscellaneous", FAMILY_LABELS["miscellaneous"], "implemented", "rauzer_formation.txt"),
    StructureSpec(0, "e5_chain", "e5 Chain", "miscellaneous", FAMILY_LABELS["miscellaneous"], "implemented", "e5_chain.txt"),
    StructureSpec(0, "dragon", "The Dragon Formation", "miscellaneous", FAMILY_LABELS["miscellaneous"], "implemented", "dragon.txt"),
    StructureSpec(0, "scheveningen", "The Scheveningen Structure", "miscellaneous", FAMILY_LABELS["miscellaneous"], "implemented", "scheveningen.txt"),
    StructureSpec(0, "benko", "The Benko Structure", "miscellaneous", FAMILY_LABELS["miscellaneous"], "planned"),
    StructureSpec(0, "closed_ruy_lopez", "The Closed Ruy Lopez", "miscellaneous", FAMILY_LABELS["miscellaneous"], "planned"),
    StructureSpec(0, "lopez_formation", "The Lopez Formation", "miscellaneous", FAMILY_LABELS["miscellaneous"], "planned"),
)

OFFICIAL_STRUCTURE_IDS: frozenset[str] = frozenset(s.id for s in PLANNED_STRUCTURES)


def structures_by_family() -> dict[FamilyId, list[StructureSpec]]:
    out: dict[FamilyId, list[StructureSpec]] = {k: [] for k in FAMILY_LABELS}
    for spec in PLANNED_STRUCTURES:
        out[spec.family].append(spec)
    return out


def catalog_summary() -> list[dict]:
    return [
        {
            "number": s.number,
            "id": s.id,
            "name": s.name,
            "family": s.family,
            "family_label": s.family_label,
            "status": s.status,
            "source_file": s.source_file,
            "notes": s.notes,
        }
        for s in PLANNED_STRUCTURES
    ]
