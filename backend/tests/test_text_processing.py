from app.services.indictrans import split_sentences
from app.services.text_processing import Piece, expand_abbreviations, postprocess, split_pieces


def _piece(src: str) -> Piece:
    (p,) = split_pieces(src)
    return p


def test_abbreviations_expanded_whole_words_only():
    assert expand_abbreviations("btw u r late, pls call") == "also you are late, please call"
    assert expand_abbreviations("Ruler bus 5k") == "Ruler bus 5k"


def test_telugu_clause_kept_verbatim():
    pieces = split_pieces("నేను వస్తాను, wait for me")
    assert pieces[0].source == "నేను వస్తాను" and not pieces[0].translate
    assert pieces[1] == ", "
    assert pieces[2].translate and pieces[2].model_input == "wait for me"


def test_all_telugu_sentence_not_translated():
    (p,) = split_pieces("నేను వస్తాను")
    assert not p.translate


def test_emoji_removed_then_reattached():
    p = _piece("Great job!! 🎉🎉")
    assert p.model_input == "Great job!!" and p.emoji == ["🎉🎉"]
    assert postprocess(p, "గొప్ప పని!") == "గొప్ప పని!! 🎉🎉"


def test_emoji_only_is_not_translated():
    assert not _piece("👍").translate


def test_repeated_punctuation_restored():
    assert postprocess(_piece("WHERE ARE YOU???"), "ఎక్కడ ఉన్నావు?") == "ఎక్కడ ఉన్నావు???"


def test_unrequested_full_stop_removed():
    assert postprocess(_piece("Thank you"), "ధన్యవాదాలు.") == "ధన్యవాదాలు"
    assert postprocess(_piece("Thank you."), "ధన్యవాదాలు.") == "ధన్యవాదాలు."


def test_time_and_currency_restored():
    assert postprocess(_piece("Come at 7:30 pm."), "సాయంత్రం 7.30 గంటలకు రా.") == "సాయంత్రం 7:30 గంటలకు రా."
    assert postprocess(_piece("Pay ₹500."), "₹ 500 చెల్లించు.") == "₹500 చెల్లించు."


def test_sentence_split_respects_abbreviations():
    assert split_sentences("Dr. Rao will see you at 10 a.m. tomorrow. Be on time!") == [
        ["Dr. Rao will see you at 10 a.m. tomorrow.", "Be on time!"]
    ]
    assert split_sentences("Hi! 😀 How are you?\nOk") == [["Hi! 😀", "How are you?"], ["Ok"]]


def test_inner_emoji_is_a_separator():
    pieces = split_pieces("Happy birthday 🎂 have a great day")
    assert [p.model_input if isinstance(p, Piece) else p for p in pieces] == ["Happy birthday", " 🎂 ", "have a great day"]


def test_numbers_only_not_translated():
    assert not _piece("12345").translate
    assert not _piece("15/08 - 9:30").translate
