import json
from pathlib import Path


REQUIRED_PRODUCTION_FIELDS = ["title", "director", "first_ad", "producer", "start_date"]
REQUIRED_SCENE_FIELDS = ["num", "int_ext", "location", "dn", "description", "pages", "cast_ids"]
REQUIRED_CAST_FIELDS = ["id", "name", "character", "makeup_mins"]
REQUIRED_CREW_FIELDS = ["name", "department", "role"]
REQUIRED_LOCATION_FIELDS = ["name", "address"]


def _load_json(path: Path) -> list | dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _validate_entries(entries: list, required: list[str], file_name: str):
    for i, entry in enumerate(entries):
        for field in required:
            if field not in entry:
                raise ValueError(f"{file_name}[{i}] is missing required field '{field}'")


def load_project(project_dir: Path) -> dict:
    """Load and validate all 5 data files from a project folder."""
    data_dir = project_dir / "data"

    production = _load_json(data_dir / "production.json")
    scenes = _load_json(data_dir / "scenes.json")
    cast = _load_json(data_dir / "cast.json")
    crew = _load_json(data_dir / "crew.json")
    locations = _load_json(data_dir / "locations.json")

    for field in REQUIRED_PRODUCTION_FIELDS:
        if field not in production:
            raise ValueError(f"production.json is missing required field '{field}'")

    _validate_entries(scenes, REQUIRED_SCENE_FIELDS, "scenes.json")
    _validate_entries(cast, REQUIRED_CAST_FIELDS, "cast.json")
    _validate_entries(crew, REQUIRED_CREW_FIELDS, "crew.json")
    _validate_entries(locations, REQUIRED_LOCATION_FIELDS, "locations.json")

    cast_index = {c["id"]: c for c in cast}
    location_index = {loc["name"]: loc for loc in locations}

    return {
        "production": production,
        "scenes": scenes,
        "cast": cast,
        "crew": crew,
        "locations": locations,
        "cast_index": cast_index,
        "location_index": location_index,
    }


def save_schedule(project_dir: Path, schedule: dict):
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "full_schedule.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(schedule, f, indent=2, ensure_ascii=False)


def load_schedule(project_dir: Path) -> dict | None:
    path = project_dir / "output" / "full_schedule.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)
