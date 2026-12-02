import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  copyFileSync,
  mkdirSync,
  mkdtempSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));

// Parse the real Compose model without a daemon or repository credentials.
function resolveCompose({ rootEnv, appEnv, overrides = {} } = {}) {
  const temporary = mkdtempSync(path.join(os.tmpdir(), "caliburn-compose-"));
  try {
    copyFileSync(
      path.join(root, "compose.yaml"),
      path.join(temporary, "compose.yaml"),
    );
    if (rootEnv) writeFileSync(path.join(temporary, ".env"), rootEnv);
    if (appEnv) {
      mkdirSync(path.join(temporary, ".local"));
      writeFileSync(path.join(temporary, ".local", "app.env"), appEnv);
    }
    const env = Object.fromEntries(
      Object.entries(process.env).filter(
        ([key]) => !/^(CALIBURN_|COMPOSE_|REFERENCE_|OPENAI_)/iu.test(key),
      ),
    );
    return JSON.parse(
      execFileSync("docker", ["compose", "config", "--format", "json"], {
        cwd: temporary,
        env: { ...env, ...overrides },
        encoding: "utf8",
        timeout: 30_000,
      }),
    );
  } finally {
    rmSync(temporary, { recursive: true, force: true });
  }
}

test("a fresh checkout without configuration resolves the app and both databases", () => {
  const config = resolveCompose();
  assert.deepEqual(Object.keys(config.services).sort(), [
    "app",
    "postgres",
    "qdrant",
  ]);
  assert.equal(config.services.app.build.dockerfile, "Dockerfile");
  assert.equal(
    config.services.app.depends_on.postgres.condition,
    "service_healthy",
  );
  assert.equal(
    config.services.app.depends_on.qdrant.condition,
    "service_healthy",
  );
  assert.equal(
    config.services.app.environment.CALIBURN_REBUILD_REFERENCE_CONFIG,
    "/opt/caliburn/reference.json",
  );
  assert.equal(config.services.app.command ?? null, null);
});

test("only the app receives the root provider key and every published port is loopback-only", () => {
  const syntheticKey = "synthetic-root-key";
  const { services } = resolveCompose({
    rootEnv: `OPENAI_API_KEY=${syntheticKey}\n`,
    overrides: { CALIBURN_APP_PORT: "18101" },
  });
  assert.ok(Object.values(services.app.environment).includes(syntheticKey));
  for (const name of ["postgres", "qdrant"])
    assert.ok(!JSON.stringify(services[name]).includes(syntheticKey));
  for (const service of Object.values(services)) {
    for (const port of service.ports) assert.equal(port.host_ip, "127.0.0.1");
  }
  assert.equal(services.app.ports[0].published, "18101");
});

test("existing deployments can still provide the app key and custom config through app.env", () => {
  const { services } = resolveCompose({
    rootEnv: "CALIBURN_POSTGRES_PASSWORD=synthetic-old-password\n",
    appEnv: [
      "OPENAI_API_KEY=synthetic-legacy-key",
      "CALIBURN_REBUILD_AGENT_CONFIG=/opt/caliburn/local/custom-agent.json",
    ].join("\n"),
  });
  assert.equal(services.app.environment.OPENAI_API_KEY, "synthetic-legacy-key");
  assert.equal(
    services.app.environment.CALIBURN_REBUILD_AGENT_CONFIG,
    "/opt/caliburn/local/custom-agent.json",
  );
});

test("an isolated project receives separate storage and app image without touching old volumes", () => {
  const normal = resolveCompose();
  const isolated = resolveCompose({
    overrides: { COMPOSE_PROJECT_NAME: "caliburn-delivery-test" },
  });
  assert.equal(normal.name, "caliburn-rebuild");
  assert.equal(
    normal.volumes.postgres_data.name,
    "caliburn-rebuild_postgres_data",
  );
  assert.equal(normal.volumes.qdrant_data.name, "caliburn-rebuild_qdrant_data");
  for (const name of Object.keys(normal.volumes)) {
    assert.notEqual(normal.volumes[name].name, isolated.volumes[name].name);
    assert.equal(normal.volumes[name].external, undefined);
  }
  assert.equal(normal.services.app.image, undefined);
  assert.equal(isolated.services.app.image, undefined);
});

test("the database owns its generated password and only the app can read the shared copy", () => {
  const { services } = resolveCompose();
  const passwordVolume = (service) =>
    service.volumes.find((mount) => mount.source === "postgres_credentials");
  const postgresMount = passwordVolume(services.postgres);
  assert.ok(postgresMount);
  assert.equal(postgresMount.read_only ?? false, false);
  assert.equal(passwordVolume(services.app).read_only, true);
  assert.equal(passwordVolume(services.qdrant), undefined);
});

test("model and config mounts are read-only and a misspelled config cannot create a directory", () => {
  const { app } = resolveCompose().services;
  assert.equal(app.read_only, true);
  assert.ok(app.volumes.every((volume) => volume.read_only));
  const config = app.volumes.find(
    (volume) => volume.target === "/opt/caliburn/reference.json",
  );
  assert.equal(config.bind?.create_host_path ?? false, false);
});
