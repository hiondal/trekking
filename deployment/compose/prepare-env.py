#!/usr/bin/env python3
"""Create a private Compose configuration for the first deployment."""

import base64
import json
import os
import secrets
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROVIDER_KEYS = ("DATA_GO_KR_SERVICE_KEY", "GROQ_API_KEY", "OPENAI_API_KEY")
DATABASE_KEYS = ("MARIADB_ROOT_PASSWORD", "DB_PASSWORD", "DB_MIGRATION_PASSWORD", "LOCATION_DB_PASSWORD")


def provider_values():
    root_env = HERE.parents[1] / ".env"
    values = {}
    for line in root_env.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        name = name.removeprefix("export ").strip()
        if separator and name in PROVIDER_KEYS:
            values[name] = value.strip().strip('"').strip("'")
    return {name: os.getenv(name, values.get(name, "")) for name in PROVIDER_KEYS}


def key_pair(algorithm, *options):
    private = subprocess.run(
        ["openssl", "genpkey", "-algorithm", algorithm, *options],
        check=True,
        capture_output=True,
    ).stdout
    public = subprocess.run(
        ["openssl", "pkey", "-pubout"],
        input=private,
        check=True,
        capture_output=True,
    ).stdout
    return tuple(pem.decode("ascii").strip() for pem in (private, public))


def configure():
    values = provider_values()
    values.update({name: secrets.token_hex(24) for name in DATABASE_KEYS})
    member_private, member_public = key_pair("EC", "-pkeyopt", "ec_paramgen_curve:prime256v1")
    service_private, service_public = key_pair("RSA", "-pkeyopt", "rsa_keygen_bits:2048")
    values.update(
        MEMBER_TOKEN_PRIVATE_KEY=member_private,
        MEMBER_TOKEN_PUBLIC_KEY=member_public,
        TOKEN_PUBLIC_KEY=member_public,
        INTERNAL_SERVICE_TOKEN=service_private,
        SERVICE_TOKEN_PUBLIC_KEY=service_public,
        FIELD_ENCRYPTION_KEY=base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        SEARCH_HASH_KEY=secrets.token_hex(32),
        LOCATION_ENCRYPTION_KEY=base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        AWS_ACCESS_KEY_ID="trekking-moto",
        AWS_SECRET_ACCESS_KEY=secrets.token_hex(24),
    )
    return values


def dotenv(value):
    if value.startswith("-----BEGIN ") and "\n" in value:
        # Compose expands escaped newlines inside double-quoted values.
        return json.dumps(value)
    if any(char.isspace() or char in "#$'\\" for char in value):
        return "'" + value.replace("'", r"\'") + "'"
    return value


def render(template, values):
    lines = []
    for line in template.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        lines.append(f"{key}={dotenv(values[key])}" if value == "<CHANGE_ME>" else line)
    return "\n".join(lines) + "\n"


def main():
    templates = {
        template: HERE / (".env" if template.stem == "compose" else f"env/{template.name}")
        for template in sorted((HERE / "env.example").glob("*.env"))
    }
    if existing := [target.relative_to(HERE) for target in templates.values() if target.exists()]:
        raise SystemExit("Keep the existing deployment keys: " + ", ".join(map(str, existing)))

    values = configure()
    if missing := [name for name in PROVIDER_KEYS if not values[name]]:
        print("External integration keys absent: " + ", ".join(missing))
    files = {target: render(template, values) for template, target in templates.items()}

    (HERE / "env").mkdir(mode=0o700, exist_ok=True)
    for target, body in files.items():
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
    print("Created Compose .env and four private service environment files.")


if __name__ == "__main__":
    main()
