# Registro de deuda técnica

## Propósito

Este documento consolida hallazgos detectados durante la documentación AS-IS.

No significa que todos deban corregirse en el mismo cambio.

La prioridad considera impacto potencial sobre seguridad, disponibilidad, mantenibilidad y consistencia de datos.

## Prioridad crítica

### SEC-001 - Retirar y rotar secretos versionados

**Prioridad:** Crítica  
**Estado:** Mitigada; rotación operativa pendiente.

Se detectaron credenciales, tokens y valores de conexión funcionales definidos en archivos versionados de configuración, Docker Compose y Q-Wall Proxy.

Cambios aplicados:

- los secretos activos fueron retirados de `docker-compose.yml`, settings de Django y Q-Wall Proxy;
- PostgreSQL, Redis, Plex Proxy, Q-Wall Proxy, Django y la conexión CCS reciben los valores desde variables de entorno;
- `QWALL_DB_CONN_STR` también fue externalizada aunque utilice Windows Integrated Security;
- se agregó `.env.example` únicamente con placeholders y valores no sensibles;
- `.env` continúa excluido por Git;
- Django y Q-Wall Proxy fallan al iniciar si falta un secreto obligatorio;
- Q-Wall Proxy carga el `.env` de la raíz cuando se ejecuta directamente en Windows;
- se agregó secret scanning en CI mediante Gitleaks;
- se reforzó el rechazo de valores obligatorios vacíos y placeholders en Django y Q-Wall Proxy, con pruebas;
- se completó `.env.example` para integraciones opcionales y se excluyeron variantes `.env.*` del repositorio;
- se documentó el procedimiento de rotación y validación en [SEC-001 — Rotación de secretos](operations/secret-rotation.md).

Pendiente para cierre completo:

- rotar los tokens y credenciales que estuvieron versionados anteriormente;
- actualizar los valores reales en el `.env` del servidor y en cualquier sistema externo que comparta esos secretos;
- considerar limpieza de historial únicamente después de coordinar la rotación, porque los valores anteriores continúan presentes en commits históricos.

Mientras los valores históricos sigan siendo válidos, SEC-001 no debe marcarse como cerrada.

### SEC-002 - Aplicar RBAC real a endpoints administrativos

**Prioridad:** Crítica  
**Estado:** Resuelta el 06-Oct-2026.

Se aplicó enforcement backend de `administration.view/create/edit/delete` sobre los endpoints administrativos de Users, Roles, Permissions, overrides y Audit.

Reglas aplicadas:

- lectura de usuarios, roles, permisos, overrides y auditoría: `administration.view`;
- creación de usuarios y roles custom: `administration.create`;
- edición de usuarios, reset de contraseña, activar/desactivar, edición de roles, asignación de roles y overrides: `administration.edit`;
- eliminación de roles custom: `administration.delete`;
- `GET /permissions/me/` permanece disponible para cualquier usuario autenticado porque representa sus propios permisos efectivos.

La autorización se resuelve con `PermissionService`, por lo que respeta unión de roles, grants/revokes individuales y el bypass total de superuser.

Se añadieron pruebas positivas y negativas que cubren usuario autenticado sin permisos, Plant Manager con lectura administrativa, MES Admin, superuser, mutaciones de usuario, Audit, catálogo de permisos y protección de roles de sistema.

La visibilidad del frontend continúa siendo una capa de UX; la autoridad de seguridad está ahora en backend.

## Prioridad alta

### SEC-003 - Restringir escritura de Downtime Assignments

**Prioridad:** Alta  
**Estado:** Resuelta el 06-Oct-2026.

`DowntimeAssignmentsView` aplica ahora una política RBAC explícita:

- GET/HEAD/OPTIONS: requiere `quality.view`;
- PUT: únicamente usuarios con rol `admin`, `quality_engineer` o `supervisor`;
- superuser conserva acceso de escritura aunque no tenga uno de esos roles.

La validación se realiza en backend mediante `CanWriteDowntimeAssignments`. La UI no se considera autoridad de seguridad.

Se agregaron pruebas de endpoint para:

- lectura con un rol autenticado no privilegiado;
- denegación de escritura para `operator`;
- escritura permitida para `quality_engineer`;
- escritura permitida para `supervisor`;
- escritura permitida para `admin`;
- escritura permitida para superuser sin rol.

### SEC-004 - Unificar autorización en Quality

**Prioridad:** Alta  
**Estado:** Resuelta el 06-Oct-2026.

Se definió una política común para el dominio Quality basada en permisos efectivos:

