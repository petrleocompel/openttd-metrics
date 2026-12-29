"""Write ``engines.py``: the names of the vehicle models built into OpenTTD.

    python tools/make_engine_names.py /path/to/OpenTTD/src > engines.py

The game names a built-in model by a string: the first name of its vehicle
type plus the model's number within the type (``Engine::Engine`` in
``engine.cpp``). The names of a type therefore follow each other in
``lang/english.txt``, and every other language has them under the same keys.
``table/engines.h`` lists the models in the same order, with their English
name in a comment; it is used to check that nothing is missing or shifted.
"""

import json
import re
import sys
from pathlib import Path

#: Vehicle type -> the key of its first name and the macro of its table in engines.h.
TYPES = {
    "train": ("STR_VEHICLE_NAME_TRAIN_ENGINE_RAIL_KIRBY_PAUL_TANK_STEAM", "RVI"),
    "road": ("STR_VEHICLE_NAME_ROAD_VEHICLE_MPS_REGAL_BUS", "ROV"),
    "ship": ("STR_VEHICLE_NAME_SHIP_MPS_OIL_TANKER", "SVI"),
    "aircraft": ("STR_VEHICLE_NAME_AIRCRAFT_SAMPSON_U52", "AVI"),
}
LANGUAGES = {"en": "english.txt", "cs": "czech.txt"}
_STRING = re.compile(r"^(STR_\w+)\s*:(.*)$")


def strings(path: Path) -> dict[str, str]:
    """Key -> text, in the order of the file."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _STRING.match(line)
        if match:
            out[match.group(1)] = match.group(2)
    return out


def squash(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def main(src: Path) -> None:
    english = strings(src / "lang" / "english.txt")
    order = list(english)
    table = (src / "table" / "engines.h").read_text(encoding="utf-8")
    keys = {}
    for vehicle_type, (first, macro) in TYPES.items():
        # One line per model: "MACRO(...), // <number> <name>".
        models = re.findall(rf"^\s*{macro}\(.*\),?\s*//\s*(\d+)\s+(.*?)\s*$", table, re.M)
        start = order.index(first)
        keys[vehicle_type] = order[start:start + len(models)]
        for (number, comment), key in zip(models, keys[vehicle_type]):
            # The comments are older than some names, but never a different model.
            if not key.startswith("STR_VEHICLE_NAME_") or squash(comment)[:5] != squash(english[key])[:5]:
                raise SystemExit(f"{vehicle_type} {number}: {comment!r} is not {key} ({english[key]!r})")

    print('"""The names of the vehicle models built into OpenTTD, as the game writes them.\n\n'
          "Written by tools/make_engine_names.py from lang/english.txt, lang/czech.txt and\n"
          "table/engines.h of OpenTTD 16.0. Do not edit: run the tool again.\n"
          '"""\n')
    print("#: language -> vehicle type -> the names, by the model's number within its type.")
    print("NAMES = {")
    for language, filename in LANGUAGES.items():
        texts = strings(src / "lang" / filename)
        print(f'    "{language}": {{')
        for vehicle_type, type_keys in keys.items():
            print(f'        "{vehicle_type}": (')
            for key in type_keys:
                text = texts[key]
                if "{" in text:
                    raise SystemExit(f"{filename}: {key} has a string command: {text!r}")
                print(f"            {json.dumps(text, ensure_ascii=False)},")
            print("        ),")
        print("    },")
    print("}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
