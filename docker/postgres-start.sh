#!/usr/bin/env bash
set -euo pipefail

if [[ -z ${POSTGRES_PASSWORD:-} ]]; then
    password_file=/run/caliburn/postgres-password
    if [[ ! -e "$password_file" ]]; then
        if [[ -s "$PGDATA/PG_VERSION" ]]; then
            echo "Restore the postgres_credentials volume or set CALIBURN_POSTGRES_PASSWORD to the existing database password." >&2
            exit 1
        fi

        temporary=$(mktemp /run/caliburn/.password.XXXXXX)
        trap 'rm -f -- "$temporary"' EXIT
        od -An -N32 -v -tx1 /dev/urandom | tr -d '[:space:]' > "$temporary"
        # The app runs as UID 10001 and mounts the volume read-only.
        chown 10001 "$temporary"
        chmod 400 "$temporary"
        ln "$temporary" "$password_file"
        rm -- "$temporary"
        trap - EXIT
    fi
    if [[ ! -s "$password_file" ]]; then
        echo "The saved database password is empty. Restore the postgres_credentials volume." >&2
        exit 1
    fi
    export POSTGRES_PASSWORD_FILE="$password_file"
fi

exec docker-entrypoint.sh "$@"
