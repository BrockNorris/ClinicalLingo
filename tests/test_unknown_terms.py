"""The "Not in the dictionary" line: hard medical terms only, never everyday words."""
from clinicallingo.unknown_terms import advanced_terms_without_entry, looks_medical

PASSAGE = ("pivot for rotational movement of the atlas (Figs. 4.14-4.19). Lateral to the odontoid process on the upper "
           "surface of the body are the superior articular processes, on which the atlas articulates at the atlantoaxial "
           "joint (Figs. 4.15-4.17 and 4.19-4.21). The spinous process of the axis is the first projection to be felt in "
           "the posterior groove of the neck. The cervical vertebrae C3-C6 have a unique configuration with their bifid "
           "spinous processes (Figs. 4.22 and 4.23).")


def test_the_phone_test_passage_lists_the_three_hard_terms_and_nothing_else():
    assert advanced_terms_without_entry(PASSAGE, known=frozenset({"posterior", "superior"})) == [
        "odontoid", "atlantoaxial", "bifid"]


def test_everyday_and_plain_anatomy_words_are_never_listed():
    plain = ("The patient should avoid food before the analysis. The neck, spine, liver, kidney and gallbladder were "
             "seen in real time, and the movement of each process was normal. A second look gave the same result.")
    assert advanced_terms_without_entry(plain, known=frozenset()) == []
    for word in ("avoid", "analysis", "diploma", "aroma", "ideal", "reveal", "appeal", "movement", "posterior"):
        assert not looks_medical(word), word


def test_terms_with_an_entry_are_left_to_the_key_terms_list():
    text = "Cholecystitis with hepatomegaly and splenomegaly; cholelithiasis is absent."
    assert advanced_terms_without_entry(text, known=frozenset()) == [
        "cholecystitis", "hepatomegaly", "splenomegaly", "cholelithiasis"]
    assert advanced_terms_without_entry(text, known=frozenset({"cholecystitis", "hepatomegaly", "cholelithiasis"})) == [
        "splenomegaly"]


def test_the_list_is_capped_and_has_no_repeats():
    text = "hepatitis nephritis gastritis arthritis hepatitis dermatitis bronchitis pancreatitis"
    assert advanced_terms_without_entry(text, known=frozenset()) == [
        "hepatitis", "nephritis", "gastritis", "arthritis", "dermatitis"]


def test_real_dictionaries_load_and_cover_their_own_terms():
    # with the real dictionary files, words the dictionary defines are not reported as missing
    assert advanced_terms_without_entry("The liver is hypoechoic; an anechoic cyst shows posterior enhancement.") == []
