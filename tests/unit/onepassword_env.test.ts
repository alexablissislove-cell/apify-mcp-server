import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';

import { afterEach, describe, expect, it, vi } from 'vitest';

import { clearOnePasswordEnvCache, loadOnePasswordEnv } from '../../src/utils/onepassword_env.js';

vi.mock('node:child_process', () => ({
    spawnSync: vi.fn(),
}));

const spawnSyncMock = vi.mocked(spawnSync);

describe('loadOnePasswordEnv()', () => {
    const originalToken = process.env.OP_SERVICE_ACCOUNT_TOKEN;
    const originalKey = process.env.ANTHROPIC_API_KEY;

    afterEach(() => {
        clearOnePasswordEnvCache();
        spawnSyncMock.mockReset();
        if (originalToken === undefined) delete process.env.OP_SERVICE_ACCOUNT_TOKEN;
        else process.env.OP_SERVICE_ACCOUNT_TOKEN = originalToken;
        if (originalKey === undefined) delete process.env.ANTHROPIC_API_KEY;
        else process.env.ANTHROPIC_API_KEY = originalKey;
    });

    it('does nothing when the service account token is unset', () => {
        delete process.env.OP_SERVICE_ACCOUNT_TOKEN;
        loadOnePasswordEnv();
        expect(spawnSyncMock).not.toHaveBeenCalled();
        expect(existsSync('.env')).toBe(false);
    });

    it('loads keys into memory and alerts when APIFY_TOKEN is absent', () => {
        process.env.OP_SERVICE_ACCOUNT_TOKEN = 'ops_test_token';
        delete process.env.ANTHROPIC_API_KEY;
        const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
        spawnSyncMock.mockReturnValue({
            status: 0,
            stderr: '',
            output: [
                null,
                null,
                '',
                JSON.stringify({
                    secrets: { ANTHROPIC_API_KEY: 'sk-from-1password' },
                    apifyTokenMissing: true,
                    apifyTokenAlert:
                        'APIFY_TOKEN is missing from 1Password Environment vvhgc5jlt6jobdrgpizr6sz4pu. ' +
                        'Add it with: echo \'{"value":"<your-apify-token>"}\' | ' +
                        'op environment secret create APIFY_TOKEN - --environment vvhgc5jlt6jobdrgpizr6sz4pu',
                }),
            ],
        } as unknown as ReturnType<typeof spawnSync>);

        loadOnePasswordEnv();

        expect(process.env.ANTHROPIC_API_KEY).toBe('sk-from-1password');
        expect(errorSpy).toHaveBeenCalledWith(expect.stringContaining('op environment secret create APIFY_TOKEN'));
        expect(existsSync('.env')).toBe(false);
        errorSpy.mockRestore();
    });

    it('keeps an existing value', () => {
        process.env.OP_SERVICE_ACCOUNT_TOKEN = 'ops_test_token';
        process.env.ANTHROPIC_API_KEY = 'already-set';
        spawnSyncMock.mockReturnValue({
            status: 0,
            stderr: '',
            output: [
                null,
                null,
                '',
                JSON.stringify({
                    secrets: { ANTHROPIC_API_KEY: 'sk-from-1password' },
                    apifyTokenMissing: false,
                    apifyTokenAlert: null,
                }),
            ],
        } as unknown as ReturnType<typeof spawnSync>);

        loadOnePasswordEnv();

        expect(process.env.ANTHROPIC_API_KEY).toBe('already-set');
    });
});
