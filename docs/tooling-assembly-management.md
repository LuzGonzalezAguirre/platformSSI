# Tooling assembly management

## Scope

Tooling Manager manages root fixtures, nested components and independent design revisions. The catalog lists root fixtures; a search matching a descendant returns its root. Assembly Structure provides the hierarchy, effective status, current revision, search, expand/collapse, breadcrumbs and individual design downloads. The New Fixture form supports files, folders and reference images. Reference images are saved separately after registration; a failed image upload can be retried without registering another fixture.

## Identity and hierarchy

Existing fixtures remain roots with quantity 1, their original codes, storage paths, applications and revisions. Roots may use global, area or combined naming, configured under Administration. Area mappings originate from the Q-Wall business-unit catalog; each mapping has its own unique prefix and counter. Global naming retains the global counter. Preview does not reserve identities. Codes are allocated at registration, are case-insensitively unique and are never reused by deactivation.

A component has exactly one immediate parent, its own sequence, code, positive quantity, metadata and revisions. It inherits the root application and area. The child code uses the parent code and a padded local sequence. A root's quantity is always 1. Changing a naming template or prefix does not rename previously registered fixtures. Identity, parent and ownership are immutable in the normal write APIs; do not mutate them through direct SQL, bulk operations or QuerySet.update.

A grouping node may be registered with no design files and later receive a design through a new revision. Revision snapshots are independent; an unchanged inherited file is copied from the previous revision and verified against its recorded integrity metadata. A component's quantity is relative to its immediate parent. The tree blocks changes and downloads when the node or any ancestor is inactive. Reactivating an ancestor preserves the descendants' independent activation flags. There is no hard-delete endpoint.

## Storage and downloads

Design snapshots retain the stored layout `<code>/<code>_<revision>/<native-relative-path>`. Reference images use the separately configured image root. Network shares are accessed through the tooling storage proxy where configured; do not move historical storage directories or rewrite their recorded paths.

Individual design ZIPs contain the selected fixture revision's own files. Assembly ZIPs use the latest revision of every effectively active node in the selected subtree, preserve the relative paths of native design files, and exclude inactive branches. The ZIP contains `BOM.xlsx` at its root and nested `<code>_<revision>` directories, with no additional Design or Components wrappers. The BOM lists level, code, parent code, name, description, revision, quantity per parent, total quantity, design-file count and ZIP folder. Quantities are relative to the selected assembly root. Grouping-only nodes remain represented in the BOM.

Export validates path collisions and file integrity. A failed export does not record a successful download. Large assemblies generate a temporary ZIP while holding the root lock; verify server disk space and allow sufficient time when exporting large design sets.

## Access control

| Operation | Permission |
| --- | --- |
| Catalog, fixture details, component tree, previews, activity, image content, individual and assembly downloads | tooling.view |
| Create root fixture or component | tooling.create |
| Edit metadata, create revision, activate/deactivate, upload/remove reference images | tooling.edit |
| Naming, area mapping, storage configuration and diagnostics | administration.edit |

Users registering a fixture with reference images need both create and edit permissions. Read-only users must not be able to change records. The backend enforces permissions independently of frontend controls and rejects hard deletes. Activity history records registration, revisions, metadata and quantity changes, inherited application changes, activation changes, configuration changes and downloads.

## Migrations and release

The tooling migrations are applied in this order:

- 0002_assembly_foundation: parent links, areas, quantities and scoped counters; replaces global sequence uniqueness with scoped constraints and adds case-insensitive code uniqueness.
- 0003_naming_configuration: global/area/combined naming modes, templates and child sequence width.
- 0004_area_qwall_link: unique optional Q-Wall business-unit mapping.

Before deploying to production, back up PostgreSQL and the design/reference-image shares. For an installation still on 0001, check for case-insensitive duplicate fixture codes and non-positive sequence values before applying 0002. Preserve storage credentials and paths; no existing fixture files are moved by these migrations. Do not reverse 0002 after creating scoped duplicate sequence values without a data migration.

## Release validation

Run from the local repository with the development containers running:

```powershell
docker compose exec backend python manage.py showmigrations tooling
docker compose exec backend python manage.py makemigrations tooling --check --dry-run
docker compose exec backend python manage.py check
docker compose exec backend python manage.py test apps/tooling --top-level-directory /app
docker compose exec frontend npm run build
```

The explicit test discovery root is required because `apps` is a namespace package without `__init__.py`.

If migrations are pending, apply them in the local development database before manual validation. The Django test suite uses a separate test database; never point it at a production database.

Manual acceptance checklist (test data only):

1. Open an existing fixture and confirm its old revision and images still download.
2. Check naming preview and area mappings; register a root with applications, design files and reference images. Confirm the assigned code and activity history.
3. Add a component and a nested component with positive quantities. Check inherited applications, tree search, breadcrumbs, and individual download.
4. Create a new component revision with one replaced file and one inherited file. Verify both revisions remain independently accessible.
5. Download an assembly ZIP and confirm BOM quantities, latest revisions, directory layout and native file paths.
6. Deactivate a branch, verify its descendants are blocked and excluded from the active assembly, then reactivate the branch and check original flags.
7. Verify read-only, create/edit and administration permissions with appropriate test users.
8. Validate New Fixture layout, aligned reference-image controls, and the catalog without KPI cards.

Do not merge or deploy on the basis of static review alone; record the local test/build results and manual acceptance before release.
