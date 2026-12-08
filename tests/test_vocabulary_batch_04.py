import json
import unittest
from pathlib import Path

WORDS = ['showroom', 'vegetarian', 'administrator', 'broker', 'cancellation']

class BatchContract(unittest.TestCase):
    def test_reviewed_examples_and_meanings_exist(self):
        rows = {row['word']: row for row in json.loads((Path(__file__).resolve().parents[1] / 'words.json').read_text(encoding='utf-8'))} if (Path(__file__).resolve().parents[1] / 'words.json').exists() else {}
        for word in WORDS:
            with self.subTest(word=word):
                self.assertIn(word, rows)
                self.assertTrue(rows[word]['meaning'])
                self.assertTrue(rows[word]['example'])
                self.assertTrue(rows[word]['source'])
                self.assertTrue(rows[word]['license'])

if __name__ == '__main__':
    unittest.main()
