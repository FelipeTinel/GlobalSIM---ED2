import json
import random
from itertools import combinations
from pathlib import Path


def load_available_countries(project_root: Path) -> list[str]:
    countries_path = project_root / "app" / "data" / "countries.json"
    if countries_path.exists():
        try:
            with open(countries_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                codes = [
                    item["code"].strip().upper()
                    for item in data
                    if "code" in item and item["code"].strip()
                ]
                if codes:
                    return list(dict.fromkeys(codes))
        except Exception:
            pass
    return ["BR", "US", "ES", "PT", "IT", "CA", "JP", "KR", "CR"]


def generate_connections(total: int = 12, output_path: Path = None):
    project_root = Path(__file__).resolve().parent.parent
    if output_path is None:
        output_path = project_root / "app" / "data" / "connections.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    available_countries = load_available_countries(project_root)

    all_pairs = list(combinations(available_countries, 2))
    target_total = min(total, len(all_pairs))
    selected_pairs = random.sample(all_pairs, target_total)

    records = []
    for conn_id, (source, target) in enumerate(selected_pairs, start=1):
        records.append({
            "id": conn_id,
            "source": source,
            "target": target,
            "latency": round(random.uniform(25.0, 280.0), 1),
        })

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=4, ensure_ascii=False)

    print(f"Success! {len(records)} connections generated in: {output_path}")


if __name__ == "__main__":
    generate_connections()
