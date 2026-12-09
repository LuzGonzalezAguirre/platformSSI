# Tooling assembly management — Phase 1

Schema foundation only. Existing fixtures migrate as roots (quantity 1, global sequence scope); existing codes, storage paths, revisions and applications are unchanged. The existing V1 API remains the only public write interface until later phases.

- Fixture is a self-referencing tree; parent is immutable in normal model saves. Direct SQL, QuerySet.update and bulk operations bypass model validation and must not be used to mutate identity. Future write services must only attach new nodes to existing parents.
- sequence is the local ordinal: global roots, area-scoped roots, or children of one immediate parent. last_child_sequence is the parent's high-water mark. ToolingArea.last_value is reserved for phase 2.
- area is optional on roots for V1 compatibility. Children inherit their root's area and applications; do not duplicate them. uses_area_sequence separates global numbering from area assignment.
- Unique constraints cover case-insensitive codes and the three sequence scopes. Positive quantities, root quantity 1 and self-parent prevention are enforced in the database.
- The child allocator locks its parent and must run in the same transaction as registration. The hierarchy helper detects cycles and calculates effective activation. Later API services must enforce ancestor locking and authorization for all writes/downloads; these are not implemented in phase 1.
- No new storage layout, empty-design registration, area settings UI, BOM or component API is enabled yet.
- Migration 0002 is additive except for replacing the global sequence unique constraint with scoped constraints. Do not reverse it after creating scoped duplicate sequence values without a data migration.
