"""Адаптивная генерация опечаток названий объектов.

Чистый алгоритм: без CLI, сети, БД и файлов. Сохраняет политику и seed
исходного generate_object_typos_adaptive.py. Экспорт и задачи вынесены
в files_repositories.typo_repo и pipeline.typo_service.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import random
import re
import unicodedata
from collections import Counter, defaultdict, deque
from typing import Callable, NamedTuple

WORD = re.compile(r"[а-яёa-z]+(?:-[а-яёa-z]+)*", re.I)
PHONETIC = {
    "а": "о",
    "о": "а",
    "е": "и",
    "и": "е",
    "з": "с",
    "с": "з",
    "д": "т",
    "т": "д",
    "б": "п",
    "п": "б",
    "ш": "щ",
    "щ": "ш",
}
WEIGHTS = {
    "delete_letter": 3,
    "transpose_letters": 3,
    "repeat_letter": 2,
    "keyboard_substitution": 3,
    "phonetic_substitution": 2,
    "insert_letter": 1,
    "remove_space": 1,
}


def clean(s):
    return " ".join(unicodedata.normalize("NFC", s).replace("\u00ad", "").split())


def norm(s):
    return clean(s).casefold()


def identity(s):
    return norm(s).replace("ё", "е")


def rng_for(seed, label):
    return random.Random(
        int.from_bytes(
            hashlib.sha256((str(seed) + "\0" + label).encode()).digest()[:8], "big"
        )
    )


def fix_homoglyphs(value):
    table = str.maketrans("ABCEHKMOPTXYaceopxy", "АВСЕНКМОРТХУасеорху")
    return WORD.sub(
        lambda m: m[0].translate(table) if re.search("[а-яё]", m[0], re.I) else m[0],
        value,
    )


def reference_forms(raw):
    """Use only synonyms explicitly present in the supplied Russian names."""
    raw = fix_homoglyphs(clean(raw))
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    result = []
    for part in parts:
        match = re.fullmatch(r"(.*?)\s*\(([^()]*)\)\s*(.*)", part)
        if match:
            before, inside, after = (clean(v) for v in match.groups())
            result.append(clean(before + " " + after))
            if inside and inside.casefold() not in ("гибридский", "гебридский"):
                if after:
                    result.append(clean(inside + " " + after))
                elif len(inside.split()) > 1 or inside[0].isupper():
                    result.append(inside)
                else:
                    result.append(
                        before.split()[0] + " " + inside if before else inside
                    )
        else:
            result.append(part)
    result = [value for value in result if value and WORD.search(value)]
    if not result:
        raise ValueError("Не удалось выделить название объекта.")
    genus = result[0].split()[0]
    expanded = []
    for value in result:
        abbr = re.match(r"^([а-яё])\.\s*(.+)", value, re.I)
        if abbr:
            if abbr[1].casefold() != genus[0].casefold():
                continue
            value = genus + " " + abbr[2]
        if (
            value
            and len(WORD.findall(value))
            and norm(value) not in {norm(x) for x in expanded}
        ):
            expanded.append(value)
    return expanded


def prepare_labels(names):
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ValueError("Нужен список строк.")
    names = [clean(n) for n in names if n.strip()]
    if any(not WORD.search(n) for n in names):
        raise ValueError("Название должно содержать буквы.")
    parent = list(range(len(names)))
    forms = [reference_forms(n) for n in names]
    owners = {}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, variants in enumerate(forms):
        for v in variants:
            key = identity(v)
            if key in owners:
                a, b = find(i), find(owners[key])
                if a != b:
                    parent[a] = b
            else:
                owners[key] = i
    groups = {}
    for i, name in enumerate(names):
        groups.setdefault(find(i), []).append(i)
    entries = []
    for members in groups.values():
        unique = {}
        for i in members:
            for v in forms[i]:
                unique.setdefault(identity(v), v)
        values = list(unique.values())
        if not values:
            raise ValueError("Не удалось выделить название объекта.")
        label = values[0]
        entries.append(
            {
                "canonical": label,
                "forms": values,
                "source_names": [names[i] for i in members],
            }
        )
    return entries


def adaptive_count(text):
    words = WORD.findall(text)
    letters = sum(c.isalpha() for c in text)
    if len(words) <= 1:
        return max(8, min(24, letters * 2 + 6))
    return max(80, min(400, letters * 10 + (len(words) - 1) * 40))


def keyboard():
    positions = {
        c: (i + offset, j)
        for j, (row, offset) in enumerate(
            [("йцукенгшщзхъ", 0), ("фывапролджэ", 0.25), ("ячсмитьбю", 0.75)]
        )
        for i, c in enumerate(row)
    }
    return {
        c: "".join(
            sorted(
                (
                    d
                    for d, (xx, yy) in positions.items()
                    if d != c and abs(x - xx) <= 1.1 and abs(y - yy) <= 1
                ),
                key=lambda d: (
                    (positions[d][0] - x) ** 2 + (positions[d][1] - y) ** 2,
                    d,
                ),
            )
        )
        for c, (x, y) in positions.items()
    }


NEIGHBORS = keyboard()


class Edit(NamedTuple):
    start: int
    end: int
    replacement: str
    operation: str
    word: int


class Variant(NamedTuple):
    value: str
    source_form: str
    operations: tuple
    word_indices: tuple


def word_edits(text):
    edits = []
    words = list(WORD.finditer(text))
    for wi, match in enumerate(words):
        value = match[0]
        start = match.start()
        if sum(c.isalpha() for c in value) < 3:
            continue
        for i, c in enumerate(value):
            if not c.isalpha():
                continue
            p = start + i
            segment_length = len(value[: i + 1].rsplit("-", 1)[-1]) + len(
                value[i + 1 :].split("-", 1)[0]
            )
            if segment_length >= 4:
                edits.append(Edit(p, p + 1, "", "delete_letter", wi))
            if (i == 0 or value[i - 1] != c) and (
                i + 1 == len(value) or value[i + 1] != c
            ):
                edits.append(Edit(p, p + 1, c + c, "repeat_letter", wi))
            if i + 1 < len(value) and value[i + 1].isalpha() and value[i + 1] != c:
                edits.append(Edit(p, p + 2, value[i + 1] + c, "transpose_letters", wi))
            for letter in NEIGHBORS.get(c, "")[:4]:
                edits.append(Edit(p, p + 1, letter, "keyboard_substitution", wi))
                if len(value) >= 6:
                    edits.append(Edit(p, p, letter, "insert_letter", wi))
            for letter in PHONETIC.get(c, ""):
                edits.append(Edit(p, p + 1, letter, "phonetic_substitution", wi))
    for i, c in enumerate(text):
        if (
            c == " "
            and i
            and i + 1 < len(text)
            and text[i - 1].isalpha()
            and text[i + 1].isalpha()
        ):
            edits.append(Edit(i, i + 1, "", "remove_space", -1))
    return edits


def apply_edits(text, edits):
    for e in sorted(edits, key=lambda x: x.start, reverse=True):
        text = text[: e.start] + e.replacement + text[e.end :]
    return text


def rank_singles(form, seed):
    """Balance positions across words; operation mix favors common keyboard errors."""
    text = norm(form)
    rng = rng_for(seed, form)
    buckets = defaultdict(list)
    for edit in word_edits(text):
        buckets[(edit.word, edit.operation)].append(edit)
    for values in buckets.values():
        rng.shuffle(values)
    schedule = [op for op, weight in WEIGHTS.items() for _ in range(weight)]
    word_ids = sorted({word for word, op in buckets})
    result = []
    seen = {identity(form)}
    while any(buckets.values()):
        for op in schedule:
            for word in word_ids:
                values = buckets[(word, op)]
                if not values:
                    continue
                edit = values.pop()
                value = apply_edits(text, [edit])
                key = identity(value)
                if key not in seen:
                    seen.add(key)
                    result.append((Variant(value, form, (op,), (word,)), edit))
    return result


def candidate_pool(entry, seed):
    one = []
    two = []
    seen = set()
    target = adaptive_count(entry["canonical"])
    forms = entry["forms"]
    single_by_form = []
    double_by_form = []
    for form in forms:
        singles = rank_singles(form, seed)
        single_by_form.append([v for v, e in singles])
        letters = sum(c.isalpha() for c in form)
        by_word = defaultdict(list)
        for variant, edit in singles:
            if edit.word >= 0:
                by_word[edit.word].append(edit)
        doubles = []
        local = set()
        rng = rng_for(seed, form + "double")
        if len(by_word) > 1 and letters >= 8:
            word_pairs = list(itertools.combinations(sorted(by_word), 2))
            rng.shuffle(word_pairs)
            # Only one edit per affected word; limit pair candidates before materializing.
            for wi, wj in word_pairs:
                a, b = by_word[wi], by_word[wj]
                choices = list(
                    itertools.product(range(min(len(a), 40)), range(min(len(b), 40)))
                )
                rng.shuffle(choices)
                for ia, ib in choices[: target * 2]:
                    ea, eb = a[ia], b[ib]
                    if (2 / letters) > 0.25:
                        continue
                    value = apply_edits(norm(form), [ea, eb])
                    key = identity(value)
                    if key not in local:
                        local.add(key)
                        doubles.append(
                            Variant(value, form, (ea.operation, eb.operation), (wi, wj))
                        )
            rng.shuffle(doubles)
        double_by_form.append(doubles[: target * 3])
    for groups, output in ((single_by_form, one), (double_by_form, two)):
        for row in itertools.zip_longest(*groups):
            for v in row:
                if v is not None and identity(v.value) not in seen:
                    seen.add(identity(v.value))
                    output.append(v)
    # Favor one-error examples. Refill from available candidates if a form is too short.
    single_quota = math.ceil(target * 0.65)
    ranked = (
        one[:single_quota]
        + two[: target - single_quota]
        + one[single_quota:]
        + two[target - single_quota :]
    )
    return ranked[: target * 3]


def build_dataset(
    entries, seed=42, on_progress: Callable[[int, int], None] | None = None
):
    if not entries:
        raise ValueError("Нет объектов.")
    accepted = {
        identity(n)
        for e in entries
        for n in [e["canonical"], *e["forms"], *e["source_names"]]
    }
    # Each spelling/synonym gets its own complexity budget, but shares a classifier target.
    index = {
        form: {
            "canonical": form,
            "forms": [form],
            "source_names": entry["source_names"],
            "target": entry["canonical"],
        }
        for entry in entries
        for form in entry["forms"]
    }
    labels = list(index)
    if len(labels) != sum(len(e["forms"]) for e in entries):
        raise ValueError("Названия повторяются между классами.")
    targets = {n: adaptive_count(n) for n in labels}
    selected = {n: {} for n in labels}
    owners = {}
    ambiguous = set()
    rejected = set()
    cursor = defaultdict(int)
    pending = deque(labels)
    queued = set(labels)
    # Keep only the current object's candidate pool in memory, not all 1500 pools.
    visited = set()
    while pending:
        if on_progress:
            on_progress(len(visited), len(labels))
        label = pending.popleft()
        queued.discard(label)
        pool = candidate_pool(index[label], seed)
        while len(selected[label]) < targets[label] and cursor[label] < len(pool):
            v = pool[cursor[label]]
            cursor[label] += 1
            key = identity(v.value)
            if key in accepted:
                rejected.add(key)
                continue
            if key in ambiguous:
                continue
            owner = owners.get(key)
            if owner is not None:
                if owner != label:
                    selected[owner].pop(key)
                    owners.pop(key)
                    ambiguous.add(key)
                    if owner not in queued:
                        pending.append(owner)
                        queued.add(owner)
                continue
            owners[key] = label
            selected[label][key] = v
        visited.add(label)
    if on_progress:
        on_progress(len(visited), len(labels))
    report = {
        "schema_version": 2,
        "seed": seed,
        "source_names": sum(len(e["source_names"]) for e in entries),
        "classes": len(entries),
        "forms_count": len(labels),
        "variants": sum(len(v) for v in selected.values()),
        "policy": {
            "single_word": "8–24 variants depending on length",
            "phrases": "80–400 depending on words and letters",
            "max_errors": 2,
            "two_error_policy": "one error in each of two different words; at least 8 letters; <=25% edits",
            "single_error_target_fraction": 0.65,
            "space_errors": "only missing interword spaces; no artificial word splitting",
        },
        "merged_source_labels": sum(len(e["source_names"]) for e in entries)
        - len(entries),
        "rejected_correct_forms": len(rejected),
        "ambiguous_variants_removed": len(ambiguous),
        "shortfalls": {
            n: {"requested": targets[n], "actual": len(v)}
            for n, v in selected.items()
            if len(v) < targets[n]
        },
        "per_object": {
            n: {
                "requested": targets[n],
                "actual": len(v),
                "forms": index[n]["forms"],
                "one_error": sum(len(x.operations) == 1 for x in v.values()),
                "two_errors": sum(len(x.operations) == 2 for x in v.values()),
            }
            for n, v in selected.items()
        },
        "counts_by_error_count": dict(
            Counter(
                str(len(v.operations))
                for rows in selected.values()
                for v in rows.values()
            )
        ),
        "counts_by_error_type": dict(
            Counter(
                op
                for rows in selected.values()
                for v in rows.values()
                for op in v.operations
            )
        ),
        "source_homoglyph_repairs": [
            {"original": n, "normalized": fix_homoglyphs(n)}
            for e in entries
            for n in e["source_names"]
            if fix_homoglyphs(n) != n
        ],
        "quality_note": "Synthetic heuristics; no claim of real-user error probabilities or measured classifier accuracy. Source taxonomy is not independently verified.",
    }
    validate(entries, selected)
    return selected, report


def one_edit(a, b):
    if len(a) == len(b):
        changed = [i for i in range(len(a)) if a[i] != b[i]]
        return len(changed) == 1 or (
            len(changed) == 2
            and changed[1] == changed[0] + 1
            and a[changed[0]] == b[changed[1]]
            and a[changed[1]] == b[changed[0]]
        )
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) != 1:
        return False
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1 :]


def validate(entries, selected):
    accepted = {
        identity(f)
        for e in entries
        for f in [e["canonical"], *e["forms"], *e["source_names"]]
    }
    seen = set()
    for label, rows in selected.items():
        for key, v in rows.items():
            if key in accepted or key in seen:
                raise ValueError(
                    "Повтор, неоднозначность или правильное название среди ошибок."
                )
            if not 1 <= len(v.operations) <= 2:
                raise ValueError("Число ошибок вне диапазона.")
            if len(v.operations) == 1 and not one_edit(norm(v.source_form), v.value):
                raise ValueError("Заявленная одна ошибка не подтверждается.")
            if len(v.operations) == 2:
                original = WORD.findall(norm(v.source_form))
                changed = WORD.findall(v.value)
                if len(original) != len(changed):
                    raise ValueError(f"Две ошибки нарушили границы слов: {v!r}")
                differences = [
                    i for i, (a, b) in enumerate(zip(original, changed)) if a != b
                ]
                if len(differences) != 2 or not all(
                    one_edit(original[i], changed[i]) for i in differences
                ):
                    raise ValueError("Неправильная комбинация двух ошибок.")
            seen.add(key)