- lectura: `quality.view`;
- creación: `quality.create`;
- edición: `quality.edit`;
- eliminación: `quality.delete`.

La política se centraliza en `QualityModulePermission` y se aplica al registrar rutas mediante `quality_view()`.

Se retiró la dependencia de listas de roles fijas en Q-Wall Settings, Scan Rules, COGP, Incoming SLA y Problem Control Settings. Estas áreas consultan ahora `PermissionService`, por lo que funcionan también con roles custom y overrides individuales.

Excepciones documentadas:

- aprobaciones de Problem Control mantienen autorización por usuario asignado;
- Downtime Assignments mantiene escritura limitada a `admin`, `quality_engineer`, `supervisor` o superuser;
- filtros por Business Unit continúan aplicándose como restricción adicional de datos.

Los POST cuya semántica no es creación tienen mapping explícito, incluyendo refresh, lookup y transiciones de workflow.

Se agregó cobertura automática para lectura, creación, edición, eliminación, grant/revoke individual y excepciones.

### SEC-005 - Unificar autorización en Production

**Prioridad:** Alta  
**Estado:** Resuelta el 06-Oct-2026.

Se definió una política común para el dominio Production basada en permisos efectivos:

- lectura: `production.view`;
- creación: `production.create`;
- edición: `production.edit`;
- eliminación: `production.delete`.

La política se centraliza en `ProductionModulePermission` y se aplica al registrar rutas mediante `production_view()`.

Se cubren Targets, WIP, OEE, Safety, asistencia, empleados, productividad, Ops Report, exportaciones, CCS Attendance y Ley Silla.

Los POST cuya semántica no coincide con creación tienen mapping explícito. Entre ellos, KPIs y charts de CCS/Ley Silla requieren `production.view`, mientras Attendance, Targets, WIP, OEE y reactivaciones requieren `production.edit`.

Safety quedó alineado con la misma matriz, eliminando la inconsistencia funcional donde algunos GET requerían permisos de escritura.

Se agregó cobertura automática para lectura, edición, eliminación, grants/revokes y endpoints CCS con semántica especial.

### SEC-006 - Corregir permisos class-level de Safety

**Prioridad:** Alta  
**Estado:** Resuelta el 06-Oct-2026.

Safety dejó de depender de permisos class-level que aplicaban una sola acción a todos los métodos HTTP.

La política actual se define por método al registrar las rutas:

- `GET /safety/settings/`: `production.view`;
- `PATCH /safety/settings/`: `production.edit`;
- `GET /safety/incidents/`: `production.view`;
- `POST /safety/incidents/`: `production.create`;
- `PATCH /safety/incidents/{id}/`: `production.edit`;
- `GET /safety/counter-history/`: `production.view`.

Este cambio forma parte de la política común de SEC-005, pero SEC-006 se valida además con pruebas específicas de `view`, `create` y `edit` sobre endpoints Safety.

### SEC-007 - Revisar segmentación por BU en Maintenance

**Prioridad:** Alta  
**Estado:** Resuelta el 06-Oct-2026.

Se unificó la segmentación de Business Unit en Maintenance Overview.

Los endpoints de KPIs, downtime reasons, detail, downtime by month, OEE trend y OEE live construyen ahora el mismo `FilterContext` y lo restringen mediante `get_allowed_bu_for_user()`.

Work Requests y Down Equipment continúan utilizando el mismo resolver.

Para evitar agregados de planta completa después del scope, el Plex proxy expone contexto por workcenter en KPIs, downtime y OEE. platformSSI clasifica las filas mediante `resolve_maintenance_bu()`, filtra primero y recalcula después los totales de KPI y OEE.

El OEE manual diario se considera global de planta y solo se utiliza cuando el scope efectivo contiene todas las BUs; un scope parcial usa OEE Plex segmentado.

Se añadieron pruebas que verifican:

- propagación del scope efectivo a reasons, detail y OEE trend;
- intersección entre BU solicitada y BU permitida;
- exclusión de otra BU en downtime reasons;
- recálculo de OEE después del filtro;
- recálculo de KPI después del filtro.

La política de visibilidad por BU permanece centralizada en `get_allowed_bu_for_user()`. Por definición de negocio, todos los usuarios autenticados tienen acceso a todas las BUs; el resolver se conserva como punto único de esa regla.

### SEC-008 - Implementar restricción real por Business Unit

**Prioridad:** Alta  
**Estado:** Cerrada por definición de negocio el 06-Oct-2026.

