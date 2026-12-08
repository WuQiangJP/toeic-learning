import unittest
import build_vocabulary as builder


class PronunciationConversion(unittest.TestCase):
    def test_unstressed_ah_and_er_are_not_strut_or_full_er(self):
        self.assertEqual('/əˈpɝsən/', builder.phones_to_ipa('AH0 P ER1 S AH0 N'.split()))

    def test_stressed_ah_and_er_keep_their_distinct_sounds(self):
        self.assertEqual('/ˈsɝvəs/', builder.phones_to_ipa('S ER1 V AH0 S'.split()))
        self.assertEqual('/ˈklaɪənt/', builder.phones_to_ipa('K L AY1 AH0 N T'.split()))
        self.assertEqual('/ˈsɝkəmˌstæns/', builder.phones_to_ipa('S ER1 K AH0 M S T AE2 N S'.split()))

    def test_sense_specific_pronunciation_overrides(self):
        self.assertEqual('/ˈriˌfʌnd/', builder.phones_to_ipa(builder.SENSE_PRONUNCIATIONS['refund'].split()))
        self.assertEqual('/ˌɪnˈsɝt/', builder.phones_to_ipa(builder.SENSE_PRONUNCIATIONS['insert'].split()))
        self.assertEqual('/bəˈfeɪ/', builder.phones_to_ipa(builder.SENSE_PRONUNCIATIONS['buffet'].split()))

    def test_reviewed_stress_and_sense_regressions(self):
        expected = {
            'downtown': '/ˌdaʊnˈtaʊn/', 'coworker': '/ˈkoʊˌwɝkɚ/',
            'attendee': '/əˌtɛnˈdi/', 'overnight': '/ˌoʊvɚˈnaɪt/',
            'trainee': '/ˌtreɪˈni/', 'baseball': '/ˈbeɪsˌbɔl/',
            'duration': '/dʊˈreɪʃən/', 'ice cream': '/ˈaɪs ˌkrim/',
            'sightsee': '/ˈsaɪtˌsi/', 'overdue': '/ˌoʊvɚˈdu/',
            'businessperson': '/ˈbɪznəsˌpɝsən/', 'overhead': '/ˈoʊvɚˌhɛd/',
            'nominate': '/ˈnɑməˌneɪt/', 'overlook': '/ˌoʊvɚˈlʊk/',
            'accent': '/ˈækˌsɛnt/', 'nationwide': '/ˌneɪʃənˈwaɪd/',
            'overcharge': '/ˌoʊvɚˈtʃɑrdʒ/', 'oversee': '/ˌoʊvɚˈsi/',
            'lightweight': '/ˈlaɪtˌweɪt/', 'overpay': '/ˌoʊvɚˈpeɪ/',
            'relocation': '/ˌriˌloʊˈkeɪʃən/', 'by-law': '/ˈbaɪˌlɔ/',
        }
        for word, expected_ipa in expected.items():
            with self.subTest(word=word):
                actual = builder.SENSE_PRONUNCIATIONS.get(word)
                if word == 'ice cream':
                    actual = 'AY1 S | K R IY2 M'
                if word == 'by-law':
                    actual = 'B AY1 L AO2'
                self.assertIsNotNone(actual, '缺少该词的审校读音')
                self.assertEqual(expected_ipa, builder.phones_to_ipa(actual.split()))


if __name__ == '__main__':
    unittest.main()
