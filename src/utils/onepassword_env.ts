import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

/** Environment created for this repo. Override with OP_ENVIRONMENT_ID. */
export const ONEPASSWORD_ENVIRONMENT_ID = 'vvhgc5jlt6jobdrgpizr6sz4pu';

const LOADER_PATH = resolve(dirname(fileURLToPath(import.meta.url)), '../../scripts/onepassword_env.py');

type LoaderPayload = {
    secrets: Record<string, string>;
    apifyTokenMissing: boolean;
    apifyTokenAlert: string | null;
};

let loadedToken: string | undefined;

export function clearOnePasswordEnvCache(): void {
    loadedToken = undefined;
}

function redactServiceAccountToken(text: string): string {
    return text.replace(/ops_[A-Za-z0-9+/=_-]+/g, 'ops_[redacted]');
}

/**
 * Fill empty process env vars from the 1Password Environment.
 * No-op without OP_SERVICE_ACCOUNT_TOKEN. Values stay in memory; nothing is written to .env.
 */
export function loadOnePasswordEnv(): void {
    const token = process.env.OP_SERVICE_ACCOUNT_TOKEN;
    if (!token) return;
    if (loadedToken === token) return;

    const result = spawnSync('python3', [LOADER_PATH, '--export-fd'], {
        encoding: 'utf8',
        env: {
            ...process.env,
            OP_ENVIRONMENT_ID: process.env.OP_ENVIRONMENT_ID || ONEPASSWORD_ENVIRONMENT_ID,
        },
        stdio: ['ignore', 'inherit', 'pipe', 'pipe'],
    });

    const stderr = redactServiceAccountToken(result.stderr ?? '');
    if (result.error) {
        throw new Error(`1Password loader failed to start: ${result.error.message}`);
    }
    if (result.status !== 0) {
        throw new Error(`1Password loader exited ${result.status}: ${stderr}`);
    }

    const raw = result.output?.[3];
    if (!raw) {
        throw new Error(`1Password loader returned no payload: ${stderr}`);
    }

    const payload = JSON.parse(raw) as LoaderPayload;
    for (const [name, value] of Object.entries(payload.secrets)) {
        if (!value || process.env[name]) continue;
        process.env[name] = value;
    }
    if (payload.apifyTokenMissing && payload.apifyTokenAlert) {
        // eslint-disable-next-line no-console
        console.error(payload.apifyTokenAlert);
    }
    loadedToken = token;
}
