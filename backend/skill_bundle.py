"""Package a workspace-local REST client without any login credentials."""

import io
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from .catalog import catalog, descriptions

ROOT = Path(__file__).parent / "skill_package" / "findinghub"
PREFIX = ".agents/skills/findinghub/"


def build_bundle(origin, user, group):
    tools = {}
    for name, model in catalog.items():
        tools[name] = dict(
            path="/api/v1/" + group(name) + "/" + name,
            description=descriptions[name],
            schema=model.model_json_schema(),
        )
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for file in (
            "SKILL.md",
            "agents/openai.yaml",
            "scripts/hub.py",
            "references/guide.md",
        ):
            archive.write(ROOT / file, PREFIX + file)
        for file, data in [
            ("config.json", dict(origin=origin, user=user)),
            ("operations.json", tools),
        ]:
            archive.writestr(
                PREFIX + file, json.dumps(data, ensure_ascii=False, indent=2)
            )
        archive.writestr(PREFIX + ".gitignore", "*\n")
    return buffer.getvalue()