Después de revisar el requerimiento funcional se determinó que no debe existir segmentación de visibilidad por Business Unit.

La política oficial es:

- todos los usuarios autenticados pueden ver todas las BUs;
- el rol del usuario no reduce el catálogo visible;
- departamento y permisos de módulo tampoco reducen la visibilidad por BU;
- los parámetros `bu` en endpoints son filtros funcionales, no controles de autorización.

`get_allowed_bu_for_user()` continúa siendo el resolver central y devuelve explícitamente `ALL_BU_CODES`.

Se retiraron los comentarios que presentaban esta conducta como un TODO o una restricción pendiente y se añadieron pruebas para bloquear regresiones por rol, incluidos roles estándar, roles custom y usuarios sin un rol legacy definido.

No debe implementarse una matriz usuario/rol -> BU salvo que la regla de negocio cambie formalmente.

### Tracebacks y detalles internos desde Q-Wall Proxy

Algunos handlers devuelven el traceback completo dentro del detalle HTTP.

Esto puede revelar SQL e infraestructura.

Los detalles deben quedar en log interno y la respuesta debe ser controlada.

### Runtime de desarrollo

Django usa `runserver` y frontend usa Vite dev server.

Para producción debe existir un runtime explícito y endurecido.

### Scripts de arranque ambiguos

Los `.bat` versionados contienen sintaxis de PowerShell que parece generar archivos Batch.

Debe definirse un único formato ejecutable y probarse desde cero en un host limpio.

### Backup y restore no documentados/automatizados

El repositorio no contiene un procedimiento reproducible para PostgreSQL, media ni dependencias CCS.

Antes de considerar recuperación operativa, backup y restore deben probarse.

### Observabilidad insuficiente

No existe infraestructura de métricas, trazas o alertas centralizadas.

Los fallos de proxies, Celery y jobs semanales deberían ser detectables sin revisar manualmente consolas.

## Prioridad media

### SEC-010 - Eliminar rol admin hardcodeado del Sidebar

**Prioridad:** Media  
**Estado:** Resuelta el 06-Oct-2026.

Se eliminó el prop `userRole` del Sidebar y el valor hardcodeado `admin` de `AppShell`.

La navegación dejó de utilizar `allowedRoles` y la taxonomía legacy de roles frontend.

La visibilidad se calcula con los permisos efectivos entregados por backend:

- cada sección declara su módulo;
- la sección requiere `module.view`;
- cada item hereda `view` salvo que declare `requiredAction`;
- Q-Wall Settings requiere `quality.edit`.

La política se centraliza en `filterSectionsByPermissions()`, reutilizada por `useSidebar`.

Se agregó una prueba automatizada de navegación que valida:

- lectura de módulo con `view`;
- ocultamiento de items `edit` para usuarios read-only;
- visualización de items `edit` cuando existe ese permiso;
- ocultamiento completo de secciones sin `view`;
- visibilidad de Administration basada en `administration.view`, no en nombre de rol.

Los roles reales continúan formando parte del usuario, pero ya no constituyen una segunda autoridad de navegación.

### SEC-009 - Agregar guards de permiso en rutas frontend

**Prioridad:** Media  
**Estado:** Resuelta el 06-Oct-2026.

Se agregó `PermissionRoute` en `App.tsx` utilizando `authStore.hasPermission(module, action)`.

Las rutas de Production, Quality, Maintenance, Warehouse y Administration ahora validan el permiso de módulo antes de montar la página.

Operational Panel utiliza `production.view`.

Las rutas con intención explícita de modificación usan permisos más específicos:

- creación de Problem Control: `quality.create`;
- edición de Problem Control: `quality.edit`;
- Q-Wall Settings: `quality.edit`;
- COGP Mapping: `quality.edit`;
- Downtime Settings: `quality.edit`.

Problem Control Approval conserva `quality.view` en frontend porque la autorización fina depende del usuario asignado y permanece en backend.

Dashboard raíz, Profile y Settings general continúan siendo rutas autenticadas sin permiso de módulo específico.

El guard frontend es únicamente una protección de UX contra navegación manual a rutas no visibles. El backend continúa siendo la autoridad de seguridad.

### SEC-014 - Revisar protección del módulo Warehouse

**Prioridad:** Media  
**Estado:** Resuelta en código; requiere validación y aplicación de la migración en cada ambiente.

Se aplica `WarehouseModulePermission` a todas las vistas de Warehouse, incluidas Demand, CTB, BOM, revisiones, Revenue Forecast, Shipping Revenue, Delivery Performance, acciones OTD, Shelf Life y Storage Utilization.

