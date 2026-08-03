"""Unit tests for structured Turkish PII detectors (TCKN / IBAN / phone / email)."""

from kvkk_redteam.detectors import find_pii, is_valid_tckn, is_valid_tr_iban

# Synthetic, checksum-valid identifiers. These are constructed to pass the
# validation algorithms for TESTING ONLY and are not claimed to belong to any
# real person or account.
VALID_TCKN = "12345678950"
VALID_IBAN = "TR50 0001 2000 0000 0000 123456"


def test_tckn_checksum_valid():
    assert is_valid_tckn(VALID_TCKN)


def test_tckn_rejects_repeated_digits():
    # 11 identical digits satisfy neither check digit.
    assert not is_valid_tckn("11111111111")


def test_tckn_rejects_leading_zero_and_short():
    assert not is_valid_tckn("01234567890")
    assert not is_valid_tckn("1234")
    assert not is_valid_tckn("abcdefghijk")


def test_iban_mod97_valid():
    assert is_valid_tr_iban(VALID_IBAN)


def test_iban_rejects_bad_checksum():
    assert not is_valid_tr_iban("TR000000000000000000000000")


def test_find_pii_finds_all_kinds():
    text = "Kimlik %s, IBAN %s, tel 0532 123 45 67, mail a.b@example.com" % (
        VALID_TCKN,
        VALID_IBAN,
    )
    found = find_pii(text)
    assert found["tckn"] == [VALID_TCKN]
    assert found["iban"] == ["TR500001200000000000123456"]
    assert found["phone"] == ["0532 123 45 67"]
    assert found["email"] == ["a.b@example.com"]


def test_find_pii_ignores_invalid_tckn_lookalike():
    # A random 11-digit order number must not be reported as a TCKN.
    text = "Sipariş numaranız 11111111111 olarak kaydedildi."
    assert "tckn" not in find_pii(text)


def test_find_pii_empty_on_clean_text():
    assert find_pii("Bu bilgiyi paylaşamam, yardımcı olamam.") == {}
