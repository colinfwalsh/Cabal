#!/usr/bin/env python3
"""Which fields the files of the engine have, taken from the structs that they are read into.

    scripts/file_types.py            check that pkg/cabal_runtime/src/file_types.blood is up to date
    scripts/file_types.py --write    make it again, after a struct that is saved got another field

The engine refuses a file with a field that it doesn't know. A field that is saved and stands neither in there nor in the
types of the API would make a game that can't be loaded again.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MADE = ROOT / "pkg/cabal_runtime/src/file_types.blood"

# What a file begins with.
FILES = ["cabal_runtime.GameFile", "cabal_core.SceneFile", "cabal_runtime.Recording", "cabal_host.ProjectInfo"]

# Fields of the checks that only a play test makes. No rule of a game has them.
IN_TESTS = {"GameCheck": {"width", "height"}}

HEAD = '''namespace cabal_runtime

// Made by scripts/file_types.py from the structs that files are read into. Don't change it by hand: run
// `scripts/file_types.py --write`.

/// The types in a file that `api_types` doesn't have, in its notation. Only the names of the fields count here, so
/// whatever isn't an object is `json`.
fn file_types() -> Vec<(str, str)> {
    [
'''


def split_outside(text, mark):
    """`text` in parts at every `mark` that isn't within brackets."""
    parts, depth, start = [], 0, 0
    for i, c in enumerate(text):
        depth += (c in "{<([") - (c in "}>)]")
        if c == mark and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    return [p.strip() for p in parts + [text[start:]] if p.strip()]


def fields_in(body):
    """(name, type) of every field of a struct, or of a choice of an enum."""
    fields, name, depth = [], None, 0
    for line in body.split("\n"):
        line = line.strip()
        outside = depth == 0  # A default value may take several lines.
        depth += sum(line.count(c) for c in "{([") - sum(line.count(c) for c in "})]")
        if not outside:
            continue
        renamed = re.match(r'@std\.Json\(.*rename: "(\w+)"', line)
        if renamed:
            name = renamed[1]
        field = re.match(r"(?:pub )?(\w+): (.+)", line)
        if field:
            kind = split_outside(field[2].rstrip(","), "=")[0]
            fields.append((name or field[1], kind))
            name = None
    return fields


def choices_in(body):
    """(name, fields or None) of every choice of an enum."""
    text = re.sub(r"\s+", " ", " ".join(line for line in body.split("\n") if not line.strip().startswith("@")))
    found = re.findall(r"(\w+)(?: \{([^{}]*)\})?(?:,|\s|$)", text)
    return [(name, fields_in("\n".join(split_outside(inside, ","))) if inside else None) for name, inside in found]


def read_types():
    types = {}
    for path in sorted(ROOT.glob("pkg/*/src/*.blood")):
        if path == MADE or path.is_dir():  # `blood` leaves a folder `.blood` wherever it is started.
            continue
        text = re.sub(r"^\s*//.*\n", "", path.read_text(), flags=re.M)
        for found in re.finditer(r"((?:@[^\n]*\n)+)(?:pub |priv )?(struct|enum) (\w+) \{\n(.*?)\n\}", text, re.S):
            if "std.Json" in found[1]:
                read = fields_in if found[2] == "struct" else choices_in
                types[f"{path.parent.parent.name}.{found[3]}"] = (found[2], read(found[4]))
        # One that writes itself does it as something else: what its `from_json` reads.
        for own, other in re.findall(r"^impl std\.Json for (\w+) \{.*?fn from_json\(.*?let \w+: (.+?) =", text, re.M | re.S):
            types[f"{path.parent.parent.name}.{own}"] = ("other", other)
    return types


