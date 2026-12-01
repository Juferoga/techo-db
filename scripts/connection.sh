#!/bin/bash

readonly OWNER_ROLE=techo_owner
readonly DB_ROOT="${TECHO_DB_ROOT:-/opt/techo/db}"

fail() {
  echo "$1" >&2
  exit "${2:-1}"
}

require_connection_settings() {
  local name missing=0
  for name in DB_HOST DB_PORT DB_NAME DB_OWNER_PASSWORD; do
    if [[ -z "${!name:-}" ]]; then
      echo "Falta la variable de entorno ${name}." >&2
      missing=1
    fi
  done
  ((missing == 0)) || exit 2
  [[ $DB_HOST =~ ^[A-Za-z0-9._-]+$ ]] || fail "DB_HOST no es un nombre de servidor válido." 2
  [[ $DB_PORT =~ ^[0-9]{1,5}$ ]] || fail "DB_PORT no es un puerto válido." 2
  [[ $DB_NAME =~ ^[A-Za-z0-9_]+$ ]] || fail "DB_NAME no es un nombre de base válido." 2
}

list_schemas() {
  local directory found=0
  for directory in "${DB_ROOT}/migrations/"*/; do
    [[ -d $directory ]] || continue
    directory="${directory%/}"
    [[ ${directory##*/} =~ ^[a-z_]+$ ]] || fail "Hay una carpeta de esquema con un nombre no válido."
    echo "${directory##*/}"
    found=1
  done
  ((found == 1)) || fail "No hay carpetas de migraciones."
}
