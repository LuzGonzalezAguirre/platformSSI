"""Keep existing local roots readable; route only explicit UNC roots to Windows."""
import hashlib
import logging
import ntpath
import shutil
import tempfile
import uuid
from django.core.exceptions import ValidationError
from django.db import transaction
from .storage import allowed_root, private_path, copy_and_hash, relative_file_path
from .proxy_client import transfer_request, network_diagnostics, StorageProxyUnavailable

logger = logging.getLogger(__name__)
ENVS = {"design": "TOOLING_DESIGN_MOUNT", "images": "TOOLING_IMAGE_MOUNT"}

def is_network(value):
    return str(value).startswith(("//", "\\\\"))

def root_key(value):
    return ntpath.normcase(ntpath.normpath(value))

def configured_root(value, kind):
    if not is_network(value):
        return str(allowed_root(value, ENVS[kind]))
    try:
        result = network_diagnostics()[kind]
    except StorageProxyUnavailable as exc:
        raise ValidationError("Storage proxy unavailable.") from exc
    if root_key(result["path"]) != root_key(value) or result["status"] != "ok":
        raise ValidationError("Network root not permitted or inaccessible.")
    return result["path"]

def local_path(root, kind, relative):
    return private_path(allowed_root(root, ENVS[kind]), relative)

def open_file(root, kind, relative, expected_size=None, expected_hash=None):
    relative = str(relative_file_path(relative))
    if not is_network(root):
        return local_path(root, kind, relative).open("rb")
    stream = tempfile.TemporaryFile()
    try:
        digest = hashlib.sha256()
        size = 0
        with transfer_request("GET", "/storage/file", params={"kind":kind,"root":root,"relative":relative}, stream=True) as response:
            for chunk in response.iter_content(chunk_size=1024*1024):
                stream.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        if (expected_size is not None and size != expected_size) or (expected_hash and digest.hexdigest() != expected_hash):
            raise OSError("Storage file integrity check failed")
        stream.seek(0)
        return stream
    except Exception as exc:
        stream.close()
        if isinstance(exc, OSError):
            raise
        raise OSError("Storage read failed") from exc

def write_file(root, kind, relative, source, operation=""):
    relative = str(relative_file_path(relative))
    if not is_network(root):
        return copy_and_hash(source, local_path(root, kind, relative))
    # Hash the original stream before transfer; verify the receipt, including empty files.
    position = source.tell()
    expected = hashlib.sha256()
    expected_size = 0
    for chunk in iter(lambda: source.read(1024*1024), b""):
        expected.update(chunk)
        expected_size += len(chunk)
    source.seek(position)
    with transfer_request("PUT", "/storage/file", params={"kind":kind,"root":root,"relative":relative,"operation":operation}, data=source) as response:
        try:
            data = response.json()
            size, digest = data["size_bytes"], data["sha256"]
            if type(size) is not int or size != expected_size or digest != expected.hexdigest():
                raise ValueError("Invalid receipt")
            return size, digest
        except (ValueError, TypeError, KeyError) as exc:
            raise OSError("Invalid storage receipt") from exc

def operation_request(action, root, relative, operation):
    with transfer_request("POST", "/storage/revisions/"+action,
                          json={"root":root,"relative":relative,"operation":operation}):
        pass

def begin_snapshot(root, relative, cleanup_actions):
    if not is_network(root):
        directory = local_path(root, "design", relative)
        directory.parent.mkdir(parents=True, exist_ok=True)
        directory.mkdir(exist_ok=False)
        cleanup_actions.append(lambda: shutil.rmtree(directory, ignore_errors=True))
        return ""
    operation = uuid.uuid4().hex
    def abort():
        try:
            operation_request("abort", root, relative, operation)
        except OSError:
            logger.warning("Could not clean incomplete network revision")
    # Ownership is checked by proxy; safe even if begin response is lost.
    cleanup_actions.append(abort)
    operation_request("begin", root, relative, operation)
    def finish():
        try:
            operation_request("finish", root, relative, operation)
        except Exception:
            logger.exception("Network revision marker needs reconciliation")
    transaction.on_commit(finish)
    return operation

def cleanup(actions):
    for action in reversed(actions):
        try:
            action()
        except Exception:
            logger.exception("Storage cleanup failed")