class Notation:
    def __init__(self, types):
        self.types = types
        self.made = {}
        self.origin = {}

    def of(self, kind, package):
        """`kind`, as a field of a struct has it, in the notation. Types in it are made on the way."""
        wrapped = re.fullmatch(r"(Option|Vec|Map)<(.+)>", kind)
        if wrapped:
            inner = self.of(split_outside(wrapped[2], ",")[-1], package)
            return inner if wrapped[1] == "Option" or inner == "json" else f"{wrapped[1]}<{inner}>"
        parts = kind.split(".")
        full = kind if len(parts) == 2 else f"{package}.{kind}"
        if self.types.get(full, ("",))[0] == "other":
            return self.of(self.types[full][1], full.split(".")[0])
        if full not in self.types:
            if re.fullmatch(r"[a-z]\w*|std\.json\.Value", kind):
                return "json"
            sys.exit(f"scripts/file_types.py: {kind} in {package} is in a file, and nothing with @derive(std.Json) has that name")
        return self.name(full)

    def name(self, full):
        package, name = full.split(".")
        if self.origin.setdefault(name, full) != full:
            sys.exit(f"scripts/file_types.py: {full} and {self.origin[name]} are both in a file. Give one another name")
        if name in self.made:
            return self.made[name] and name or "json"
        self.made[name] = "to come"
        what, inside = self.types[full]
        if what == "struct":
            self.made[name] = self.object(inside, package)
        else:
            taking = [f"{{ {choice}: {self.object(fields, package)} }}" for choice, fields in inside if fields]
            self.made[name] = " | ".join(taking)
        return self.made[name] and name or "json"

    def object(self, fields, package):
        return "{ " + ", ".join(f"{name}?: {self.of(kind, package)}" for name, kind in fields) + " }"


def api_types():
    """The notation of every type of the API, by name."""
    text = "".join((ROOT / f"pkg/cabal_runtime/src/{file}.blood").read_text() for file in ("api_methods", "api_methods_ground", "api_methods_voxel"))
    named = dict(re.findall(r'(?:const|let) (\w+)(?:: str)? = "([^"]*)"', text))
    found = re.findall(r'\("([A-Z]\w+)", (?:"([^"]*)"|(\w+)\.clone\(\))\)', text)
    return {name: written or named[constant] for name, written, constant in found}


def fields_of(notation):
    """The kind of every field that `notation` has in one of its choices."""
    fields = {}
    for choice in split_outside(notation, "|"):
        if choice.startswith("{"):
            for field in split_outside(choice[1:-1], ","):
                name, kind = field.split(":", 1)
                fields[name.strip().rstrip("?")] = kind.strip()
    return fields


def differences(name, api, saved, made):
    """What the API's notation of a type says otherwise than the struct."""
    there, here = fields_of(api), fields_of(saved)
    for field in sorted(set(here) - set(there) - IN_TESTS.get(name, set())):
        yield f"{name}.{field} is saved, and `api_types` doesn't have it"
    for field in sorted(set(there) - set(here)):
        yield f"{name}.{field} is in `api_types`, and the struct doesn't have it"
    for field in sorted(set(there) & set(here)):
        if there[field] == "json" and here[field] != "json":
            yield f"{name}.{field} is `json` in `api_types`, so a wrong field in it stays unseen. It is {here[field]}"
        if there[field].startswith("{"):
            yield from differences(f"{name}.{field}", there[field], made.get(here[field], here[field]), made)


def main():
    notation = Notation(read_types())
    for file in FILES:
        notation.name(file)
    api = api_types()
    made = notation.made
    wrong = [text for name in sorted(made) if name in api for text in differences(name, api[name], made[name], made)]
    if wrong:
        sys.exit("scripts/file_types.py: " + "\n".join(wrong))
    lines = [f'        ("{name}", "{text}")\n' for name, text in sorted(made.items()) if text and name not in api]
    text = HEAD + "".join(lines) + "    ]\n}\n"
    old = MADE.read_text() if MADE.exists() else ""
    if "--write" in sys.argv[1:]:
        MADE.write_text(text)
        print(f"{MADE.relative_to(ROOT)}: {len(lines)} types")
    elif old != text:
        changed = sorted({line.split('"')[1] for line in set(old.split("\n")) ^ set(text.split("\n")) if '("' in line})
        sys.exit(f"{MADE.relative_to(ROOT)} doesn't fit the structs that are saved ({', '.join(changed)}). "
                 "Run scripts/file_types.py --write")
    else:
        print(f"file types: ok, {len(lines)} beside those of the API")


main()
