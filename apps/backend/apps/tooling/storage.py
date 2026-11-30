"""Private storage primitives. Mount paths must be supplied by deployment, not clients."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re

from django.core.exceptions import ValidationError
from .naming import WINDOWS_RESERVED


def relative_file_path(value):
    # Reject traversal, ambiguous Windows paths, ADS, device names and control characters.
    if not isinstance(value, str) or not value or len(value) > 500 or "\\" in value:
        raise ValidationError("Invalid relative file path.", code="invalid_path")
    parts = value.split("/")
    for part in parts:
        if (not part or part in {".", ".."} or part.endswith((" ", "."))
                or re.search(r'[<>:"|?*\x00-\x1f]', part)
                or part.split(".")[0].upper() in WINDOWS_RESERVED):
            raise ValidationError("Invalid relative file path.", code="invalid_path")
    return PurePosixPath(value)


def allowed_root(value, env_name):
    mount = os.environ.get(env_name)
    if not mount or not value:
        raise ValidationError("Storage is not configured.", code="storage_unconfigured")
    base = Path(mount).resolve(strict=True)
    root = Path(value).resolve(strict=True)
    if not root.is_relative_to(base) or not root.is_dir():
        raise ValidationError("Storage outside permitted mount.", code="invalid_storage_root")
    return root


def private_path(root, relative):
    root = Path(root).resolve(strict=True)
    path = root.joinpath(*relative_file_path(relative).parts)
    if not path.resolve().is_relative_to(root):
        raise ValidationError("Invalid storage path.", code="invalid_path")
    return path


def copy_and_hash(source, destination):
    """Create a new file exclusively; never overwrite an existing revision file."""
    digest = hashlib.sha256()
    size = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        try:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                output.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        except BaseException:
            output.close()
            destination.unlink(missing_ok=True)
            raise
    return size, digest.hexdigest()
