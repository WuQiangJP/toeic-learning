import csv
import hashlib
import io
import json
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / '.tmp' / 'tsl-migration'
STATS = TMP / 'input' / 'TSL_12_stats.csv'


def source_words():
    if not STATS.exists():
        STATS.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen('https://www.newgeneralservicelist.com/s/TSL_12_stats.csv', timeout=30) as response:
            STATS.write_bytes(response.read())
    manifest_path = ROOT / 'sources' / 'manifest.json'
    if manifest_path.exists():
        expected = json.loads(manifest_path.read_text(encoding='utf-8')).get('source_sha256', {})
        for name in ['TSL_12_definitions.xlsx', 'TSL_12_lemmatized_for_teaching.csv', 'cmudict.dict']:
            path = STATS.parent / name
            if not path.exists():
                url = 'https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict' if name == 'cmudict.dict' else f'https://www.newgeneralservicelist.com/s/{name}'
                with urllib.request.urlopen(url, timeout=30) as response:
                    path.write_bytes(response.read())
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected.get(name):
                raise AssertionError(f'{name} 原始文件校验失败或上游已变化')
    expected_hash = '2259df25a1077b04067ef0c0e9e4c98b46c91e4d539741dfaceba88651ff486d'
    if hashlib.sha256(STATS.read_bytes()).hexdigest() != expected_hash:
        raise AssertionError('TSL 1.2 原始文件校验失败或上游已变化')
    with STATS.open(encoding='cp1252', newline='') as f:
        return [row['Word'].strip().lower() for row in csv.DictReader(f)]


class VocabularyContract(unittest.TestCase):
    def test_official_source_has_1250_unique_headwords(self):
        words = source_words()
        self.assertEqual(1250, len(words))
        self.assertEqual(1250, len(set(words)))
        self.assertEqual('mister', words[0])

    def test_output_is_a_complete_clean_tsl_vocabulary(self):
        output = ROOT / 'words.json'
        self.assertTrue(output.exists(), '尚未生成全新 words.json')
        rows = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(source_words(), [row['word'] for row in rows])
        required = {'word', 'phonetic', 'meaning', 'example', 'topic'}
        for i, row in enumerate(rows, 1):
            with self.subTest(index=i, word=row.get('word')):
                self.assertTrue(required <= row.keys())
                self.assertTrue(all(str(row[k]).strip() for k in required))
                self.assertRegex(row['phonetic'], r'^/.+/$')
                self.assertNotIn("'", row['phonetic'])
                self.assertTrue(row['example'].rstrip().endswith(('.', '?', '!')))
                self.assertIn('source', row)
                self.assertIn('license', row)

    def test_public_page_has_no_legacy_source_or_stale_count(self):
        html = (ROOT / 'public' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('TSL 1.2', html)
        self.assertIn('CC BY-SA 4.0', html)
        for marker in ['TFLAT', 'tranngocminhhieu', '>610<', '610 个托业']:
            self.assertNotIn(marker, html)

    def test_no_legacy_tflat_content_or_metadata(self):
        output = ROOT / 'words.json'
        if not output.exists():
            self.fail('尚未生成全新 words.json')
        text = output.read_text(encoding='utf-8').lower()
        for marker in ['tflat', 'tranngocminhhieu', 'tienganhtflat', 'porfolio', 'creaw', 'neccessary']:
            self.assertNotIn(marker, text)
        for name in ['words.original.json', 'fix_data.py', 'build_ipa.py', 'fix-report.md']:
            self.assertFalse((ROOT / name).exists(), name)

    def test_old_converter_regressions_do_not_reappear(self):
        rows = {row['word']: row for row in json.loads((ROOT / 'words.json').read_text(encoding='utf-8'))} if (ROOT / 'words.json').exists() else {}
        expected = {
            'client': '/ˈklaɪənt/',
            'refund': '/ˈriˌfʌnd/',
            'insert': '/ˌɪnˈsɝt/',
            'buffet': '/bəˈfeɪ/',
        }
        for word, phonetic in expected.items():
            with self.subTest(word=word):
                self.assertEqual(phonetic, rows.get(word, {}).get('phonetic'))


if __name__ == '__main__':
    unittest.main()