from backend.segment import segment

CASES = [
    ["Dr. Müller kommt.", "Prof. Weiß wartet."],
    ["Ich mag z.B. Äpfel.", "Und du?"],
    ["Wir haben u.a. Milch bzw. Saft.", "Alles klar!"],
    ["Das ist leicht, d.h. kein Problem.", "Gut."],
    ["Brot usw. kaufen.", "Los!"],
    ["Es kostet 3,50 € oder 3.50 EUR.", "Teuer?"],
    ["„Wie geht’s?“", "„Sehr gut!“"],
    ["„Komm!“, sagt er.", "Sie lacht."],
    ["„Ja!“, ruft sie.", "„Wirklich?“"],
    ["Er sagte: „Los geht’s.“", "Dann ging er."],
    ["Überall Öl!", "Straße?!", "Schön…"],
    ["Das ist z. B. Käse.", "Noch mehr?"],
    ["Am 3. März geht es los.", "Komm mit!"],
    ["Er kauft Brot usw.", "Danach fährt er."],
]


def test_examples():
    for expected in CASES:
        text = " ".join(expected)
        actual = segment(text)
        assert "".join(actual) == text
        assert [x.strip() for x in actual] == expected


def test_lossless():
    text = "  Grüße!   Noch\nein Satz\r\n\r\nAbsatz ohne Punkt  "
    assert segment(text) == [
        "  Grüße!   ",
        "Noch\nein Satz\r\n\r\n",
        "Absatz ohne Punkt  ",
    ]
    assert segment("") == segment("  ") == []
