"""Check category names reached through synthetic command alias text."""

import importlib.util
import io
import json
from pathlib import Path
import random
from types import SimpleNamespace
import unicodedata

import pytest

from rvtballet import categories, fastquery


@pytest.fixture
def category_table(monkeypatch):
    records = {
        (101, "CategoryElem"): {"fields": {"m_name": "Copper Beams"}},
        (102, "CategoryElem"): {"fields": {"m_name": "Caf\u00e9 Walls"}},
        (103, "CategoryElem"): {"fields": {"m_name": "Glass Panels"}},
    }
    monkeypatch.setattr(
        fastquery, "_G", {"catnames": categories.subcategory_names(records)}
    )
    return fastquery._cat_table()


@pytest.fixture
def load_aliases(monkeypatch):
    # The source-only checkout omits plat. An explicit path bypasses its API.
    monkeypatch.setattr("rvtballet.plat", object(), raising=False)
    monkeypatch.setenv("RVT_BALLET_ALIASES", "synthetic/aliases.pgp")
    path = Path(categories.__file__).with_name("aliases.py")
    spec = importlib.util.spec_from_file_location("rvtballet.aliases", path)
    aliases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aliases)

    def load(text):
        def open_aliases(path, *, encoding, errors):
            assert path == aliases.FILE
            assert encoding == "utf-8"
            assert errors == "replace"
            return io.StringIO(text)

        monkeypatch.setattr(
            aliases, "os", SimpleNamespace(
                path=SimpleNamespace(exists=lambda path: path == aliases.FILE)
            )
        )
        monkeypatch.setattr(aliases, "open", open_aliases, raising=False)
        return aliases.load()

    return load


def test_synthetic_aliases_target_one_category_without_shadowing(category_table, load_aliases):
    targets = {"beam": 101, "wall": 102, "panel": 103, "glazing": 103}
    definitions = "\n".join(
        f"\t{alias.upper()} ,  *FIND {category_table[category_id].upper()}  "
        for alias, category_id in targets.items()
    )
    parsed = load_aliases(definitions)
    assert parsed.keys() == targets.keys()
    for alias, expansion in parsed.items():
        command, name = expansion.split(" ", 1)
        assert command == "find"
        category_id = fastquery._cat_id(name)
        assert type(category_id) is int
        assert category_id == targets[alias]
        assert all(
            alias != canonical.lower()
            for other_id, canonical in category_table.items()
            if other_id != category_id
        )
        canonical = category_table[category_id]
        assert canonical.lower() == name
        assert category_table[fastquery._cat_id(canonical)] == canonical


def test_unicode_composition_and_space_at_lookup_boundaries(category_table, load_aliases):
    canonical = category_table[102]
    decomposed = unicodedata.normalize("NFD", canonical)
    parsed = load_aliases(
        f"\u2003\u00c9 \t, *FIND {canonical.upper()} \u2003\n"
        f"\u2003E\u0301 \t, *FIND {decomposed.upper()} \u2003"
    )
    # NOTE: alias parsing trims Unicode whitespace and lowercases, preserving
    # composed and decomposed spellings as distinct keys.
    assert parsed.keys() == {"\u00e9", "e\u0301"}
    assert fastquery._cat_id(parsed["\u00e9"].split(" ", 1)[1]) == 102
    # NOTE: category lookup preserves both Unicode composition and outer space.
    for query in (parsed["e\u0301"].split(" ", 1)[1], f"\u2003{canonical}\u2003"):
        with pytest.raises(ValueError, match="^unknown category "):
            fastquery._cat_id(query)


@pytest.mark.xfail(strict=True, reason="Ambiguous category names silently select the first ID")
def test_ambiguous_alias_lists_all_candidate_ids(category_table, load_aliases):
    category_table[104] = category_table[101]
    command = load_aliases("DUCT, *FIND Copper Beams")["duct"]
    with pytest.raises(ValueError, match="(?i)ambiguous") as error:
        fastquery._cat_id(command.split(" ", 1)[1])
    for category_id in (101, 104):
        assert str(category_id) in str(error.value)


def test_category_json_preserves_unique_integer_ids():
    path = Path(fastquery.__file__).absolute().parent / "data" / "category_names.json"
    try:
        with path.open() as stream:
            pairs = json.load(stream, object_pairs_hook=tuple)
    except (ValueError, OSError):
        pytest.fail("Could not read category JSON", pytrace=False)
    if type(pairs) is not tuple or not pairs:
        pytest.fail("Expected a nonempty JSON object", pytrace=False)
    ids = set()
    for key, name in pairs:
        try:
            category_id = int(key)
        except ValueError:
            pytest.fail("Category ID must be an integer string", pytrace=False)
        if str(category_id) != key or category_id in ids:
            pytest.fail("Category IDs must be unique canonical integers", pytrace=False)
        if type(name) is not str or not name.strip():
            pytest.fail("Category name must be a nonempty string", pytrace=False)
        ids.add(category_id)


def test_1000_seeded_category_typo_lookups(category_table):
    rng = random.Random(8008)
    names = tuple(category_table.values())
    for trial in range(1000):
        name = rng.choice(names)
        index = rng.randrange(len(name) - 1)
        typo = rng.randrange(4)
        if typo == 0:
            query = name[:index] + name[index + 1:]
        elif typo == 1:
            query = name[:index] + rng.choice("XYZ\u0301") + name[index:]
        elif typo == 2:
            index = rng.choice([
                i for i in range(len(name) - 1) if name[i].lower() != name[i + 1].lower()
            ])
            query = name[:index] + name[index + 1] + name[index] + name[index + 2:]
        else:
            query = name[:index] + rng.choice("XYZ\u0301") + name[index + 1:]
        if trial % 2:
            query = query.swapcase()
        with pytest.raises(ValueError, match="^unknown category "):
            fastquery._cat_id(query)
