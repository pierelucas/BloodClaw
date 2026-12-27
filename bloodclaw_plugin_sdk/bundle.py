"""Statische Prüfung der eingeschränkten SDK-Vorschau ohne Plugin-Import."""

import ast
import hashlib
import json
import os
import re
import stat
import tomllib
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/plugins/word-count"


def _slug(name: str) -> None:
    if len(name) > 63 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
        raise ValueError("invalid_plugin_name")


def _files(name: str) -> dict[str, int]:
    return {
        "plugin.toml": 16384,
        "main.py": 262144,
        "tests/test_plugin.py": 262144,
        f"skills/{name}/SKILL.md": 40000,
    }


def _read(
    directory: int, prefix: str, files: dict[str, int], data: dict[str, str]
) -> None:
    with os.scandir(directory) as entries:
        for entry in entries:
            key = prefix + entry.name
            if key in files:
                if not entry.is_file(follow_symlinks=False):
                    raise ValueError("unsafe_file")
                fd = os.open(
                    entry.name,
                    os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY,
                    dir_fd=directory,
                )
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("unsafe_file")
                    with os.fdopen(fd, "rb", closefd=False) as stream:
                        raw = stream.read(files[key] + 1)
                    if not raw.strip() or len(raw) > files[key]:
                        raise ValueError("invalid_size")
                    data[key] = raw.decode("utf-8")
                finally:
                    os.close(fd)
            elif any(path.startswith(key + "/") for path in files):
                child = os.open(
                    entry.name, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                )
                try:
                    _read(child, key + "/", files, data)
                finally:
                    os.close(child)
            else:
                raise ValueError("unexpected_entry")


def _snapshot(root: Path) -> dict[str, str]:
    name = root.name
    _slug(name)
    if root.absolute() != root.resolve(strict=True):
        raise ValueError("unsafe_root")
    files = _files(name)
    data: dict[str, str] = {}
    directory = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _read(directory, "", files, data)
    finally:
        os.close(directory)
    if data.keys() != files.keys():
        raise ValueError("incomplete_bundle")
    return data


def check(root: Path) -> str:
    data = _snapshot(root)
    name = root.name
    manifest = tomllib.loads(data["plugin.toml"])
    meta = manifest.get("plugin")
    tools = manifest.get("tools")
    if (
        set(manifest) != {"plugin", "permissions", "tools"}
        or not isinstance(meta, dict)
        or set(meta) != {"name", "version", "api_version", "entrypoint"}
        or meta["name"] != name
        or type(meta["api_version"]) is not int
        or meta["api_version"] != 1
        or meta["entrypoint"] != "main.py"
        or not isinstance(meta["version"], str)
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", meta["version"])
        or manifest["permissions"] != {"grants": []}
        or not isinstance(tools, dict)
        or not tools
    ):
        raise ValueError("invalid_manifest")
    skill = data[f"skills/{name}/SKILL.md"]
    header = re.match(
        r'---\nname: "([a-z0-9-]+)"\ndescription: ("[^\n]*")\n---\n', skill
    )
    if not header or header[1] != name:
        raise ValueError("invalid_skill_header")
    description = json.loads(header[2])
    if not description.strip() or len(description.encode()) > 1024:
        raise ValueError("invalid_description")
    sections = set(skill.splitlines())
    if (
        not {"## Einsatz", "## Aufruf", "## Beispiel", "## Grenzen", "## Fehler"}
        <= sections
    ):
        raise ValueError("missing_guidance")
    refs = set(re.findall(r"`([a-z0-9-]+__[a-z0-9_]+)`", skill))
    if refs != {f"{name}__{tool}" for tool in tools}:
        raise ValueError("skill_tool_mismatch")
    for tool, spec in tools.items():
        if (
            not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", tool)
            or "__" in tool
            or not isinstance(spec, dict)
            or set(spec) != {"input", "output", "description"}
            or spec["input"] != "text"
            or spec["output"] != "integer"
            or not isinstance(spec["description"], str)
            or not spec["description"].strip()
        ):
            raise ValueError("invalid_tool")
    ast.parse(data["tests/test_plugin.py"])
    tree = ast.parse(data["main.py"])
    names = [
        dec.args[0].value
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        for dec in node.decorator_list
        if isinstance(dec, ast.Call)
        and isinstance(dec.func, ast.Attribute)
        and dec.func.attr == "register"
        and isinstance(dec.func.value, ast.Name)
        and dec.func.value.id == "tools"
        and len(dec.args) == 1
        and isinstance(dec.args[0], ast.Constant)
        and isinstance(dec.args[0].value, str)
    ]
    if sorted(names) != sorted(tools):
        raise ValueError("handler_mismatch")
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def create(name: str) -> Path:
    _slug(name)
    template = _snapshot(EXAMPLE)
    root = Path(name)
    root.mkdir(mode=0o700)
    for source in _files(EXAMPLE.name):
        dest = root / source.replace(EXAMPLE.name, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="utf-8") as file:
            file.write(template[source].replace(EXAMPLE.name, name))
    check(root)
    return root
