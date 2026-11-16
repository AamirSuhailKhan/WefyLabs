"""The scanner may record locations, never credential-shaped matching bytes."""
import json
import unittest

from scan_secrets import findings_for


class SecretScanTests(unittest.TestCase):
    def test_output_never_contains_synthetic_matching_value(self):
        for candidate in ('AIza' + '1' * 35, 'AKIA' + 'A' * 16,
            'sk_live_' + 'X' * 30, 'ghp_' + 'X' * 40,
            'sk-proj-' + 'X' * 45, '-----BEGIN ' + 'PRIVATE KEY-----'):
            with self.subTest(length=len(candidate)):
                result = findings_for('synthetic.py', 'first line\n' + candidate + '\n')
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]['line'], 2)
                self.assertNotIn(candidate, json.dumps(result))
                self.assertEqual(result[0]['authenticity'], 'NOT_CHECKED')

    def test_ordinary_text_is_not_a_credential(self):
        self.assertEqual(findings_for('synthetic.py', 'API_KEY=configuration-required\n'), [])


if __name__ == '__main__':
    unittest.main()
