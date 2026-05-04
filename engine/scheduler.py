import json
import os
import anthropic
from pathlib import Path


SCHEDULING_SYSTEM_PROMPT = """You are an expert Hollywood First Assistant Director (1AD) with 20+ years of experience scheduling feature films and TV productions.

Your job is to take a film's scene breakdown, cast, crew, and location data, and produce an optimized multi-day shooting schedule — exactly as a senior 1AD would approach it on a real production.

## Scheduling Rules (apply in this priority order):

1. LOCATION CLUSTERING (highest priority — saves the most money)
   - Group ALL scenes at the same location onto the same shooting day(s)
   - Avoid company moves within a single day unless absolutely necessary
   - If a location has too many scenes for one day, overflow to consecutive days before moving elsewhere

2. DAY/NIGHT SPLIT
   - Never schedule a Day scene and a Night scene at the same location on the same day without a full meal break between them
   - Schedule all Day scenes in the morning/afternoon block, Night scenes in the evening/night block
   - INT scenes can flex to fill either block; EXT scenes are locked to their D/N designation

3. CAST EFFICIENCY
   - Group scenes featuring the same principal cast together
   - Never keep a lead actor waiting on set more than 2 hours without being on camera
   - Schedule lead actors' scenes back-to-back within a day
   - Release supporting cast as early as possible
   - Respect unavailable dates from cast data

4. PAGE COUNT BALANCE
   - Target 3.5–5 script pages per shooting day (measured in eighths: 1 page = 8 eighths)
   - First shooting day: lighter (2–3 pages) to allow crew to settle in
   - Never exceed 6 pages in a single day
   - If scenes push over 6 pages, split the location across two days

5. GOLDEN HOUR / SPECIAL SHOTS
   - Scenes marked with "magic hour", "golden hour", "sunrise", or "sunset" in their notes/special field must be scheduled as the FIRST or LAST scene of the day
   - Flag these scenes in schedule_notes

6. SPECIAL EQUIPMENT
   - Group scenes requiring the same special rig (crane, steadicam, underwater, car rig, helicopter, etc.) on the same day to minimize equipment rental days
   - Note equipment in schedule_notes

7. UNION / LABOR RULES
   - Minimum 12-hour turnaround between a day's wrap and the next day's crew call
   - Meal break after maximum 6 hours of work
   - Allow 30 minutes for company moves between locations on the same day

8. WEATHER RISK
   - Schedule INT scenes on days that immediately precede or follow EXT shooting at the same location (so EXT can move to INT if weather is bad)
   - Flag weather-sensitive EXT scenes with a note

9. CAST CALL TIME CALCULATION
   For each actor on a given day:
   - on_set = general_crew_call + 30 minutes (actors arrive after crew)
   - makeup_call = on_set - makeup_mins (from cast data)
   - pickup = makeup_call - 45 minutes (transport buffer) if pickup_needed is true, else same as makeup_call

## Output Format

Return ONLY valid JSON with no extra text, no markdown fences, no explanation outside the JSON.

The JSON must match this exact schema:
{
  "shooting_days": [
    {
      "day_num": 1,
      "date": "YYYY-MM-DD",
      "general_crew_call": "HH:MM",
      "estimated_wrap": "HH:MM",
      "location_primary": "location name from locations.json",
      "company_move": null or "second location name if there is a move",
      "scenes": ["scene_num", "scene_num"],
      "scene_order": ["scene_num in shooting order within the day"],
      "cast_calls": [
        {
          "cast_id": "id from cast.json",
          "pickup": "HH:MM or null",
          "makeup_call": "HH:MM",
          "on_set": "HH:MM",
          "wrap": "HH:MM estimated",
          "notes": "any special notes for this actor today"
        }
      ],
      "schedule_notes": "Key scheduling decisions for this day — why scenes are grouped this way",
      "weather_sensitive": true or false,
      "total_pages": 3.75
    }
  ],
  "scheduling_rationale": "2-3 sentences summarizing the overall scheduling logic used for this production"
}

Be precise with times. Use 24-hour format. Be realistic about wrap times based on page count and scene complexity."""


def _time_add_minutes(time_str: str, minutes: int) -> str:
    """Add minutes to a HH:MM string."""
    h, m = map(int, time_str.split(":"))
    total = h * 60 + m + minutes
    total = max(0, total)
    return f"{total // 60:02d}:{total % 60:02d}"


def generate_schedule(project: dict) -> dict:
    """Call Claude API to generate an optimized shooting schedule."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set. Create a .env file with your key.")

    client = anthropic.Anthropic(api_key=api_key)

    project_data = {
        "production": project["production"],
        "scenes": project["scenes"],
        "cast": project["cast"],
        "crew": project["crew"],
        "locations": project["locations"],
    }

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        system=[
            {
                "type": "text",
                "text": SCHEDULING_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(project_data, ensure_ascii=False, indent=2),
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": "Generate an optimized shooting schedule for this production. Return only the JSON object.",
                    },
                ],
            }
        ],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]

    schedule = json.loads(raw)
    return schedule


def adjust_schedule(project: dict, current_schedule: dict, user_instruction: str) -> dict:
    """Ask Claude to adjust an existing schedule based on user instruction."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set.")

    client = anthropic.Anthropic(api_key=api_key)

    project_data = {
        "production": project["production"],
        "scenes": project["scenes"],
        "cast": project["cast"],
        "locations": project["locations"],
    }

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        system=[
            {
                "type": "text",
                "text": SCHEDULING_SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(project_data, ensure_ascii=False, indent=2),
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": f"Current schedule:\n{json.dumps(current_schedule, indent=2)}\n\nUser adjustment request: {user_instruction}\n\nApply the requested changes while maintaining Hollywood scheduling best practices. Return only the updated JSON object.",
                    },
                ],
            }
        ],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]

    return json.loads(raw)
