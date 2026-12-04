"""Load a 1Password Environment into process memory.

Secrets stay in the process environment. This module never writes a .env file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

DEFAULT_ENVIRONMENT_ID = 'vvhgc5jlt6jobdrgpizr6sz4pu'

TRACKED_KEYS = (
    'APIFY_TOKEN',
    'ANTHROPIC_API_KEY',
    'OPENROUTER_API_KEY',
    'LANGFUSE_SECRET_KEY',
    'LANGFUSE_PUBLIC_KEY',
    'LANGFUSE_BASE_URL',
    'APPWRITE_PROJECT_ID',
    'APPWRITE_API_KEY',
    'APPWRITE_ENDPOINT',
)


def environment_id() -> str:
    return os.environ.get('OP_ENVIRONMENT_ID') or DEFAULT_ENVIRONMENT_ID


def apify_token_alert(environment_name_id: str) -> str:
    command = (
        "echo '{\"value\":\"<your-apify-token>\"}' | "
        f'op environment secret create APIFY_TOKEN - --environment {environment_name_id}'
    )
    return (
        f'APIFY_TOKEN is missing from 1Password Environment {environment_name_id}. '
        f'Add it with: {command} '
        'Or in the 1Password app: Developer > View Environments > open actors-mcp-server '
        f'({environment_name_id}) > add a secret named APIFY_TOKEN.'
    )


def is_apify_token_missing(secrets: dict[str, str]) -> bool:
    return not secrets.get('APIFY_TOKEN')


def apply_secrets(secrets: dict[str, str]) -> None:
    """Copy secret values into os.environ. Existing non-empty values stay."""
    for name, value in secrets.items():
        if not value or os.environ.get(name):
            continue
        os.environ[name] = value


def build_health_report(appwrite_configured: bool) -> dict:
    keys = {name: bool(os.environ.get(name)) for name in TRACKED_KEYS}
    missing = not keys['APIFY_TOKEN']
    report = {
        'environmentId': environment_id(),
        'keys': keys,
        'apifyTokenMissing': missing,
        'apifyTokenAlert': apify_token_alert(environment_id()) if missing else None,
        'appwriteConfigured': appwrite_configured,
    }
    return report


async def fetch_environment_secrets(token: str, environment_name_id: str) -> dict[str, str]:
    from onepassword import Client

    client = await Client.authenticate(
        auth=token,
        integration_name='actors-mcp-server',
        integration_version='0.17.2',
    )
    listed = await client.environments.list_secrets(environment_name_id, True)
    return {secret.name: secret.value for secret in listed}


def build_appwrite_client():
    """Admin client from the skill's server-SDK setup. None when the project is not configured."""
    project_id = os.environ.get('APPWRITE_PROJECT_ID')
    api_key = os.environ.get('APPWRITE_API_KEY')
    if not project_id or not api_key:
        return None

    from appwrite.client import Client

    endpoint = os.environ.get('APPWRITE_ENDPOINT', 'https://cloud.appwrite.io/v1')
    return Client().set_endpoint(endpoint).set_project(project_id).set_key(api_key)


def require_token() -> str:
    token = os.environ.get('OP_SERVICE_ACCOUNT_TOKEN')
    if not token:
        raise SystemExit('OP_SERVICE_ACCOUNT_TOKEN is not set')
    return token


def export_payload(secrets: dict[str, str]) -> dict:
    missing = is_apify_token_missing(secrets)
    return {
        'secrets': secrets,
        'apifyTokenMissing': missing,
        'apifyTokenAlert': apify_token_alert(environment_id()) if missing else None,
    }


def build_app():
    from contextlib import asynccontextmanager

    from fastapi import FastAPI

    @asynccontextmanager
    async def lifespan(app):
        token = os.environ.get('OP_SERVICE_ACCOUNT_TOKEN')
        if token:
            secrets = await fetch_environment_secrets(token, environment_id())
            apply_secrets(secrets)
            if is_apify_token_missing(secrets):
                print(apify_token_alert(environment_id()), file=sys.stderr)
        app.state.appwrite_client = build_appwrite_client()
        yield

    app = FastAPI(lifespan=lifespan)

    @app.get('/health')
    def health() -> dict:
        return build_health_report(app.state.appwrite_client is not None)

    return app


def run_healthcheck() -> int:
    from fastapi.testclient import TestClient

    app = build_app()
    with TestClient(app) as client:
        response = client.get('/health')
    body = response.text
    # The report is names and flags. Refuse to print it if a loaded value leaked in.
    for name in TRACKED_KEYS:
        value = os.environ.get(name) or ''
        if len(value) >= 8 and value in body:
            print(f'health response included the value of {name}', file=sys.stderr)
            return 1
    print(body)
    if response.status_code != 200:
        return 1
    report = response.json()
    for name, present in report['keys'].items():
        if name == 'APIFY_TOKEN':
            continue
        if name.startswith('APPWRITE_'):
            continue
        if name in os.environ and os.environ.get(name) and not present:
            print(f'{name} did not initialize', file=sys.stderr)
            return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Load 1Password Environment secrets into this process.')
    parser.add_argument('--export-fd', action='store_true', help='Write the secret payload to file descriptor 3.')
    parser.add_argument('--healthcheck', action='store_true', help='Load secrets and request /health.')
    parser.add_argument('--serve', action='store_true', help='Serve the FastAPI app.')
    parser.add_argument('--alert-only', action='store_true', help='Print the APIFY_TOKEN alert and exit.')
    args = parser.parse_args(argv)

    if args.alert_only:
        print(apify_token_alert(environment_id()))
        return 0

    if args.export_fd:
        secrets = asyncio.run(fetch_environment_secrets(require_token(), environment_id()))
        os.write(3, json.dumps(export_payload(secrets)).encode())
        return 0

    if args.healthcheck:
        require_token()
        return run_healthcheck()

    if args.serve:
        import uvicorn

        port = int(os.environ.get('PORT', '8765'))
        uvicorn.run(build_app(), host='127.0.0.1', port=port)
        return 0

    parser.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
