"""Numeric boundaries for category tables assembled entirely in memory."""

import pytest

from rvtballet.categories import NOCAT, _sc, resolve, subcategory_names


INTEGER_EDGES = (0, -1, 2**31 - 1, 2**31, 2**32 - 1, 2**32, 2**63)
BUILTIN = -200


def neighbors(*centers):
    return {center + offset for center in centers for offset in (-1, 0, 1)}


ID_EDGES = sorted(set(INTEGER_EDGES) | neighbors(-1, 0, 2**31, 2**32, 2**63))


@pytest.fixture
def np():
    return pytest.importorskip("numpy")


def record(**fields):
    return {"fields": fields}


def signed_word_cases():
    for width in (1, 3, 4, 5, 7, 8, 9):
        sign = 2 ** (8 * width - 1)
        modulus = 2 * sign
        candidates = set(ID_EDGES) | neighbors(sign, modulus, -sign)
        if width in (4, 8):
            # test_q11_categories already checks these inputs for scan widths.
            candidates -= {0, 1, sign - 1, sign, sign + 1, modulus - 1, -2, -1}
        for value in sorted(candidates):
            if -sign <= value < modulus:
                yield width, value, modulus


@pytest.mark.parametrize("width,value,modulus", list(signed_word_cases()))
def test_signed_word_boundaries(width, value, modulus):
    # Unsigned upper-half words represent negative values. Signed inputs
    # already carry their sign and should pass through.
    sign = modulus // 2
    expected = (value + sign) % modulus - sign
    assert _sc(value, width) == expected


@pytest.mark.parametrize("width", [-1, 0])
def test_nonpositive_width_refuses_with_value_error(width):
    with pytest.raises(ValueError):
        _sc(0, width)


@pytest.mark.parametrize("offset", [0, 1])
@pytest.mark.parametrize("width", [4, 8])
@pytest.mark.xfail(strict=True, reason="oversized raw category is folded into a smaller ID")
def test_signed_conversion_refuses_words_above_width(width, offset):
    with pytest.raises(ValueError):
        _sc(2 ** (8 * width) + offset, width)


@pytest.mark.parametrize("raw", [-2**63, -2**63 + 1])
def test_body_category_at_int64_floor(np, raw):
    full = {(10, "GStyleElem"): record(m_categoryId=raw)}
    args = (np.array([-1], dtype=np.int64), [0], ["GStyleElem"], [10], full)
    assert resolve(*args).tolist() == [raw]


@pytest.mark.xfail(strict=True, reason="body category below int64 leaks OverflowError")
def test_body_category_below_int64_floor_is_refused(np):
    full = {(10, "GStyleElem"): record(m_categoryId=-2**63 - 1)}
    with pytest.raises(ValueError):
        resolve(np.array([-1], dtype=np.int64), [0], ["GStyleElem"], [10], full)


@pytest.mark.xfail(strict=True, reason="out-of-width word resolves to an unrelated parent")
def test_oversized_body_category_cannot_alias_a_valid_parent(np):
    full = {
        (10, "GStyleElem"): record(m_categoryId=2**32 + 1),
        (1, "CategoryElem"): record(m_parentCategoryId=BUILTIN),
    }
    with pytest.raises(ValueError):
        resolve(np.array([-1], dtype=np.int64), [0], ["GStyleElem"], [10], full, W=4)


@pytest.mark.parametrize(
    "header",
    sorted(
        {value for value in ID_EDGES if value < 2**63}
        | neighbors(-(2**62), 2**62)
    ),
)
def test_header_numeric_precedence(np, header):
    full = {
        (10, "GStyleElem"): record(m_categoryId=-201),
        (header, "CategoryElem"): record(m_parentCategoryId=BUILTIN),
    }
    if header in (-1, -(2**62)):
        expected = -201
    elif header < -1:
        expected = header
    elif header > 0:
        expected = BUILTIN
    else:
        expected = NOCAT

    result = resolve(np.array([header], dtype=np.int64), [0], ["GStyleElem"], [10], full)
    assert result.tolist() == [expected]


def resolve_family_chain(np, hops):
    full = {(20, "FamilySurrogate"): record(m_elemId=10, m_categoryId=100 if hops else BUILTIN)}
    for step in range(hops):
        parent = BUILTIN if step == hops - 1 else 101 + step
        full[100 + step, "CategoryElem"] = record(m_parentCategoryId=parent)
    return resolve(np.array([NOCAT], dtype=np.int64), [0], ["Family"], [10], full).tolist()


@pytest.mark.parametrize("hops", [0, 1, 2, 3, 4, 5])
def test_family_surrogate_parent_hop_boundary(np, hops):
    # NOTE: the documented parent resolution currently drops a builtin after
    # four hops. Check the actual result in addition to the regression below.
    assert resolve_family_chain(np, hops) == [BUILTIN if hops < 4 else NOCAT]


@pytest.mark.parametrize("hops", [4, 5])
@pytest.mark.xfail(strict=True, reason="parent walk silently drops the builtin at four or more hops")
def test_family_resolves_builtin_at_end_of_long_chain(np, hops):
    assert resolve_family_chain(np, hops) == [BUILTIN]


@pytest.mark.parametrize("index", sorted(set(ID_EDGES) | neighbors(65535, 65537)))
def test_class_index_sentinel_and_table_limit(np, index):
    # Supply a real class name on both sides of the reserved index.
    names = ["Ordinary"] * 65537
    for slot in (0, 65534, 65535, 65536):
        names[slot] = "CategoryElem"
    full = {(10, "CategoryElem"): record(m_parentCategoryId=BUILTIN)}
    args = (np.array([NOCAT], dtype=np.int64), [index], names, [10], full)
    if -len(names) <= index < len(names):
        # Python sequences allow negative indexing. Scan class indices are uint16.
        expected = BUILTIN if index != 65535 and names[index] == "CategoryElem" else NOCAT
        assert resolve(*args).tolist() == [expected]
    else:
        with pytest.raises(IndexError):
            resolve(*args)


@pytest.mark.parametrize("eid", ID_EDGES)
def test_element_ids_preserve_integer_boundaries(np, eid):
    dtype = np.int64 if eid < 0 else np.uint64
    ids = np.array([eid], dtype=dtype)
    full = {(20, "FamilySurrogate"): record(m_elemId=eid, m_categoryId=BUILTIN)}
    result = resolve(np.array([NOCAT], dtype=np.int64), [0], ["Family"], ids, full)
    assert result.tolist() == [BUILTIN]


@pytest.mark.parametrize("eid", ID_EDGES)
def test_subcategory_keys_preserve_integer_boundaries(eid):
    name = "Synthetic"
    assert subcategory_names({(str(eid), "CategoryElem"): record(m_name=name)}) == {eid: name}


@pytest.mark.parametrize("size", [0, 1, 2])
def test_scan_row_count(np, size):
    cat = np.full(size, BUILTIN, dtype=np.int64)
    result = resolve(cat, [65535] * size, [], list(range(size)), {})
    assert result.tolist() == [BUILTIN] * size
    assert result.dtype == cat.dtype
    assert result is not cat
