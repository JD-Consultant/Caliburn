-- The official Postgres entrypoint runs this only when it creates a new cluster.
-- The app removes the empty marker schema after both migrations succeed.
BEGIN;
CREATE SCHEMA caliburn_docker_install_pending;
CREATE SCHEMA agent_checkpoints;
COMMIT;
