"""Rule-based danger-sign screening. This runs FIRST and never waits for AI, so emergency
guidance is instant even when Gemini is down.

IMPORTANT: thresholds and symptom lists below are starting defaults drawn from commonly
published warning signs. They MUST be reviewed and approved by qualified clinicians before
real-world use. Edit RULES / BP thresholds here (or move to DB-backed config) after review."""
from dataclasses import dataclass

LEVELS = {"emergency": 3, "urgent": 2, "routine": 1, "none": 0}

BP_EMERGENCY = (160, 110)  # systolic or diastolic at/above -> emergency
BP_URGENT = (140, 90)
FEVER_C = 38.0


@dataclass(frozen=True)
class Rule:
    id: str
    level: str
    label: str
    keywords: tuple[str, ...]  # matched against free text (English + common Hindi/Telugu transliterations)
    code: str | None = None     # matched against structured checkbox code from the UI


RULES = [
    Rule("heavy_bleeding", "emergency", "Heavy vaginal bleeding", ("heavy bleeding", "soaking pad", "soaked pad", "bleeding a lot", "zyada khoon", "rakthasravam ekkuva"), "heavy_bleeding"),
    Rule("seizure", "emergency", "Seizure or fits", ("seizure", "convuls", "fits", "daura", "mirgi"), "seizure"),
    Rule("chest_breath", "emergency", "Chest pain or severe difficulty breathing", ("chest pain", "can't breathe", "cannot breathe", "difficulty breathing", "short of breath", "saans", "sans lene"), "chest_breath"),
    Rule("reduced_movement", "emergency", "Baby moving much less or not at all", ("baby not moving", "less movement", "reduced movement", "no movement", "baby stopped moving", "baccha nahi hil"), "reduced_movement"),
    Rule("severe_headache_vision", "emergency", "Severe headache with vision changes", ("severe headache", "blurred vision", "blurry vision", "seeing spots", "flashing lights", "tez sir dard", "dhundhla"), "severe_headache"),
    Rule("fluid_leak", "urgent", "Fluid leaking from the vagina", ("water broke", "leaking fluid", "fluid leaking", "paani aa raha"), "fluid_leak"),
    Rule("severe_abdominal_pain", "emergency", "Severe or constant abdominal pain", ("severe abdominal pain", "severe stomach pain", "constant pain", "pet mein tez dard"), "abdominal_pain"),
    Rule("fever", "urgent", "Fever", ("fever", "high temperature", "bukhar"), "fever"),
    Rule("swelling", "urgent", "Sudden swelling of face or hands", ("swollen face", "face swelling", "sudden swelling", "hands swollen", "chehre par sujan"), "swelling"),
    Rule("persistent_vomiting", "urgent", "Persistent vomiting, unable to keep fluids down", ("cannot keep water", "can't keep fluids", "vomiting all day", "persistent vomiting", "constant vomiting"), "vomiting"),
    Rule("burning_urine", "routine", "Burning or pain when passing urine", ("burning urine", "painful urination", "burning when i pee"), "urine"),
    Rule("self_harm", "emergency", "Thoughts of self-harm", ("want to die", "kill myself", "end my life", "hurt myself", "suicid", "marna chahti"), "self_harm"),
]


def screen(symptom_codes: list[str], text: str, sys_bp: float | None, dia_bp: float | None, temp_c: float | None) -> dict:
    t = (text or "").lower()
    hits: list[dict] = []
    for r in RULES:
        if (r.code and r.code in symptom_codes) or any(k in t for k in r.keywords):
            hits.append({"rule_id": r.id, "level": r.level, "reason": r.label})
    if sys_bp is not None and dia_bp is not None:
        if sys_bp >= BP_EMERGENCY[0] or dia_bp >= BP_EMERGENCY[1]:
            hits.append({"rule_id": "bp_severe", "level": "emergency", "reason": f"Blood pressure {sys_bp:.0f}/{dia_bp:.0f} is in the severe range"})
        elif sys_bp >= BP_URGENT[0] or dia_bp >= BP_URGENT[1]:
            hits.append({"rule_id": "bp_high", "level": "urgent", "reason": f"Blood pressure {sys_bp:.0f}/{dia_bp:.0f} is raised"})
    if temp_c is not None and temp_c >= FEVER_C and not any(h["rule_id"] == "fever" for h in hits):
        hits.append({"rule_id": "fever", "level": "urgent", "reason": f"Temperature {temp_c:.1f}°C"})
    level = max((h["level"] for h in hits), key=LEVELS.get, default="none")
    return {"level": level, "hits": hits}


GUIDANCE = {
    "emergency": "This may be an emergency. Call your local emergency number or go to the nearest hospital now. Do not wait for an app response or a doctor's reply.",
    "urgent": "Please contact your doctor or maternity unit today, or go to a clinic or hospital if you cannot reach them. Seek emergency care if you get worse.",
    "routine": "Mention this to your doctor at your next visit, or sooner if it continues or worsens.",
    "none": "No warning signs were detected from what you entered. If you feel unwell or worried, contact your doctor anyway.",
}
