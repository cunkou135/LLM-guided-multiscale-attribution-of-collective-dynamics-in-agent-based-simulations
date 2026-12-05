"""Resolve immutable trajectory paths in a verified portable archive."""
import json
from pathlib import Path, PureWindowsPath


def read_archive_json(path, inputs):
    """Translate old ABMS input locations in memory."""
    def translate(value):
        if isinstance(value, dict):
            return {key: translate(item) for key, item in value.items()}
        if isinstance(value, list):
            return [translate(item) for item in value]
        if isinstance(value, str):
            pathname = PureWindowsPath(value)
            if (pathname.is_absolute() or value.startswith("/")) and "abms_lab" in pathname.parts:
                parts = pathname.parts[pathname.parts.index("abms_lab"):]
                candidate = inputs.joinpath(*parts).resolve()
                if not candidate.is_relative_to(inputs.resolve()):
                    raise ValueError("Archive input escaped its root")
                return str(candidate)
        return value

    return translate(json.loads(Path(path).read_text(encoding="utf-8")))
