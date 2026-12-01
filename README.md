# techo-db

Migraciones de Postgres de Techo, una plataforma de arriendos para estudiantes (proyecto académico,
con datos falsos). Crean las tablas de los esquemas `contracts`, `payments`, `maintenance`, `bot` y
`notifications` con Flyway Community, sin insertar datos. Cada esquema tiene su propio historial.

| Carpeta | Qué tiene |
| --- | --- |
| `db/migrations/<esquema>/` | `V<AAAA>.<MM>.<DD>.<NN>__<descripcion>.sql` |
| `db/rollback/<esquema>/` | la reversa de cada migración, con el sufijo `_rollback` |
| `scripts/` | `migrate` y `rollback`, los dos comandos de la imagen |
| `tests/` | pruebas sin base y, en `tests/integration/`, con un Postgres desechable |

## Cómo se corre

La base ya debe tener los roles, los esquemas vacíos y sus permisos por defecto: eso lo hace el
arranque de Postgres de `techo-dev`. La imagen solo lee estas variables, y todo corre como
`techo_owner`:

| Variable | Para qué |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | dónde está la base |
| `DB_OWNER_PASSWORD` | contraseña de `techo_owner` |

`.env.example` trae valores de juguete. Con el stack de `techo-dev` arriba:

```
cp .env.example .env
set -a; . ./.env; set +a
docker build --tag techo/migrations:13.13.0 .
docker run --rm --network techo_default \
  --env DB_HOST --env DB_PORT --env DB_NAME --env DB_OWNER_PASSWORD \
  techo/migrations:13.13.0
```

`--env` lleva solo el nombre, así que la contraseña no queda en la línea de comandos. La de
`techo_owner` debe ser la misma con la que se creó la base. Sin argumentos la imagen ejecuta
`migrate`: aplica lo pendiente de cada esquema y termina con código 0; si no hay nada pendiente,
también. Se detiene en el primer esquema que falle.

## Reversas

Flyway Community no las ejecuta. Las corre `rollback`, que se pasa como comando de la imagen:

```
docker run --rm --network techo_default \
  --env DB_HOST --env DB_PORT --env DB_NAME --env DB_OWNER_PASSWORD \
  techo/migrations:13.13.0 rollback 2026.12.01.24
```

- Las reversas borran tablas con sus datos. No hay confirmación.
- Sin versión, `rollback` deshace solo la migración aplicada más nueva entre todos los esquemas.
- Con una versión, deshace de la más nueva a la más vieja hasta esa versión, incluida, en todos los
  esquemas. En el ejemplo se van todas las de `bot` y `notifications`. Con `2026.12.01.01` se va todo
  y quedan los historiales vacíos.
- Antes de empezar comprueba que la versión esté aplicada y que cada migración por deshacer tenga su
  reversa en la imagen. Si no, no cambia nada.
- Cada reversa y el borrado de su fila del historial van en una transacción. Al primer error se
  deshace esa transacción y el comando se detiene: las anteriores de esa ejecución quedan revertidas,
  con el historial al día. Corrige la causa y vuelve a correrlo.
- No lo ejecutes a la vez que `migrate`. Si un servicio tiene una transacción abierta sobre una
  tabla, la reversa espera a que termine.
- Revertir `revoke_service_access_to_history` le devuelve al usuario del servicio el acceso a su
  historial; el siguiente `migrate` se lo quita otra vez.

## Cómo agregar una migración

- Un tema por archivo, en la carpeta de su esquema y con los nombres de objetos precedidos por el
  esquema.
- La versión no se repite en ningún esquema y es mayor que todas las que existen: el orden de las
  reversas es común.
- Agrega su reversa en la misma entrega, sin `CASCADE` ni `IF EXISTS`.
- Sin comentarios, sin datos y sin sentencias de transacción.
- No edites una migración ya aplicada: Flyway guarda su suma de comprobación y la validación falla
  ([FLYWAY-HISTORIAL](https://documentation.red-gate.com/fd/flyway-schema-history-table-273973417.html)).

## Cómo se prueba

```
docker build --target test .
python3 -B -m tests.integration
```

La primera no necesita base: valida nombres, parejas, versiones y contenido de los archivos, y prueba
los scripts con dobles de `flyway` y `psql`. Es lo que ejecuta el CI, que además
construye la imagen final.

La segunda es la integración y se corre a mano; necesita Docker con Compose y `python3`. Crea un
proyecto de Compose `techo-dbtest-<aleatorio>` con un Postgres propio, contraseñas generadas, sin
puertos publicados y sin bind mounts. Aplica las migraciones, compara el esquema,
prueba restricciones y permisos, revierte, vuelve a aplicar y al final borra sus contenedores, su
red, su volumen y sus dos imágenes. No toca el proyecto `techo`.

El Postgres de la prueba usa una copia de `images/postgres` de `techo-dev`, en
`tests/integration/postgres/`. Si `techo-dev` está en `../../tools/techo-dev`, la prueba falla cuando
la copia ya no es igual. Si tus construcciones pasan por un comando que las envuelve, ponlo en
`DOCKER_BUILD_WRAPPER` y se antepone a cada `docker build`.

## Decisiones

| Decisión | Fuente y matices |
| --- | --- |
| Reversas con un script propio, que como el `undo` de Flyway va de la más nueva hacia atrás e incluye la versión pedida | [FLYWAY-UNDO](https://documentation.red-gate.com/flyway/reference/commands/undo): `undo` figura como función de Flyway Teams. El script es Decisión propia del proyecto y no es ese comando: ordena por versión entre todos los esquemas y, si falta una reversa, no empieza |
| Versiones únicas entre todos los esquemas | Decisión propia del proyecto |
| El cliente `psql` se agrega a la imagen de Flyway para ejecutar cada reversa con su historial en una transacción | Decisión propia del proyecto |
| El paquete `postgresql17-client` va con versión exacta. Si Alpine retira esa revisión, la construcción falla y hay que actualizarla | Decisión propia del proyecto |
| Etapa `test` aparte de la imagen final | [DOCKER-MULTISTAGE](https://docs.docker.com/build/building/multi-stage/) |

## Licencia

El código y el contenido propio de este repositorio se publican bajo la
[GNU General Public License, versión 2](LICENSE) (SPDX `GPL-2.0-only`).
