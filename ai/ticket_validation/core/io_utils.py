import csv
import json
import sys
from pathlib import Path

from ..schemas import TaxonomyEntry

ROOT = Path(__file__).resolve().parents[2]
TAXONOMY_CSV = ROOT / "ai" / "kb" / "seed_ticket_taxonomy.csv"


def setup() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / "backend" / ".env")


def load_taxonomy(path: Path = TAXONOMY_CSV) -> list[TaxonomyEntry]:
    """Ids follow the CSV row order, the same convention the SOP agent uses."""
    with open(path, encoding="utf-8-sig") as f:
        return [TaxonomyEntry(subcategory_id=int(row.get("subcategory_id") or i),
                              category=row["category_name"].strip(),
                              subcategory=row["subcategory_name"].strip())
                for i, row in enumerate(csv.DictReader(f), start=1)]


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
