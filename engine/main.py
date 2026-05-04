"""
Film Call Sheet Automation
Usage: python main.py --help
"""
import json
import os
import shutil
import re
from pathlib import Path
from datetime import datetime

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt
from dotenv import load_dotenv

ROOT_DIR  = Path(__file__).parent.parent   # Callshit/
FILMS_DIR = ROOT_DIR / "films"             # Callshit/films/
FILMS_DIR.mkdir(exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

import sys
sys.path.insert(0, str(Path(__file__).parent))
import data_loader
import scheduler
import pdf_generator

app = typer.Typer(help="Film Call Sheet Automation — AI-powered scheduling & PDF generation")
console = Console()

ROOT = FILMS_DIR


# ── Helpers ──────────────────────────────────────────────────────────────────

def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_")


def _resolve_project(name: str) -> Path:
    p = ROOT / name
    if not p.exists():
        console.print(f"[red]Project not found:[/red] {name}")
        console.print("Run [bold]python main.py list[/bold] to see available projects.")
        raise typer.Exit(1)
    return p


def _project_status(project_dir: Path) -> str:
    has_schedule = (project_dir / "output" / "full_schedule.json").exists()
    pdfs = list((project_dir / "output").glob("*.pdf")) if (project_dir / "output").exists() else []
    if pdfs:
        return f"[green]{len(pdfs)} PDF(s) generated[/green]"
    if has_schedule:
        return "[yellow]Scheduled — no PDFs yet[/yellow]"
    return "[dim]Not scheduled[/dim]"


def _all_projects() -> list[Path]:
    return sorted(
        p for p in ROOT.iterdir()
        if p.is_dir() and not p.name.startswith("_") and not p.name.startswith(".")
        and (p / "data").exists()
    )


# ── Commands ─────────────────────────────────────────────────────────────────

@app.command()
def new(
    title: str = typer.Argument(..., help="Movie title, e.g. 'My Film'"),
    date: str = typer.Option(..., "--date", help="First shooting day, YYYY-MM-DD"),
):
    """Create a new film project folder with blank data templates."""
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        console.print("[red]Date must be in YYYY-MM-DD format.[/red]")
        raise typer.Exit(1)

    folder_name = f"{_slugify(title)}_{date}"
    project_dir = ROOT / folder_name

    if project_dir.exists():
        console.print(f"[yellow]Project already exists:[/yellow] {folder_name}")
        raise typer.Exit(1)

    (project_dir / "data").mkdir(parents=True)
    (project_dir / "output").mkdir()

    # Write blank templates
    blanks = {
        "production.json": {
            "title": title,
            "company": "",
            "director": "",
            "first_ad": "",
            "producer": "",
            "coordinator": "",
            "hospital": "",
            "start_date": date,
        },
        "scenes.json": [
            {
                "num": "1",
                "int_ext": "INT",
                "location": "location_name",
                "dn": "D",
                "description": "Scene description",
                "pages": 1.0,
                "cast_ids": ["actor_id"],
                "special": "",
            }
        ],
        "cast.json": [
            {
                "id": "actor_id",
                "name": "Full Name",
                "character": "Character Name",
                "makeup_mins": 30,
                "phone": "",
                "unavailable": [],
            }
        ],
        "crew.json": [
            {
                "name": "Full Name",
                "department": "Camera",
                "role": "Director of Photography",
                "call_offset_mins": 0,
                "phone": "",
            }
        ],
        "locations.json": [
            {
                "name": "location_name",
                "address": "Full street address",
                "parking": "Parking info",
                "basecamp": "Basecamp info",
                "notes": "",
            }
        ],
    }

    for filename, content in blanks.items():
        path = project_dir / "data" / filename
        with open(path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2, ensure_ascii=False)

    # Write BRIEF.md template
    brief_content = f"""# Scheduling Brief — {title}
### Fill this in and give it to Claude along with SCHEDULING_RULES.md and your 5 data files.

---

## Production
- **Film title:** {title}
- **First shoot date:** {date}
- **Total shoot days:** (how many days?)
- **General crew call time:** 08:00
- **Location:** (address of main shooting location)

---

## Hard Constraints (things Claude MUST respect)

### Actor Availability
- (Actor name): NOT available on (date/day)
- (Actor name): must be released by (time) on (date)

### Location Access
- (Location name): only accessible on (days/dates)
- (Location name): access only in (morning / afternoon / full day)

### Equipment Rental Windows
- (Equipment, e.g. crane): available days (X through Y) only
- (Equipment): must be returned by (date)

### Other Hard Constraints
- (anything else that is fixed and cannot change)

---

## Director's Priorities (soft preferences)

- (e.g. "Director wants all flashback scenes on the same day")
- (e.g. "Prefer not to shoot dialogue scenes after 18:00")
- (e.g. "Scene X must be the last shot of the project")

---

## Budget / Efficiency Notes

- (e.g. "Minimize overtime — wrap by 18:00 each day if possible")
- (e.g. "Minimize days at location X — it is expensive")
- (e.g. "Scene 4 is a ghost shot — only shoot if ahead of schedule")

---

## Crew Meeting Points & Transport

### Group 1 — Key Crew
- **Call time:** 08:00
- **Meeting point:** EICAR – 1 All. Alain Leprest, 94200 Ivry-sur-Seine, France
- **Purpose:** Equipment pickup, then drive to shooting location
- **Members:** (list names — Director, 1AD, DOP, 1AC, Gaffer, PA, Art Dept)

### Group 2 — All Other Crew & Cast
- **Call time:** (fill in per day)
- **Meeting point:** Chelles Gournay Train Station, Chelles, France
- **Transport to set:** 6 min by car, 2 trips required
  - Trip 1: departs (call time) → arrives (call time + 6 min)
  - Trip 2: departs (call time + 12 min) → arrives (call time + 18 min)
  - All on set by: (call time + 20 min)

### Shooting Location
- **Address:** (fill in per project)

---

## Special / Weather Notes

- (e.g. "EXT scenes at the park are weather-sensitive — have INT backup")
- (e.g. "Day 4 is outdoor — confirm location with production first")

---

## Anything Else Claude Should Know

- (free text — script notes, technical challenges, stunt days, etc.)
"""
    brief_path = project_dir / "BRIEF.md"
    with open(brief_path, "w", encoding="utf-8") as f:
        f.write(brief_content)

    console.print(Panel(
        f"[green]Created project:[/green] [bold]{folder_name}[/bold]\n\n"
        f"1. Fill in the data files:  [cyan]{project_dir / 'data'}[/cyan]\n"
        f"2. Fill in the brief:       [cyan]{brief_path}[/cyan]\n\n"
        f"3. Give Claude:\n"
        f"   - [bold]engine/SCHEDULING_RULES.md[/bold]\n"
        f"   - [bold]films/{folder_name}/BRIEF.md[/bold]\n"
        f"   - your 5 data files\n\n"
        f"4. Save Claude's output as [bold]films/{folder_name}/output/full_schedule.json[/bold]\n\n"
        f"5. Generate PDFs:\n"
        f"   [bold]python engine/main.py callsheet {folder_name} --all[/bold]",
        title="New Project Created",
        expand=False,
    ))


@app.command(name="list")
def list_projects():
    """List all film projects and their status."""
    projects = _all_projects()
    if not projects:
        console.print("[dim]No projects found. Run [bold]python main.py new[/bold] to create one.[/dim]")
        return

    tbl = Table(title="Film Projects", show_header=True, header_style="bold")
    tbl.add_column("Project", style="bold cyan")
    tbl.add_column("Status")
    tbl.add_column("PDFs")

    for p in projects:
        pdfs = list((p / "output").glob("*.pdf")) if (p / "output").exists() else []
        tbl.add_row(p.name, _project_status(p), str(len(pdfs)))

    console.print(tbl)


@app.command()
def schedule(
    project_name: str = typer.Argument(..., help="Project folder name"),
    force: bool = typer.Option(False, "--force", "-f", help="Re-schedule even if schedule exists"),
):
    """Use AI to generate an optimized shooting schedule for a project."""
    project_dir = _resolve_project(project_name)

    existing = data_loader.load_schedule(project_dir)
    if existing and not force:
        console.print(f"[yellow]Schedule already exists.[/yellow] Use --force to regenerate.")
        _print_schedule_summary(existing)
        return

    console.print(f"[cyan]Loading project data...[/cyan]")
    try:
        project = data_loader.load_project(project_dir)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Data error:[/red] {e}")
        raise typer.Exit(1)

    console.print(
        f"[cyan]Sending {len(project['scenes'])} scenes to Claude AI for Hollywood-style scheduling...[/cyan]"
    )

    try:
        sched = scheduler.generate_schedule(project)
    except Exception as e:
        console.print(f"[red]Scheduling failed:[/red] {e}")
        raise typer.Exit(1)

    data_loader.save_schedule(project_dir, sched)
    console.print("[green]Schedule generated and saved.[/green]\n")
    _print_schedule_summary(sched)

    console.print(
        f"\nNext: [bold]python main.py callsheet {project_name} --all[/bold]"
    )


@app.command()
def callsheet(
    project_name: str = typer.Argument(..., help="Project folder name"),
    all_days: bool = typer.Option(False, "--all", "-a", help="Generate for all days"),
    day: int = typer.Option(None, "--day", "-d", help="Generate for a specific day number"),
    fmt: str = typer.Option("pdf", "--format", "-f", help="Output format: pdf | docx | both"),
):
    """Generate call sheet PDF and/or editable DOCX from the saved schedule."""
    project_dir = _resolve_project(project_name)

    sched = data_loader.load_schedule(project_dir)
    if not sched:
        console.print(f"[red]No schedule found.[/red] Run [bold]python engine/main.py schedule {project_name}[/bold] first.")
        raise typer.Exit(1)

    try:
        project = data_loader.load_project(project_dir)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Data error:[/red] {e}")
        raise typer.Exit(1)

    fmt = fmt.lower()
    if fmt not in ("pdf", "docx", "both"):
        console.print("[red]--format must be pdf, docx, or both[/red]")
        raise typer.Exit(1)

    shooting_days = sched.get("shooting_days", [])
    (project_dir / "output").mkdir(parents=True, exist_ok=True)

    if all_days:
        if fmt in ("pdf", "both"):
            import pdf_eicar
            console.print(f"[cyan]Generating {len(shooting_days)} PDF call sheets...[/cyan]")
            for p in pdf_eicar.render_all_eicar(sched, project, project_dir):
                console.print(f"  [green]OK[/green] {p.name}")

        if fmt in ("docx", "both"):
            import docx_eicar
            console.print(f"[cyan]Generating {len(shooting_days)} DOCX call sheets...[/cyan]")
            for p in docx_eicar.render_all_eicar_docx(sched, project, project_dir):
                console.print(f"  [green]OK[/green] {p.name}")

        console.print(f"\n[green]Saved to:[/green] {project_dir / 'output'}")

    elif day is not None:
        target = next((d for d in shooting_days if d["day_num"] == day), None)
        if not target:
            console.print(f"[red]Day {day} not found in schedule.[/red]")
            raise typer.Exit(1)
        date_str = target.get("date", f"day{day:02d}")

        if fmt in ("pdf", "both"):
            import pdf_eicar
            out_path = project_dir / "output" / f"CALLSHEET_Day{day:02d}_{date_str}.pdf"
            pdf_eicar.render_eicar_day(target, project, sched, out_path)
            console.print(f"[green]PDF saved:[/green] {out_path.name}")

        if fmt in ("docx", "both"):
            import docx_eicar
            out_path = project_dir / "output" / f"CALLSHEET_Day{day:02d}_{date_str}.docx"
            docx_eicar.render_eicar_day_docx(target, project, sched, out_path)
            console.print(f"[green]DOCX saved:[/green] {out_path.name}")

    else:
        console.print("[red]Specify --all or --day N[/red]")
        raise typer.Exit(1)


@app.command()
def chat(
    project_name: str = typer.Argument(..., help="Project folder name"),
):
    """Interactively adjust the schedule via plain text, then regenerate PDFs."""
    project_dir = _resolve_project(project_name)

    sched = data_loader.load_schedule(project_dir)
    if not sched:
        console.print(f"[red]No schedule found.[/red] Run schedule first.")
        raise typer.Exit(1)

    try:
        project = data_loader.load_project(project_dir)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Data error:[/red] {e}")
        raise typer.Exit(1)

    console.print(Panel(
        "Describe any schedule change in plain text.\n"
        "Examples:\n"
        "  [italic]Move scene 7 to day 2[/italic]\n"
        "  [italic]John can't work on day 3, swap with day 4[/italic]\n"
        "  [italic]Add a company move to the warehouse on day 1[/italic]\n\n"
        "Type [bold]done[/bold] to save and regenerate PDFs.\n"
        "Type [bold]quit[/bold] to exit without saving.",
        title="Schedule Chat",
        expand=False,
    ))

    _print_schedule_summary(sched)

    while True:
        instruction = Prompt.ask("\n[bold cyan]Your change[/bold cyan]").strip()

        if instruction.lower() == "quit":
            console.print("[dim]Exiting without saving.[/dim]")
            return

        if instruction.lower() == "done":
            data_loader.save_schedule(project_dir, sched)
            console.print("[green]Schedule saved.[/green] Regenerating PDFs...")
            paths = pdf_generator.render_all_days(sched, project, project_dir)
            for p in paths:
                console.print(f"  [green]OK[/green] {p.name}")
            console.print(f"\n[green]Done.[/green] PDFs at: {project_dir / 'output'}")
            return

        if not instruction:
            continue

        console.print("[cyan]Asking Claude to apply the change...[/cyan]")
        try:
            sched = scheduler.adjust_schedule(project, sched, instruction)
            console.print("[green]Schedule updated.[/green]")
            _print_schedule_summary(sched)
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")


@app.command()
def sample(
    project_name: str = typer.Argument(..., help="Project folder name to populate with sample data"),
):
    """Populate a project's data folder with realistic sample data for testing."""
    project_dir = _resolve_project(project_name)
    data_dir = project_dir / "data"

    start_date = "2026-06-01"
    try:
        prod_path = data_dir / "production.json"
        if prod_path.exists():
            with open(prod_path) as f:
                existing = json.load(f)
                start_date = existing.get("start_date", start_date)
    except Exception:
        pass

    sample_data = {
        "production.json": {
            "title": project_name.split("_")[0].replace("_", " "),
            "company": "Tel Aviv Films Ltd.",
            "director": "Yael Cohen",
            "first_ad": "Moshe Levi",
            "producer": "Dana Ben-David",
            "coordinator": "Noa Katz",
            "hospital": "Ichilov Hospital, 6 Weizmann St, Tel Aviv",
            "start_date": start_date,
        },
        "scenes.json": [
            {"num": "1", "int_ext": "INT", "location": "apartment", "dn": "D",
             "description": "Sara discovers the letter", "pages": 1.5,
             "cast_ids": ["sara"], "special": ""},
            {"num": "2", "int_ext": "EXT", "location": "street", "dn": "D",
             "description": "David runs through the market", "pages": 2.0,
             "cast_ids": ["david"], "special": ""},
            {"num": "3", "int_ext": "INT", "location": "apartment", "dn": "N",
             "description": "Sara and David argue", "pages": 3.0,
             "cast_ids": ["sara", "david"], "special": ""},
            {"num": "4", "int_ext": "EXT", "location": "rooftop", "dn": "D",
             "description": "Confrontation at sunrise", "pages": 2.5,
             "cast_ids": ["sara", "david", "eli"], "special": "magic hour — must be first shot of day"},
            {"num": "5", "int_ext": "INT", "location": "police_station", "dn": "D",
             "description": "Interrogation scene", "pages": 2.0,
             "cast_ids": ["eli", "david"], "special": ""},
            {"num": "6", "int_ext": "INT", "location": "police_station", "dn": "D",
             "description": "Eli reviews the files", "pages": 1.0,
             "cast_ids": ["eli"], "special": ""},
            {"num": "7", "int_ext": "EXT", "location": "street", "dn": "N",
             "description": "Car chase through the alley", "pages": 3.5,
             "cast_ids": ["david"], "special": "stunt coordinator required"},
            {"num": "8", "int_ext": "INT", "location": "apartment", "dn": "D",
             "description": "Sara packs her bags", "pages": 1.0,
             "cast_ids": ["sara"], "special": ""},
            {"num": "9", "int_ext": "EXT", "location": "rooftop", "dn": "N",
             "description": "Final showdown at night", "pages": 4.0,
             "cast_ids": ["sara", "david", "eli"], "special": "crane required"},
            {"num": "10", "int_ext": "INT", "location": "police_station", "dn": "N",
             "description": "Eli makes the call", "pages": 1.5,
             "cast_ids": ["eli"], "special": ""},
        ],
        "cast.json": [
            {"id": "sara", "name": "Noa Peretz", "character": "Sara", "makeup_mins": 45,
             "phone": "+972-50-1234567", "unavailable": []},
            {"id": "david", "name": "Avi Mizrahi", "character": "David", "makeup_mins": 30,
             "phone": "+972-50-2345678", "unavailable": []},
            {"id": "eli", "name": "Ron Katz", "character": "Detective Eli", "makeup_mins": 20,
             "phone": "+972-50-3456789", "unavailable": []},
        ],
        "crew.json": [
            {"name": "Yael Cohen", "department": "Direction", "role": "Director", "call_offset_mins": 0, "phone": "+972-50-0000001"},
            {"name": "Moshe Levi", "department": "Direction", "role": "1st AD", "call_offset_mins": -60, "phone": "+972-50-0000002"},
            {"name": "Rina Shapiro", "department": "Camera", "role": "Director of Photography", "call_offset_mins": -30, "phone": "+972-50-0000003"},
            {"name": "Tal Ben-Ami", "department": "Camera", "role": "1st AC", "call_offset_mins": -45, "phone": "+972-50-0000004"},
            {"name": "Guy Rozenberg", "department": "Camera", "role": "2nd AC", "call_offset_mins": -45, "phone": "+972-50-0000005"},
            {"name": "Dana Oren", "department": "Sound", "role": "Production Sound Mixer", "call_offset_mins": -30, "phone": "+972-50-0000006"},
            {"name": "Yoav Haim", "department": "Sound", "role": "Boom Operator", "call_offset_mins": -30, "phone": "+972-50-0000007"},
            {"name": "Shira Blum", "department": "Lighting", "role": "Gaffer", "call_offset_mins": -60, "phone": "+972-50-0000008"},
            {"name": "Nimrod Cohen", "department": "Lighting", "role": "Best Boy Electric", "call_offset_mins": -60, "phone": "+972-50-0000009"},
            {"name": "Liron Paz", "department": "Art", "role": "Production Designer", "call_offset_mins": -45, "phone": "+972-50-0000010"},
            {"name": "Maya Stern", "department": "Wardrobe", "role": "Costume Designer", "call_offset_mins": -60, "phone": "+972-50-0000011"},
            {"name": "Tamar Gold", "department": "Hair & Makeup", "role": "Key Makeup Artist", "call_offset_mins": -90, "phone": "+972-50-0000012"},
            {"name": "Itai Brosh", "department": "Production", "role": "Line Producer", "call_offset_mins": 0, "phone": "+972-50-0000013"},
        ],
        "locations.json": [
            {"name": "apartment", "address": "45 Dizengoff St, Tel Aviv",
             "parking": "Dizengoff parking lot, 47 Dizengoff St",
             "basecamp": "Side street behind building", "notes": ""},
            {"name": "street", "address": "HaCarmel Market area, Tel Aviv",
             "parking": "Municipal parking, 12 HaCarmel St",
             "basecamp": "Tent setup at market entrance", "notes": "Coordinate with market management for shooting permit"},
            {"name": "rooftop", "address": "72 Ben Yehuda St, Tel Aviv (rooftop)",
             "parking": "Ben Yehuda St municipal lot",
             "basecamp": "Building lobby", "notes": "Elevator access only — equipment must go up before call time"},
            {"name": "police_station", "address": "Jaffa Police Station, 1 Yefet St, Jaffa",
             "parking": "Station courtyard (pre-approved)",
             "basecamp": "Adjacent lot", "notes": ""},
        ],
    }

    for filename, content in sample_data.items():
        path = data_dir / filename
        with open(path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2, ensure_ascii=False)
        console.print(f"  [green]OK[/green] {filename}")

    console.print(f"\n[green]Sample data loaded.[/green] Now run:\n"
                  f"  [bold]python main.py schedule {project_name}[/bold]")


# ── Utility ──────────────────────────────────────────────────────────────────

def _print_schedule_summary(sched: dict):
    days = sched.get("shooting_days", [])
    tbl = Table(title="Shooting Schedule", show_header=True, header_style="bold")
    tbl.add_column("Day", style="bold", width=4)
    tbl.add_column("Date", width=12)
    tbl.add_column("Location")
    tbl.add_column("Scenes")
    tbl.add_column("Pages", width=6)
    tbl.add_column("Call", width=6)
    tbl.add_column("Wrap", width=6)

    for d in days:
        tbl.add_row(
            str(d["day_num"]),
            d.get("date", ""),
            d.get("location_primary", ""),
            ", ".join(str(s) for s in d.get("scenes", [])),
            str(d.get("total_pages", "")),
            d.get("general_crew_call", ""),
            d.get("estimated_wrap", ""),
        )

    console.print(tbl)
    rationale = sched.get("scheduling_rationale", "")
    if rationale:
        console.print(f"\n[dim italic]{rationale}[/dim italic]")


if __name__ == "__main__":
    app()
