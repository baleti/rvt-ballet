"""Characterize category helpers with synthetic, in-memory inputs."""

import random

import pytest

from rvtballet.categories import NOCAT, kind, resolve, subcategory_names


@pytest.fixture
def np():
    return pytest.importorskip("numpy")


def test_resolve_header_and_body_with_unknown_class(np):
    cat = np.array([-301, -1], dtype=np.int64)
    cls = np.array([65535, 65535], dtype=np.uint16)
    ids = np.array([20, 21], dtype=np.uint64)
    full = {
        (20, "GStyleElem"): {"fields": {"m_categoryId": -302}},
        (21, "FamSymSurrogate"): {"fields": {"m_categoryId": -303}},
    }

    result = resolve(cat, cls, [], ids, full)

    assert type(result) is np.ndarray
    assert result.dtype == cat.dtype
    assert result.tolist() == [-301, -303]


@pytest.mark.parametrize("links", [
    pytest.param(3, id="three-parent-links"),
    pytest.param(4, id="four-parent-links", marks=pytest.mark.xfail(
        strict=True, raises=AssertionError,
        reason="resolve drops a Family category after four parent links",
    )),
])
def test_resolve_family_category_through_surrogate(np, links):
    full = {
        (eid, "CategoryElem"): {"fields": {"m_parentCategoryId": eid + 1}}
        for eid in range(10, 10 + links - 1)
    }
    full[10 + links - 1, "CategoryElem"] = {"fields": {"m_parentCategoryId": -220}}
    full[20, "FamilySurrogate"] = {"fields": {"m_elemId": 30, "m_categoryId": 10}}
    result = resolve(np.array([NOCAT], dtype=np.int64), np.array([0]),
                     ["Family"], np.array([30]), full)

    assert type(result) is np.ndarray
    # NOTE: Three links resolve; four produce NOCAT despite the builtin parent.
    assert result.tolist() == [-220]


def test_resolve_empty_scan_copies_category_array(np):
    cat = np.array([], dtype=np.int64)
    result = resolve(cat, np.array([], dtype=np.uint16), [],
                     np.array([], dtype=np.uint64), {})

    assert type(result) is np.ndarray
    assert result is not cat
    assert result.dtype == cat.dtype
    assert result.shape == (0,)


def test_resolve_missing_fields_even_for_empty_scan(np):
    empty = np.array([], dtype=np.int64)
    with pytest.raises(KeyError, match="fields"):
        resolve(empty, empty, [], empty, {(4, "CategoryElem"): {}})


def test_resolve_class_index_out_of_range(np):
    with pytest.raises(IndexError, match="list index out of range"):
        resolve(np.array([-1]), np.array([1], dtype=np.uint16),
                ["Family"], np.array([4]), {})


@pytest.mark.parametrize(("class_name", "expected"), [
    pytest.param("RevisionScheduleViewport", "view", id="view-before-setting"),
    pytest.param(["Material", "Sketch"], "sketch", id="list-exact-token"),
    pytest.param(["CustomSketch"], "other", id="list-no-substring"),
    pytest.param([], "other", id="empty-list"),
])
def test_kind_membership_and_precedence(class_name, expected):
    # NOTE: Lists are accepted and use exact token membership, even when empty.
    result = kind(class_name)
    assert type(result) is str
    assert result == expected


def test_kind_bytes_raise_type_error():
    with pytest.raises(TypeError, match="bytes-like object"):
        kind(random.Random(46).randbytes(8))


@pytest.mark.parametrize(("full", "expected"), [
    pytest.param({("0042", "CategoryElem"): {"fields": {"m_name": "Trim"}}},
                 {42: "Trim"}, id="numeric-string-id"),
    pytest.param({((1 << 63) - 1, "CategoryElem"): {"fields": {
        "m_name": "  Trim  ", "m_parentCategoryId": None,
    }}}, {(1 << 63) - 1: "  Trim  "}, id="large-id-and-untrimmed-name"),
    pytest.param({("bad-id", "Wall"): {}}, {}, id="no-category-records"),
])
def test_subcategory_names_extracts_id_and_verbatim_name(full, expected):
    result = subcategory_names(full)

    assert type(result) is dict
    assert result == expected
    assert all(type(key) is int and type(name) is str for key, name in result.items())


def test_subcategory_names_missing_fields():
    with pytest.raises(KeyError, match="fields"):
        subcategory_names({(4, "CategoryElem"): {}})


def test_subcategory_names_invalid_named_id():
    full = {("bad-id", "CategoryElem"): {"fields": {"m_name": "Trim"}}}
    with pytest.raises(ValueError, match="invalid literal for int"):
        subcategory_names(full)
