"""clean_pii(): LLM руу явахаас өмнө хувийн мэдээллийг «[нуусан]» болгоно."""
from pii import MASK, clean_pii, clean_pii_count


def test_phone_numbers_masked():
    for raw in ["99112233", "9911 2233", "9911-2233", "+976 8811-2233", "+97688112233"]:
        out = clean_pii(f"Утас: {raw}. Залгаарай")
        assert out == f"Утас: {MASK}. Залгаарай", raw


def test_register_number_masked():
    assert clean_pii("Регистр УБ90010112 байна") == f"Регистр {MASK} байна"
    assert clean_pii("регистр: уб 90010112,") == f"регистр: {MASK},"
    assert clean_pii("ЧӨ-85121514") == MASK


def test_email_masked():
    assert clean_pii("Имэйл: bat.erdene+ips@gmail.com руу") == f"Имэйл: {MASK} руу"
    assert clean_pii("name_1@company.co.mn.") == f"{MASK}."


def test_card_number_masked_as_one():
    for raw in ["4111111111111111", "4111 1111 1111 1111", "4111-1111-1111-1111"]:
        text, n = clean_pii_count(f"Карт {raw} дээр")
        assert text == f"Карт {MASK} дээр", raw
        assert n == 1, "16 оронтой тоог нэг удаа л нуух ёстой (утас гэж хоёр хуваахгүй)"


def test_amounts_and_normal_text_kept():
    text = ("3 жилийн дараа байр авна. Сард 500 мянга хадгална. 50000000 төгрөг, "
            "80 000 000₮, 5,000,000 төгрөг, 12.5 хувь, 2026 он, 25 сая.")
    assert clean_pii(text) == text
