"""Offline checks for the 1Password loader. No network and no secret values."""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


def load_module():
    path = Path(__file__).with_name('onepassword_env.py')
    spec = importlib.util.spec_from_file_location('onepassword_env', path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class OnePasswordEnvTest(unittest.TestCase):
    def test_alert_names_the_op_command(self) -> None:
        module = load_module()
        alert = module.apify_token_alert(module.DEFAULT_ENVIRONMENT_ID)
        self.assertIn('op environment secret create APIFY_TOKEN', alert)
        self.assertIn(module.DEFAULT_ENVIRONMENT_ID, alert)
        self.assertIn('Developer > View Environments', alert)
        self.assertNotIn('ops_', alert)

    def test_apply_secrets_does_not_write_dotenv(self) -> None:
        module = load_module()
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            os.chdir(directory)
            try:
                os.environ.pop('LANGFUSE_BASE_URL', None)
                module.apply_secrets({'LANGFUSE_BASE_URL': 'https://langfuse.example.test'})
                self.assertEqual(os.environ['LANGFUSE_BASE_URL'], 'https://langfuse.example.test')
                self.assertFalse(Path('.env').exists())
                module.apply_secrets({'LANGFUSE_BASE_URL': 'https://replaced.example.test'})
                self.assertEqual(os.environ['LANGFUSE_BASE_URL'], 'https://langfuse.example.test')
            finally:
                os.environ.pop('LANGFUSE_BASE_URL', None)
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
