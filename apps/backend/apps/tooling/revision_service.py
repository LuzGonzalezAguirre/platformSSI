"""Persist full immutable revision snapshots in private storage."""
import shutil
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction
from .models import Fixture, FixtureApplication, FixtureRevision, RevisionFile, ToolingSettings
from .naming import revision_label
from .services import require_active, record_activity
from .area_naming import root_identity
from .hierarchy import allocate_child_identity, lock_lineage, descendant_states
from .storage import relative_file_path
from .storage_adapter import configured_root, begin_snapshot, open_file, write_file, cleanup


def checked_uploads(uploads):
    result = {}
    for relative, upload in uploads:
        path = str(relative_file_path(relative))
        key = path.casefold()
        if key in result:
            raise ValidationError("Duplicate file path.", code="duplicate_path")
        result[key] = (path, upload)
    return result


def write_snapshot(*, fixture, number, reason, actor, uploads, previous, excluded, created_dirs, allow_empty=False):
    settings = ToolingSettings.objects.get(pk=1)
    root = None
    label = revision_label(fixture.revision_template, number)
    relative_directory = f"{fixture.code}/{fixture.code}_{label}"
    old_files = {f.path_key: f for f in previous.files.all()} if previous else {}
    excluded_keys = {str(relative_file_path(path)).casefold() for path in excluded}
    if not excluded_keys.issubset(old_files):
        raise ValidationError("Unknown excluded file.")
    if excluded_keys.intersection(uploads):
        raise ValidationError("A file cannot be excluded and replaced together.")
    inherited = {key: file for key, file in old_files.items() if key not in excluded_keys and key not in uploads}
    if not uploads and not excluded_keys and not (allow_empty and previous is None):
        raise ValidationError("No design changes were supplied.")
    if not inherited and not uploads and not allow_empty:
        raise ValidationError("At least one design file is required.")
    operation = ""
    if inherited or uploads:
        root = configured_root(settings.design_root, "design")
        operation = begin_snapshot(root, relative_directory, created_dirs)
    revision = FixtureRevision.objects.create(
        fixture=fixture, number=number, label=label, reason=reason,
        storage_root=str(root) if root is not None else "", relative_directory=relative_directory, created_by=actor,
    )
    if inherited:
        for key, old in inherited.items():
            with open_file(previous.storage_root, "design", f"{previous.relative_directory}/{old.relative_path}", old.size_bytes, old.sha256) as stream:
                size, digest = write_file(root, "design", f"{relative_directory}/{old.relative_path}", stream, operation)
            if size != old.size_bytes or digest != old.sha256:
                raise ValidationError("Historical file integrity check failed.")
            RevisionFile.objects.create(revision=revision, relative_path=old.relative_path,
                                        path_key=key, size_bytes=size, sha256=digest)
    for key, (relative, upload) in uploads.items():
        size, digest = write_file(root, "design", f"{relative_directory}/{relative}", upload, operation)
        RevisionFile.objects.create(revision=revision, relative_path=relative, path_key=key,
                                    size_bytes=size, sha256=digest)
    record_activity(actor=actor, fixture=fixture, action="CREATED" if number == 1 else "REVISION_CREATED",
                    details={"revision": label, "reason": reason, "inherited": sorted(inherited),
                             "uploaded": sorted(path for path, _ in uploads.values()),
                             "excluded": sorted(excluded_keys)})
    return revision


def create_fixture(*, name, description, applications, actor, uploads, area_id=None, grouping=False):
    checked = checked_uploads(uploads)
    directories = []
    try:
        with transaction.atomic(durable=True):
            settings = ToolingSettings.objects.select_for_update().get(pk=1)
            sequence, code, template, area, scoped = root_identity(settings, area_id, reserve=True)
            fixture = Fixture.objects.create(sequence=sequence, code=code, revision_template=template,
                                             area=area, uses_area_sequence=scoped,
                                             name=name, description=description, created_by=actor)
            FixtureApplication.objects.bulk_create([FixtureApplication(fixture=fixture, **a) for a in applications])
            write_snapshot(fixture=fixture, number=1, reason="Initial registration", actor=actor,
                           uploads=checked, previous=None, excluded=[], created_dirs=directories, allow_empty=grouping)
        return fixture
    except Exception:
        cleanup(directories)
        raise


def create_component(*, parent_id, name, description, quantity, actor, uploads, grouping=False):
    if type(quantity) is not int or not 1 <= quantity <= 2147483647:
        raise ValidationError("Quantity must be a positive integer.")
    checked = checked_uploads(uploads)
    directories = []
    try:
        with transaction.atomic(durable=True):
            settings = ToolingSettings.objects.select_for_update().get(pk=1)
            parent = lock_lineage(parent_id)
            require_active(parent)
            sequence, code, template = allocate_child_identity(parent_id, digits=settings.child_digits)
            fixture = Fixture.objects.create(parent=parent, sequence=sequence, code=code,
                revision_template=template, quantity=quantity, name=name, description=description, created_by=actor)
            write_snapshot(fixture=fixture, number=1, reason="Initial registration", actor=actor,
                uploads=checked, previous=None, excluded=[], created_dirs=directories, allow_empty=grouping)
            record_activity(actor=actor, fixture=parent, action="COMPONENT_ADDED",
                details={"component": code, "quantity": quantity})
            parent.save(update_fields=["updated_at"])
        return fixture
    except Exception:
        cleanup(directories)
        raise


@transaction.atomic
def update_component(*, fixture_id, name, description, quantity, actor):
    fixture = lock_lineage(fixture_id)
    require_active(fixture)
    if not fixture.parent_id or type(quantity) is not int or not 1 <= quantity <= 2147483647:
        raise ValidationError("Invalid component or quantity.")
    before = {field: getattr(fixture, field) for field in ("name", "description", "quantity")}
    after = {"name": name, "description": description, "quantity": quantity}
    if before != after:
        for field, value in after.items():
            setattr(fixture, field, value)
        fixture.save(update_fields=["name", "description", "quantity", "updated_at"])
        record_activity(actor=actor, fixture=fixture, action="METADATA_UPDATED", details={"before": before, "after": after})
        if before["quantity"] != quantity:
            record_activity(actor=actor, fixture=fixture.parent, action="COMPONENT_QUANTITY_UPDATED",
                details={"component": fixture.code, "before": before["quantity"], "after": quantity})
    return fixture


def create_revision(*, fixture_id, base_revision, reason, actor, uploads, exclude_paths):
    if not reason.strip():
        raise ValidationError("Revision reason is required.")
    checked = checked_uploads(uploads)
    directories = []
    try:
        with transaction.atomic(durable=True):
            fixture = lock_lineage(fixture_id)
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
    fixture = lock_lineage(fixture_id)
    require_active(fixture)
    if fixture.parent_id:
        raise ValidationError("Component applications are inherited from the root.")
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
        if before["applications"] != applications:
            from .models import ToolingAuditLog
            ToolingAuditLog.objects.bulk_create([
                ToolingAuditLog(actor=actor, fixture_id=pk, action="INHERITED_APPLICATIONS_UPDATED",
                    details={"ancestor": fixture.code, "before": {"applications": before["applications"]}, "after": {"applications": applications}})
                for pk in descendant_states(fixture)
            ])
    return fixture
