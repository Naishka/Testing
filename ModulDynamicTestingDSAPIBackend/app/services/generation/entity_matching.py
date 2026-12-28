"""Conservative Russian entity matching; never equate a substring with an entity."""
import re
from functools import lru_cache

import pymorphy3


@lru_cache(maxsize=1)
def _morph():
    return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=8192)
def _lemma(word):
    return _morph().parse(word)[0].normal_form.replace("ё", "е")


def tokens(text):
    if not isinstance(text, str):
        return ()
    return tuple(re.findall(r"[\w]+", text.casefold().replace("ё", "е")))


def normalized_name(text):
    return tuple(_lemma(word) for word in tokens(text))


def same_entity(actual, expected, aliases=()):
    actual = normalized_name(actual)
    return bool(actual) and any(
        actual == normalized_name(name) for name in (expected, *aliases) if name
    )


def contains_entity(text, name):
    words, entity = normalized_name(text), normalized_name(name)
    return bool(entity) and any(
        words[i:i + len(entity)] == entity for i in range(len(words) - len(entity) + 1)
    )


def question_issues(question, expected_object, geo_name=None):
    """Structural checks only: passing does not certify grammar or semantic equivalence."""
    if not isinstance(question, str) or not question.strip():
        return ["empty_question"]
    issues = []
    if re.search(r"<[^>]+>", question):
        issues.append("unresolved_placeholder")
    if "|" in question:
        issues.append("unexpected_dialogue")
    if expected_object is not None and not contains_entity(question, expected_object):
        issues.append("expected_object_missing")
    if geo_name and not contains_entity(question, geo_name):
        issues.append("expected_geo_missing")
    return issues