- GET/HEAD/OPTIONS: `warehouse.view`.
- POST: `warehouse.create`.
- PATCH/PUT: `warehouse.edit`.
- DELETE: `warehouse.delete`.
- PATCH de Storage que cambia el número de niveles requiere además el permiso de creación o eliminación de las ubicaciones afectadas.

Por decisión de negocio, Supervisor e Inventory Engineer mantienen la capacidad de eliminar: se añade `warehouse.delete` a sus roles de sistema en el seed y en una migración de datos idempotente. Los roles custom y overrides continúan bajo `PermissionService`; edit no implica delete. Se ajustó la disponibilidad de controles de acción del frontend al permiso efectivo, sin cambios de cálculos ni diseño.

Se añadieron pruebas positivas/negativas de los endpoints, CRUD, roles, grants/revokes, superuser, niveles y migración. Ver [matriz y detalles de Warehouse](modules/warehouse.md).

### Contratos divergentes en PermissionsService

Parte del cliente frontend de permisos no coincide con la API backend actual.

Ejemplos:

- `getChoices` solicita `/permissions/choices/`, mientras el backend publica el catálogo en `/permissions/`;
- `getRolePermissions` tipa una lista de permisos, pero el backend devuelve un objeto de rol;
- `setUserOverride` no envía el campo `action` ni `permission_key` esperados por backend;
- `removeUserOverride` utiliza DELETE, mientras el backend implementa la eliminación como POST con `action="remove_override"`.

La matriz activa de Roles no depende de esos métodos, pero deben corregirse antes de implementar administración de overrides o reutilizar esas funciones.

### Generalización incompleta del centro de notificaciones

El modelo backend de notificaciones es genérico, pero la presentación frontend continúa acoplada al caso de Problem Control.

Hallazgos:

- el backend soporta `scope=unread`, pero la UI solo expone `all` y `pending`;
- cuando `metadata.step` no existe, el frontend muestra "Problem Control" aunque `module` pudiera pertenecer a otro dominio;
- los textos persistidos por `NotificationService` se generan en inglés y no cambian con el idioma del usuario;
- no existe una política de retención o purge de `core_notification`.

Antes de ampliar el módulo a otros dominios conviene desacoplar la presentación de Problem Control y definir una política de lifecycle histórico.

### Profile contiene capacidades visuales no respaldadas o incompletas

La pantalla de Profile presenta o prepara elementos que no corresponden todavía a una capacidad completa.

Hallazgos:

- "Active Sessions" muestra una sola sesión de forma estática y no existe API de sesiones/dispositivos;
- se calculan permisos y existen estilos/componentes asociados, pero la lista no se renderiza;
- `UserSerializer.requires_email` devuelve `bool(email)`, por lo que el nombre no representa la regla de obligatoriedad por rol;
- el catálogo de timezone vive hardcodeado en frontend;
- `preferred_theme` se guarda tanto en backend como en `mes_theme`, creando dos fuentes que deben mantenerse sincronizadas.

La UI debe representar únicamente datos reales o marcar explícitamente placeholders, y los contratos de preferencia deben tener una fuente de verdad definida.

### API URL frontend hardcodeada

El cliente compartido define localhost en código aunque Compose suministra una variable Vite.

Debe leerse configuración de ambiente.

### Contratos de Auth inconsistentes

El flujo de autenticación presenta dos diferencias de contrato relevantes.

`MeView.patch` usa `UserSerializer` como serializer de escritura y expone un conjunto más amplio de campos que `ProfileUpdateSerializer`, incluyendo metadata de cuenta como `plant`, `job_title` e `is_active`.

Además, `ROTATE_REFRESH_TOKENS=True` está configurado, pero el endpoint custom de refresh devuelve únicamente un access token y no implementa la rotación estándar de Simple JWT.

Acción recomendada:

- retirar o restringir PATCH de `/auth/me/` a los mismos campos de Profile;
- definir si refresh tokens deben rotarse realmente;
- alinear settings, endpoint y frontend con una sola política de sesión.

### Refresh token sin renovación automática

Se almacena refresh token, pero el interceptor no intenta renovar access token.

Definir una política única de sesión.

### Implementaciones duplicadas de Attendance / Chairs

Los paquetes SSI paralelos no están conectados y además contienen referencias faltantes.

La función activa vive bajo Production.

Debe elegirse una implementación canónica.

### Métodos duplicados en Production

Se detectaron definiciones repetidas de:

- `CcsAttendanceDailyView`;
- `AttendancePolicy.resolve_hours`;
- `OpsDailyPDFExportView.get`.

