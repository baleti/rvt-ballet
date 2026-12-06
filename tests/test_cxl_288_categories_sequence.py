"""Exercise repeated calls against one caller-owned synthetic record table."""

import copy
import os
import random
import sys

import pytest

from rvtballet import categories


def module_containers():
    return {
        name: copy.deepcopy(value)
        for name, value in vars(categories).items()
        if name != "__builtins__" and isinstance(value, (dict, list, set, tuple))
    }


@pytest.fixture(autouse=True)
def unchanged_module_containers():
    before = module_containers()
    yield
    assert module_containers() == before


def exercise_sequence(np, seed):
    rng = random.Random(seed)
    full = {}
    model = None
    category_id, surrogate_id, family_id = rng.sample(range(10, 100), 3)
    headers = np.array([category_id, -1], dtype=np.int64)
    classes = np.array([65535, 0], dtype=np.uint16)
    ids = np.array([0, family_id], dtype=np.int64)
    names = ["Family"]

    # Establish valid state first, then interleave updates, resets and errors.
    steps = ["write", "resolve", "names", "bad_fields", "bad_kind", "kind", "reset"] * 3
    rng.shuffle(steps)
    for step in ["write", "resolve", "names", *steps]:
        width = rng.choice((4, 8))
        category_key = (category_id, "CategoryElem")
        if step == "write":
            model = (rng.randint(-2000000, -1000000), str(rng.getrandbits(32)))
            builtin, label = model
            full[category_key] = {
                "fields": {"m_parentCategoryId": builtin, "m_name": label}
            }
            full[surrogate_id, "FamilySurrogate"] = {
                "fields": {"m_categoryId": category_id, "m_elemId": family_id}
            }
        elif step == "reset":
            model = None
            full.clear()

        # Encode the same logical input at either supported word width.
        if model is not None:
            full[category_key]["fields"]["m_parentCategoryId"] = model[0] % (1 << (8 * width))
        if step == "bad_fields":
            full[0, "CategoryElem"] = {}

        saved = copy.deepcopy(full)

        def resolve():
            return categories.resolve(headers, classes, names, ids, full, width)

        if step == "bad_fields":
            for _ in range(2):
                with pytest.raises(KeyError, match="fields"):
                    resolve()
            assert full == saved
            del full[0, "CategoryElem"]
            continue

        if step in ("write", "resolve", "reset"):
            expected = model[0] if model is not None else categories.NOCAT
            first = resolve()
            assert first.tolist() == [expected, expected]
            first[:] = 0
            assert resolve().tolist() == [expected, expected]
        elif step == "names":
            expected = {category_id: model[1]} if model is not None else {}
            first = categories.subcategory_names(full)
            assert first == expected
            first[category_id] = "changed by caller"
            assert categories.subcategory_names(full) == expected
        elif step == "bad_kind":
            invalid = rng.randrange(100)
            for _ in range(2):
                with pytest.raises(TypeError):
                    categories.kind(invalid)
        else:
            token, expected = rng.choice(
                [("Sketch", "sketch"), ("DBView", "view"), ("Widget", "other")]
            )
            name = str(rng.getrandbits(32)) + token
            assert categories.kind(name) == categories.kind(name) == expected

        assert full == saved
        assert headers.tolist() == [category_id, -1]
        assert classes.tolist() == [65535, 0]
        assert ids.tolist() == [0, family_id]
        assert names == ["Family"]


@pytest.mark.parametrize("seed", [288, 28801])
def test_interleaved_category_calls(seed):
    exercise_sequence(pytest.importorskip("numpy"), seed)


@pytest.mark.skipif(sys.platform != "linux", reason="requires Linux /proc/self/fd")
def test_category_sequence_keeps_descriptor_count():
    np = pytest.importorskip("numpy")
    if not os.path.isdir("/proc/self/fd"):
        pytest.skip("/proc/self/fd is unavailable")
    before = len(os.listdir("/proc/self/fd"))
    exercise_sequence(np, 28802)
    assert len(os.listdir("/proc/self/fd")) == before


@pytest.mark.xfail(strict=True, reason="Family surrogate resolution truncates deep parent chains")
def test_family_resolution_after_rebuilding_parent_chains():
    np = pytest.importorskip("numpy")
    rng = random.Random(28803)
    full = {}
    headers = np.array([-1], dtype=np.int64)
    classes = np.array([0], dtype=np.uint16)
    ids = np.array([1], dtype=np.int64)
    actual = []
    expected = []
    for depth in rng.sample([0, 1, 2, 3, 4, 5] * 2, 12):
        full.clear()
        builtin = rng.randint(-2000000, -1000000)
        if depth:
            full[2, "FamilySurrogate"] = {"fields": {"m_elemId": 1, "m_categoryId": 10}}
            for index in range(depth):
                parent = builtin if index == depth - 1 else 11 + index
                full[10 + index, "CategoryElem"] = {"fields": {"m_parentCategoryId": parent}}
        value = builtin if depth else categories.NOCAT
        for _ in range(2):
            actual.extend(categories.resolve(headers, classes, ["Family"], ids, full).tolist())
            expected.append(value)
    assert actual == expected
