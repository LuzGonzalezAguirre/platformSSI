# Tooling Manager — implementation foundation

Work in progress. Do not deploy as a complete feature yet.

- Independent module, engineering access through existing RBAC; settings restricted to administrators.
- Global immutable fixture code: `fix_SSI_001`; revision starts at `rev.1`.
- Configurable constant/sequence and revision templates. Keep existing fixture codes and revision templates stable.
- Multiple applications per fixture: existing Q-Wall BU and optional checklist of PNs, All Clients, optional station and equipment code per application.
- Required name, description and design files; optional multiple reference images at fixture level.
- Latest successfully saved revision is current. No approval. New revision requires reason and inherits previous files; keep, replace, exclude or add without mutating history.
- Preserve original file names and relative directory structure; arbitrary design extensions as private attachments, individual and ZIP downloads.
- Inactive fixtures are read-only with design downloads blocked until reactivation. No reason required to change state. No hard deletion.
- Metadata and image changes audited without design revision increment. Record creator and actor for each action.
- Private design and image mounts must be configured separately per environment. Never use public MEDIA_URL. Do not commit corporate UNC paths or credentials to the repository.
- EN/ES translations and current light/dark styles.

## Foundation status

Models and restricted naming/path helpers introduced first. Application registration, migrations, transactional revision services, private endpoints, catalog integration, RBAC and UI must be completed and tested before deployment. Network access and ACLs require verification on the deployment host.
