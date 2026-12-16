"""Export a consistent, active assembly snapshot without modifying stored designs."""
import hashlib
import tempfile
import zipfile
from io import BytesIO
from dataclasses import dataclass
from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from .models import Fixture, FixtureRevision
from .hierarchy import lock_lineage, effectively_active
from .naming import safe_component
from .storage import relative_file_path
from .storage_adapter import open_file
from .services import record_activity


@dataclass
class ExportNode:
    fixture: Fixture
    revision: FixtureRevision
    level: int
    parent_code: str
    quantity: int
    total: int
    folder: str


def snapshot(fixture):
    """Caller holds the root lock; all application writes acquire it first."""
    result = []
    stack = [(fixture, 0, "", 1, 1, "")]
    seen = set()
    while stack:
        node, level, parent_code, quantity, total, prefix = stack.pop()
        if node.pk in seen:
            raise ValidationError("Invalid assembly hierarchy.")
        seen.add(node.pk)
        if not node.is_active:
            continue
        revision = node.revisions.prefetch_related("files").first()
        if revision is None:
            raise ValidationError("An active assembly node has no revision.")
        name = safe_component(f"{node.code}_{revision.label}")
        folder = prefix + name
        result.append(ExportNode(node, revision, level, parent_code, quantity, total, folder))
        children = list(Fixture.objects.filter(parent=node, is_active=True).order_by("sequence", "pk"))
        for child in reversed(children):
            stack.append((child, level + 1, node.code, child.quantity, total * child.quantity, folder + "/"))
    return result


def validate_layout(nodes):
    """Keep native paths intact and reject ambiguous Windows extraction paths."""
    folders = set()
    files = set()
    node_folders = {node.folder.casefold() for node in nodes}
    for node in nodes:
        key = node.folder.casefold()
        if key in folders:
            raise ValidationError("Duplicate assembly folder.")
        folders.add(key)
    for node in nodes:
        for file in node.revision.files.all():
            relative = relative_file_path(file.relative_path)
            prefix = node.folder.casefold()
            for part in relative.parts[:-1]:
                prefix += "/" + part.casefold()
                if prefix in files or prefix in node_folders:
                    raise ValidationError("Design path conflicts with another assembly folder or file.")
                folders.add(prefix)
            key = node.folder.casefold() + "/" + str(relative).casefold()
            if key in folders or key in files:
                raise ValidationError("Design path conflicts with another assembly folder or file.")
            files.add(key)


def workbook_bytes(nodes):
    book = Workbook()
    sheet = book.active
    sheet.title = "BOM"
    sheet.append(["Level", "Code", "Parent code", "Name", "Description", "Revision", "Qty per parent", "Total qty", "Design files", "ZIP folder"])
    for node in nodes:
        # Excel has 15 digits of integer precision. Preserve larger exact totals as text.
        total = node.total if node.total < 10**15 else str(node.total)
        sheet.append([node.level, node.fixture.code, node.parent_code, node.fixture.name,
                      node.fixture.description, node.revision.label, node.quantity, total,
                      len(node.revision.files.all()), node.folder])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # never interpret user-entered descriptions as formulas
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="23435B")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 30
    for i, width in enumerate([10, 30, 30, 32, 55, 15, 18, 16, 16, 65], 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def write_design(archive, node, file):
    path = str(relative_file_path(file.relative_path))
    source_path = f"{node.revision.relative_directory}/{path}"
    digest = hashlib.sha256()
    size = 0
    with open_file(node.revision.storage_root, "design", source_path, file.size_bytes, file.sha256) as source:
        with archive.open(f"{node.folder}/{path}", "w", force_zip64=True) as target:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
                target.write(chunk)
    if size != file.size_bytes or digest.hexdigest() != file.sha256:
        raise OSError("Assembly design file integrity check failed.")


def export_assembly(fixture_id, actor):
    """Return temporary ZIP and filename. Failure closes the stream and rolls back audit."""
    stream = tempfile.TemporaryFile()
    try:
        with transaction.atomic():
            fixture = lock_lineage(fixture_id)
            if not effectively_active(fixture):
                raise ValidationError("Assembly is inactive or blocked.", code="fixture_inactive")
            nodes = snapshot(fixture)
            validate_layout(nodes)
            file_count = 0
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                for node in nodes:
                    archive.writestr(node.folder + "/", b"")
                    for file in node.revision.files.all():
                        write_design(archive, node, file)
                        file_count += 1
                archive.writestr("BOM.xlsx", workbook_bytes(nodes))
            record_activity(actor=actor, fixture=fixture, action="ASSEMBLY_DOWNLOADED",
                details={"revision": nodes[0].revision.label, "nodes": len(nodes), "files": file_count,
                         "revisions": [{"code": n.fixture.code, "revision": n.revision.label} for n in nodes]})
            filename = f"{nodes[0].folder}_assembly.zip"
        stream.seek(0)
        return stream, filename
    except BaseException:
        stream.close()
        raise
