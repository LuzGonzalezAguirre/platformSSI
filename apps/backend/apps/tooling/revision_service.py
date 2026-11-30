"""Persist full immutable revision snapshots in private storage."""
import shutil
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Fixture, FixtureApplication, FixtureRevision, RevisionFile, ToolingSettings
from .naming import revision_label
from .services import allocate_fixture_identity, require_active, record_activity
from .storage import allowed_root, private_path, relative_file_path, copy_and_hash


def checked_uploads(uploads):
    result = {}
    for relative, upload in uploads:
        path = str(relative_file_path(relative))
        key = path.casefold()
        if key in result:
            raise ValidationError("Duplicate file path.", code="duplicate_path")
        result[key] = (path, upload)
    return result


def write_snapshot(*, fixture, number, reason, actor, uploads, previous, excluded, created_dirs):
    settings = ToolingSettings.objects.get(pk=1)
    root = allowed_root(settings.design_root, "TOOLING_DESIGN_MOUNT")
    label = revision_label(fixture.revision_template, number)
    relative_directory = f"{fixture.code}/{fixture.code}_{label}"
    directory = private_path(root, relative_directory)
    old_files = {f.path_key: f for f in previous.files.all()} if previous else {}
    excluded_keys = {str(relative_file_path(path)).casefold() for path in excluded}
    if not excluded_keys.issubset(old_files):
        raise ValidationError("Unknown excluded file.")
    if excluded_keys.intersection(uploads):
        raise ValidationError("A file cannot be excluded and replaced together.")
    inherited = {key: file for key, file in old_files.items() if key not in excluded_keys and key not in uploads}
    if not uploads and not excluded_keys:
        raise ValidationError("No design changes were supplied.")
    if not inherited and not uploads:
        raise ValidationError("At least one design file is required.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    directory.mkdir(exist_ok=False)
    created_dirs.append(directory)
    revision = FixtureRevision.objects.create(
        fixture=fixture, number=number, label=label, reason=reason,
        storage_root=str(root), relative_directory=relative_directory, created_by=actor,
    )
    if inherited:
        previous_root = allowed_root(previous.storage_root, "TOOLING_DESIGN_MOUNT")
        for key, old in inherited.items():
            source = private_path(previous_root, f"{previous.relative_directory}/{old.relative_path}")
            target = private_path(directory, old.relative_path)
            with source.open("rb") as stream:
                size, digest = copy_and_hash(stream, target)
            if size != old.size_bytes or digest != old.sha256:
                raise ValidationError("Historical file integrity check failed.")
            RevisionFile.objects.create(revision=revision, relative_path=old.relative_path,
                                        path_key=key, size_bytes=size, sha256=digest)
    for key, (relative, upload) in uploads.items():
        size, digest = copy_and_hash(upload, private_path(directory, relative))
        RevisionFile.objects.create(revision=revision, relative_path=relative, path_key=key,
                                    size_bytes=size, sha256=digest)
    record_activity(actor=actor, fixture=fixture, action="CREATED" if number == 1 else "REVISION_CREATED",
                    details={"revision": label, "reason": reason, "inherited": sorted(inherited),
                             "uploaded": sorted(path for path, _ in uploads.values()),
                             "excluded": sorted(excluded_keys)})
    return revision


def cleanup(directories):
    for directory in reversed(directories):
        shutil.rmtree(directory, ignore_errors=True)


def create_fixture(*, name, description, applications, actor, uploads):
    checked = checked_uploads(uploads)
    directories = []
    try:
        with transaction.atomic(durable=True):
            sequence, code, template = allocate_fixture_identity()
            fixture = Fixture.objects.create(sequence=sequence, code=code, revision_template=template,
                                             name=name, description=description, created_by=actor)
            FixtureApplication.objects.bulk_create([FixtureApplication(fixture=fixture, **a) for a in applications])
            write_snapshot(fixture=fixture, number=1, reason="Initial registration", actor=actor,
                           uploads=checked, previous=None, excluded=[], created_dirs=directories)
        return fixture
    except Exception:
        cleanup(directories)
        raise


def create_revision(*, fixture_id, base_revision, reason, actor, uploads, exclude_paths):
    if not reason.strip():
        raise ValidationError("Revision reason is required.")
    checked = checked_uploads(uploads)
    directories = []
    try:
        with transaction.atomic(durable=True):
            fixture = Fixture.objects.select_for_update().get(pk=fixture_id)
            require_active(fixture)
            previous = fixture.revisions.first()
            if previous is None or previous.number != base_revision:
                raise ValidationError("Current revision changed. Reload the fixture.")
            revision = write_snapshot(fixture=fixture, number=previous.number + 1, reason=reason,
                                      actor=actor, uploads=checked, previous=previous,
                                      excluded=exclude_paths, created_dirs=directories)
            fixture.save(update_fields=["updated_at"])
        return revision
    except Exception:
        cleanup(directories)
        raise


@transaction.atomic
def update_fixture(*, fixture_id, name, description, applications, actor):
    fixture = Fixture.objects.select_for_update().get(pk=fixture_id)
    require_active(fixture)
    fields = ["customer_key", "customer_name", "all_clients", "part_numbers", "station", "equipment_code"]
    before = {"name": fixture.name, "description": fixture.description,
              "applications": list(fixture.applications.order_by("pk").values(*fields))}
    after = {"name": name, "description": description, "applications": applications}
    if before != after:
        fixture.name, fixture.description = name, description
        fixture.save(update_fields=["name", "description", "updated_at"])
        fixture.applications.all().delete()
        FixtureApplication.objects.bulk_create([FixtureApplication(fixture=fixture, **a) for a in applications])
        record_activity(actor=actor, fixture=fixture, action="METADATA_UPDATED", details={"before": before, "after": after})
    return fixture
