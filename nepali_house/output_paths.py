"""Shared paths for files generated for a house."""
from pathlib import Path
import re


def safe_name(value, fallback="House"):
    """Make a single Windows compatible path component."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value or "")).strip(" .")
    if not name or name in (".", ".."):
        name = fallback
    if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", name):
        name = "_" + name
    return name[:120].rstrip(" .") or fallback


def project_stem(brief):
    return safe_name(brief.name).replace(" ", "_")


def owner_output_dir(brief, root):
    """Resolve the owner's folder once, even when passed an existing owner folder."""
    folder = safe_name(brief.owner, safe_name(brief.name))
    root = Path(root)
    path = root if root.name.casefold() == folder.casefold() else root / folder
    path.mkdir(parents=True, exist_ok=True)
    return path
