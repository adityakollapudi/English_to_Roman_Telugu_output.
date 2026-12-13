from app.services.tone import to_casual


# --- explicit మీరు -------------------------------------------------------
def test_question_with_meeru():
    assert to_casual("మీరు ఎక్కడికి వెళ్తున్నారు?") == "నువ్వు ఎక్కడికి వెళ్తున్నావు?"


def test_yes_no_question():
    assert to_casual("మీరు రేపు వస్తారా?") == "నువ్వు రేపు వస్తావా?"


def test_galara_form():
    src = "సమావేశం తర్వాత మీరు నాకు కాల్ చేయగలరా?"
    assert to_casual(src) == "సమావేశం తర్వాత నువ్వు నాకు కాల్ చేయగలవా?"


def test_pronoun_objects():
    assert to_casual("నేను మీకు తర్వాత ఫోన్ చేస్తాను.") == "నేను నీకు తర్వాత ఫోన్ చేస్తాను."


# --- dropped pronoun, English hint -----------------------------------------
def test_dropped_pronoun_uses_english_hint():
    assert to_casual("ఎక్కడికి వెళుతున్నారు?", "Where are you going?") == "ఎక్కడికి వెళుతున్నావు?"
    assert to_casual("ఎలా ఉన్నారు?", "How are you?") == "ఎలా ఉన్నావు?"


def test_dropped_pronoun_without_hint_unchanged():
    # Without "you" in the source this could mean "they": leave it.
    assert to_casual("ఎక్కడికి వెళుతున్నారు?", "Where are they going?") == "ఎక్కడికి వెళుతున్నారు?"
    assert to_casual("ఎక్కడికి వెళుతున్నారు?") == "ఎక్కడికి వెళుతున్నారు?"


# --- third person must not change ------------------------------------------
def test_third_person_plural_untouched():
    assert to_casual("వారు హైదరాబాద్ వెళుతున్నారు.", "They are going to Hyderabad.") == \
        "వారు హైదరాబాద్ వెళుతున్నారు."


def test_they_clause_untouched_even_if_english_has_you():
    src = "వాళ్ళు వచ్చారు, మీరు ఎప్పుడు వస్తారు?"
    assert to_casual(src, "They came, when will you come?") == "వాళ్ళు వచ్చారు, నువ్వు ఎప్పుడు వస్తావు?"


def test_noun_ending_in_aaru_untouched():
    assert to_casual("ఇది మీ కారు", "Is this your car") == "ఇది నీ కారు"


# --- imperatives -------------------------------------------------------------
def test_imperatives():
    assert to_casual("దయచేసి త్వరగా ఇంటికి రండి.") == "దయచేసి త్వరగా ఇంటికి రా."
    assert to_casual("నాకు వాట్సాప్లో పిడిఎఫ్ పంపండి.") == "నాకు వాట్సాప్లో పిడిఎఫ్ పంపు."


# --- untouched ---------------------------------------------------------------
def test_no_second_person_is_unchanged():
    assert to_casual("ఈ రోజు వర్షం పడుతోంది.", "It is raining today.") == "ఈ రోజు వర్షం పడుతోంది."


def test_english_words_untouched():
    assert to_casual("మీరు WhatsApp లో ఉన్నారా?") == "నువ్వు WhatsApp లో ఉన్నావా?"


# --- "you" as object must not trigger (Phase 3 finding) ----------------------
def test_you_as_object_does_not_change_respectful_third_person():
    src = "డా. రావు మిమ్మల్ని ఉదయం 10 గంటలకు కలుస్తారు."
    assert to_casual(src, "Dr. Rao will see you at 10 a.m.") == "డా. రావు నిన్ను ఉదయం 10 గంటలకు కలుస్తారు."


def test_you_subject_patterns():
    for en in ["Are you coming?", "Can't you wait?", "You're late.", "you are late", "Did you eat?", "Ok, you go."]:
        assert to_casual("వస్తున్నారా?", en) == "వస్తున్నావా?", en
