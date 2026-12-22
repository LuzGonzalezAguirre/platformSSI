# SEC-001 — Rotación de secretos de platformSSI

Estado: configuración externalizada; rotación operativa pendiente. Este procedimiento no implica que haya ocurrido una rotación.

## Inventario (solo nombres)

| Valor | Consumidores / autoridad que debe rotarlo |
| --- | --- |
| POSTGRES_PASSWORD | PostgreSQL (rol existente), Docker Compose, Django, Celery |
| REDIS_PASSWORD | Redis requirepass, URL Redis de Django, worker y beat |
| DJANGO_SECRET_KEY | Django y firma de sesiones/JWT; avisar que se requerirá iniciar sesión otra vez |
| PLEX_PROXY_SECRET | Plex proxy externo al repositorio y sus consumidores backend/worker/beat |
| QWALL_PROXY_TOKEN | Q-Wall proxy Windows y consumidores Django/Celery; coordinar otros clientes si existen |
| QWALL_DB_CONN_STR | Conexión CCS; si usa autenticación integrada no contiene contraseña SQL que rotar. Si incluye credenciales, coordinar con DBA/IT |
| ACTION_TRACKER_BOT_PASSWORD | Cuenta del bot y consumidores; coordinar su propietario si está habilitado |

También verificar que TOKEN de Tooling, webhooks Teams y cualquier otra credencial del entorno sean únicos por ambiente, no estén versionados y no reutilicen valores expuestos. Rotarlos si existe exposición o reutilización. El nombre de una variable o un servidor no implica por sí mismo que una credencial esté expuesta.

## Preparación (local primero; producción con ventana aprobada)

- Identificar consumidores, servicios Windows y fuentes reales de variables: .env raíz, .env del proxy externo de Plex, proceso/servicio Windows y .env propio de Tooling. Las variables del proceso pueden prevalecer sobre archivos.
- Verificar que el backup de PostgreSQL y el procedimiento de restauración funcionen. Proteger el backup y cualquier configuración anterior fuera del repositorio, con permisos restringidos; no adjuntar valores a tickets ni al chat.
- Generar secretos distintos por ambiente y servicio con un CSPRNG o gestor de secretos. Para contraseñas interpoladas en URL de Compose, usar caracteres URL-safe (por ejemplo, base64url sin relleno).
- Revisar las claves de ambiente sin imprimir los valores. No ejecutar docker compose config sin --quiet ni volcar env/inspect/logs que incluyan tokens.
- Acordar una ventana, detener temporalmente backend, worker y beat y parar los procesos proxy afectados antes de cambiar las credenciales compartidas. Evaluar las colas Redis (drenar/registrar trabajo pendiente) y suspender alertas según necesidades del sitio. No borrar volúmenes.

Preflight desde la raíz, antes de detener servicios:

```powershell
git check-ignore .env
git status --short
docker compose config --quiet
docker compose ps
```

## Rotar y aplicar

Durante la ventana aprobada, detener consumidores antes de rotar (no ejecutar si aún hay tareas que deban concluir):

```powershell
docker compose stop backend celery_worker celery_beat
```

1. PostgreSQL: cambiar la contraseña del rol **existente** mediante una sesión psql autorizada (usar el prompt de `\password`, sin pasar la contraseña en argumentos o SQL de historial). Cambiar solo POSTGRES_PASSWORD en .env no modifica la contraseña de un rol inicializado. Confirmar el nombre de rol real, no asumir el valor de ejemplo.
2. Redis: preparar REDIS_PASSWORD nuevo en .env. En este proyecto Compose configura requirepass al arrancar Redis y construye la URL para los clientes. Recrear Redis con el nuevo valor durante la ventana; evitar pérdida de trabajos pendientes.
3. Django: actualizar DJANGO_SECRET_KEY, sin conservar el valor expuesto como fallback de firma. Informar a los usuarios de la invalidación de tokens/sesiones.
4. Plex y Q-Wall: configurar primero los secretos nuevos en cada proxy y en todos los consumidores autorizados, incluyendo el .env raíz. El proxy Q-Wall lee el .env raíz cuando arranca en Windows; una variable heredada del proceso tiene prioridad. Plex es externo: verificar la fuente real antes de reiniciarlo.
5. CCS/Action Tracker: rotar en la autoridad correspondiente si aplica; actualizar los consumidores sin imprimir conexiones ni contraseñas. No cambiar credenciales de dominio o SQL sin coordinación del responsable.
6. Si corresponde, rotar Tooling y Teams en sus propias fuentes. No habilitar webhooks/alertas adicionales por este cambio.

Validar el .env con Compose y recrear servicios usando las mismas imágenes y volúmenes del despliegue. Ejecutar por bloques una vez que los cambios de credenciales de sus autoridades estén completados.

```powershell
docker compose config --quiet
docker compose up -d --force-recreate db redis
docker compose ps
# Después de confirmar salud de DB/Redis y reiniciar proxies del host con su configuración nueva:
docker compose up -d --force-recreate backend celery_worker celery_beat
docker compose ps
docker compose exec backend python manage.py check
docker compose exec backend python manage.py migrate --check
```

No ejecutar `docker compose down -v` ni eliminar volúmenes. Si algún servicio falla, detener el despliegue y coordinar una recuperación con el administrador. No volver a usar un valor expuesto; usar una nueva credencial de contingencia y sincronizarla con todos sus consumidores.

Referencias operativas: [PostgreSQL official image](https://hub.docker.com/_/postgres), [psql](https://www.postgresql.org/docs/current/app-psql.html), [Docker Compose up](https://docs.docker.com/reference/cli/docker/compose/up/).

## Validaciones antes del cierre de SEC-001

- [ ] El entorno nuevo arranca sin secretos versionados y falla si falta un valor obligatorio.
- [ ] Login correcto con una sesión nueva; los tokens/sesiones firmados con la clave anterior ya no son aceptados.
- [ ] Backend/worker conectan realmente con PostgreSQL y Redis y se comprueba que los valores anteriores son rechazados mediante pruebas autenticadas controladas.
- [ ] Plex y Q-Wall responden a operaciones autenticadas de lectura con sus nuevos secretos y rechazan los anteriores; health público por sí solo no prueba autenticación.
- [ ] CCS y Action Tracker funcionan con la credencial nueva si aplica, y los valores expuestos anteriores no funcionan.
- [ ] Si se rotaron Tooling/Teams, validar diagnóstico autenticado y una prueba controlada de alertas, sin duplicados.
- [ ] Confirmar que no hay tareas pendientes perdidas ni errores de Celery; verificar los servicios de producción.
- [ ] Secret Scan (Gitleaks) en verde y revisión de historial/alertas de secretos; no reproducir valores históricos.
- [ ] Registrar fecha, ambiente, responsable, resultados y excepciones (nunca valores). Repetir en todos los ambientes/consumidores que hayan compartido los secretos.
- [ ] Solo después de revocar los valores históricos, evaluar si conviene reescribir historial con un plan coordinado de clones, ramas y tags.

Mantener SEC-001 abierta mientras exista un valor histórico válido o no se pueda comprobar su revocación.