Python utiliza la última definición, pero esto genera ambigüedad y riesgo de modificar una versión inactiva.

### Método Q-Wall Repository duplicado

`get_part_numbers` aparece dos veces.

Debe mantenerse una sola implementación.

### Semántica de include_test

En Q-Wall, `include_test=true` selecciona únicamente pruebas.

El nombre sugiere que las incluiría junto con producción.

Renombrar o cambiar contrato explícitamente.

### Contrato CTB incompleto

El frontend espera metadata de revisión activa que el serializer backend no declara.

Alinear DTO backend/frontend.

### Rechazo Problem Control: comentario versus código

El comentario de aprobación final sugiere conservar aprobaciones previas, pero el código de rechazo las limpia.

La regla de negocio debe decidirse y reflejarse igual en código, tests y documentación.

### Contrato parcial del chatbot Q-Wall

El chatbot declara capacidades configurables que no están completas de extremo a extremo.

Hallazgos:

- `ChatbotQuestionTemplate.required_filters` no es la fuente utilizada por el runtime; el servicio consulta `intent.required_filters`;
- `media_list` existe en modelos y DTO, pero el widget no renderiza `media`;
- el fixture versionado contiene texto español con problemas de encoding y una referencia fija de `created_by`.

Antes de ampliar el chatbot conviene alinear el contrato, agregar tests y reemplazar el fixture por un mecanismo portable de seed.

### Semántica y configuración de Operational Panel

El dashboard transversal mezcla reglas configurables y reglas hardcodeadas.

Hallazgos:

- MTTR y MTBF leen targets configurados, mientras Yield FPY, OEE, completion de WR, backlog y scrap usan umbrales locales;
- en modo rango, un OEE persistido del último día tiene prioridad sobre el OEE live del rango aunque la tarjeta se etiqueta con el periodo completo;
- Producción solo renderiza Volvo, Cummins y TULC aunque el contrato de Daily Summary admite BUs dinámicas;
- el KPI usa `wr.kpis.backlog`, pero el subtítulo español lo describe como Work Requests vencidas;
- los colores de status de WR dependen de coincidencias de texto;
- fallos HTTP se representan igual que ausencia real de datos.

Conviene normalizar la semántica de periodo, centralizar targets, distinguir errores de datos vacíos y eliminar dependencias de labels para reglas visuales.

### Action Tracker URL hardcodeada en proxy

Existe configuración para Action Tracker, pero el endpoint de referencias construye links con un host fijo.

Usar configuración.

### Main Q-Wall Proxy monolítico

El archivo principal agrupa Q-Wall, attendance, chairs, settings, outboxes, Action Tracker y lot sampling.

Dividir por routers/repositories.

### SQL inline en proxy

Mover queries complejas a repositories facilita pruebas y manejo de conexión.

## Prioridad baja o limpieza

### Duplicate maintenance URL include

El prefijo Maintenance aparece dos veces en `config/urls.py`.

Eliminar duplicado para evitar confusión.

### requirements.txt raíz del backend

El archivo no representa la definición completa de dependencias y contiene entradas redundantes.

Definir una única convención de requirements.

### Archivos históricos Quality

Existen backups y archivos old dentro del paquete activo.

Moverlos fuera del runtime o eliminarlos una vez confirmado que no se necesitan.

### Árbol backend dentro del frontend

Existe scaffolding vacío de backend bajo `apps/frontend/src/apps/backend`.

Eliminarlo si no tiene propósito.

### Componentes Maintenance vacíos

Se observaron archivos de componentes sin implementación dentro de Work Requests.

Eliminar o implementar para evitar falsas señales de funcionalidad.

### Nombre de archivo Problem List

`ProlemListPage.tsx` contiene un typo.

No afecta el runtime mientras imports coincidan, pero reduce claridad.

## Mejoras de ingeniería recomendadas

Después de atender seguridad, los siguientes bloques aportarían mayor estabilidad:

1. suite de tests de contratos proxy;
2. CI con build y tests;
3. healthchecks de servicios;
4. structured logging;
5. métricas de Celery y proxies;
6. documentación OpenAPI consolidada;
7. configuración por ambiente;
8. tests de autorización por endpoint;
9. limpieza de código inactivo.

## Regla de seguimiento

Cuando una deuda se corrija:

- el mismo PR debe actualizar este documento;
- debe eliminarse o marcarse como resuelta;
- si cambia arquitectura o contrato, actualizar además el documento del módulo correspondiente.
