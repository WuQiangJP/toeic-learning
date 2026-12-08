# Vocabulary Sources and Attribution

This notice applies to `words.json` and the derived vocabulary build inputs. It does not contain learner accounts or study records.

## Headword selection and ordering

**TOEIC Service List (TSL) 1.2**, compiled by Charles Browne and Brent Culligan.

- Official page: https://www.newgeneralservicelist.com/toeic-service-list
- Headword and frequency file: https://www.newgeneralservicelist.com/s/TSL_12_stats.csv
- English definition reference: https://www.newgeneralservicelist.com/s/TSL_12_definitions.xlsx
- Teaching lemma file: https://www.newgeneralservicelist.com/s/TSL_12_lemmatized_for_teaching.csv
- License stated by the publisher: Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0).
- This project uses all 1,250 official TSL 1.2 headwords in their official frequency order. TSL is not an official ETS word list, and this project does not claim ETS endorsement.

## Changes made by this project

- Replaced the legacy vocabulary with reviewed Chinese meanings for the selected business/TOEIC sense of each headword.
- Generated General American IPA from CMUdict phone data.
- Wrote original English teaching examples for this project. The examples do not copy a corpus and are not presented as ETS material.
- Selected heteronym pronunciations according to the meaning and word class used by the final example.
- The TSL-derived vocabulary is distributed under **CC BY-SA 4.0**. Redistribution or adaptation must retain the TSL attribution, this notice, the license link, and a description of changes, and must use the same license.

TSL license link: https://creativecommons.org/licenses/by-sa/4.0/ . The full license text is in `CC-BY-SA-4.0.txt`.

## Chinese meaning reference

**ECDICT**, maintained by Linwei: https://github.com/skywind3000/ECDICT . MIT License; see `ecdict-LICENSE`. ECDICT was used as a candidate reference only. The final selected meanings are those in `words.json`.

## Pronunciation reference

**CMU Pronouncing Dictionary**, Carnegie Mellon University: https://github.com/cmusphinx/cmudict . See `cmudict-LICENSE` for the BSD-2-Clause license text. The builder converts CMU phones directly and does not apply the legacy global `AH`-to-schwa rewrite or the old mechanical STRUT substitution.

A small number of derived or compound headwords not present in CMUdict are listed explicitly in `build_vocabulary.py` and were reviewed manually. A heteronym's pronunciation must match the word class and meaning used by its final example.

## Data not used

The legacy third-party vocabulary's word list, topics, examples, meanings, and repair artifacts are not part of this vocabulary and must not be reintroduced or republished.