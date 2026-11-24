"""The closed set of built-in methods on Text, Number, and array values.

A method call is ``value.method(name: argument)``. Methods are pure,
deterministic, and total over their checked types, so they need no host
authority and replay like any other pure expression. The checker resolves a
call from the receiver's type and the method name; the runtime evaluates the
same table, so there is no method the checker accepts that cannot run.

This table is the built-in surface on Text, Number, arrays, maps and sets. A
record's methods are its own `fn NAME(self, ...)`, resolved from the record and
from any `shape` it satisfies, so they are not here.
"""

from __future__ import annotations

import datetime
import difflib
import functools
import math
import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from . import learning_ops, matrices

#: The element type of the receiving array, in a signature.
ELEMENT = "$element"
#: A receiver that is any array.
ANY_ARRAY = "$array"
#: The receiver's own type, as a parameter or result.
RECEIVER = "$receiver"
#: A receiver that is any optional `T?`; ELEMENT is then `T`.
ANY_OPTIONAL = "$optional"
#: A receiver that is any map `T{}`; ELEMENT is then `T`.
ANY_MAP = "$map"
#: A receiver that is any set `T#`; ELEMENT is then `T`.
ANY_SET = "$set"
#: A parameter that names a field of the array's record element, written as
#: a text literal and checked against the record: `orders.sort_by(field:
#: "total")`. The part after the colon lists the field types allowed.
FIELD_SORTABLE = "$field:Number|Text"
FIELD_NUMBER = "$field:Number"
FIELD_TEXT = "$field:Text"
#: Building a map with more entries than this fails the run instead.
MAX_MAP_ENTRIES = 100_000
_NUMBER_TEXT = re.compile(r"-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?\Z")
#: Building an array longer than this fails the run instead.
MAX_ARRAY_LENGTH = 1_000_000
#: Splitting cannot produce more parts than this; it fails instead.
#: The most parts `split`, `words` and `chars` give: room for a whole
#: paper, still a bound.
MAX_SPLIT_PARTS = 100_000
#: A replace that would make a text longer than this fails instead.
MAX_TEXT_LENGTH = 10_000_000
_SCALARS = ("Text", "Number", "Bool", "Null")


def did_you_mean(name: str, candidates: Iterable[str]) -> str:
    """A trailing hint naming the closest known spelling, or nothing."""

    close = difflib.get_close_matches(name, sorted(set(candidates)), n=1, cutoff=0.7)
    return f" Did you mean {close[0]!r}?" if close and close[0] != name else ""


def format_number(value: float) -> str:
    """Whole numbers print without a decimal point, like `Text + Number`."""

    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class MethodError(ValueError):
    """A method call is not part of the built-in set or is used incorrectly."""


@dataclass(frozen=True)
class Method:
    receiver: str
    name: str
    parameters: tuple[tuple[str, str], ...]
    returns: str
    apply: Callable[..., Any]


def _split(text: str, separator: str) -> list[str]:
    if separator == "":
        raise RuntimeError("split needs a non-empty separator")
    parts = text.split(separator)
    if len(parts) > MAX_SPLIT_PARTS:
        raise RuntimeError(f"split produced more than {MAX_SPLIT_PARTS} parts")
    return parts


def _whole(value: float, name: str) -> int:
    # round is half-up, so 2.5 rounds to 3 and -2.5 to -2, on every platform.
    if name == "round":
        return math.floor(value + 0.5)
    return int(getattr(math, name)(value))


def _bounded(items: list[Any]) -> list[Any]:
    if len(items) > MAX_ARRAY_LENGTH:
        raise RuntimeError(f"array would exceed {MAX_ARRAY_LENGTH} elements")
    return items


def _slice(value: Any, start: Any, end: Any) -> Any:
    for bound in (start, end):
        if isinstance(bound, bool) or bound != int(bound):
            raise RuntimeError("slice positions must be whole numbers")
    first, last = int(start), int(end)
    if not 0 <= first <= last <= len(value):
        raise RuntimeError(
            f"slice {first} to {last} is outside a value of length {len(value)}"
        )
    return value[first:last]


def _wave(value: float, name: str) -> float:
    # Degrees in, and rounded, so that the same program gives the same
    # numbers on every computer and a recorded run replays exactly.
    result = getattr(math, name)(math.radians(value))
    return round(result, 9) + 0.0


def _sqrt(value: float) -> float:
    if value < 0:
        raise RuntimeError("sqrt needs a number that is not negative")
    return round(math.sqrt(value), 9)


def _count(count: Any, name: str) -> int:
    if isinstance(count, bool) or count != int(count) or count < 0:
        raise RuntimeError(f"{name} needs a whole number that is not negative")
    return int(count)


def _take(value: Any, count: Any) -> Any:
    # Unlike slice, asking for more than there is gives all there is.
    return value[: _count(count, "take")]


def _drop(value: Any, count: Any) -> Any:
    return value[_count(count, "drop") :]


def _words(text: str) -> list[str]:
    parts = text.split()
    if len(parts) > MAX_SPLIT_PARTS:
        raise RuntimeError(f"words produced more than {MAX_SPLIT_PARTS} parts")
    return parts


def _replace(text: str, old: str, new: str) -> str:
    if old == "":
        raise RuntimeError("replace needs a non-empty text to look for")
    replaced = text.replace(old, new)
    if len(replaced) > MAX_TEXT_LENGTH:
        raise RuntimeError(f"replace would exceed {MAX_TEXT_LENGTH} characters")
    return replaced


def _to_number(text: str) -> int | float | None:
    """Read a decimal number written as Kosika writes them, else nothing."""

    trimmed = text.strip()
    if not _NUMBER_TEXT.match(trimmed):
        return None
    return float(trimmed) if any(ch in trimmed for ch in ".eE") else int(trimmed)


def _require(value: Any) -> Any:
    if value is None:
        raise RuntimeError("value() was called on an absent value")
    return value


#: A number range longer than this fails the run instead.
MAX_RANGE_LENGTH = 1_000_000


def _range(start: Any, end: Any, inclusive: bool) -> list[int]:
    for bound in (start, end):
        if isinstance(bound, bool) or bound != int(bound):
            raise RuntimeError("a range needs whole numbers")
    first, last = int(start), int(end) + (1 if inclusive else 0)
    if last - first > MAX_RANGE_LENGTH:
        raise RuntimeError(f"range would exceed {MAX_RANGE_LENGTH} numbers")
    return list(range(first, last))


def _array_set(items: list[Any], key: Any, value: Any) -> list[Any]:
    if isinstance(key, bool) or key != int(key) or not 0 <= key < len(items):
        raise RuntimeError(
            f"position {format_number(key)} is outside an array of length {len(items)}"
        )
    updated = list(items)
    updated[int(key)] = value
    return updated


def _map_set(entries: dict[str, Any], key: str, value: Any) -> dict[str, Any]:
    updated = {**entries, key: value}
    if len(updated) > MAX_MAP_ENTRIES:
        raise RuntimeError(f"map would exceed {MAX_MAP_ENTRIES} entries")
    return updated


def _unique(items: list[Any]) -> list[Any]:
    kept: list[Any] = []
    for item in items:
        if not _contains(kept, item):
            kept.append(item)
    return kept


def _element_rank(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return 1
    if isinstance(value, str):
        return 2
    return 3


def _element_order(left: Any, right: Any) -> int:
    """The one order a set keeps: false before true, numbers by value, text
    by its characters. Both engines sort by exactly this."""

    left_rank, right_rank = _element_rank(left), _element_rank(right)
    if left_rank != right_rank:
        return -1 if left_rank < right_rank else 1
    if left_rank == 3:
        return 0
    return (left > right) - (left < right)


def set_of(items: Iterable[Any]) -> list[Any]:
    """A set's value: its elements once each, in their one order."""

    kept: list[Any] = []
    for item in items:
        if not _contains(kept, item):
            kept.append(item)
    if len(kept) > MAX_ARRAY_LENGTH:
        raise RuntimeError(f"set would exceed {MAX_ARRAY_LENGTH} elements")
    return sorted(kept, key=functools.cmp_to_key(_element_order))


def _set_has(items: list[Any], item: Any) -> bool:
    """Membership that is right whatever order the value arrived in.

    A set built here is kept in one order, and one that arrives from outside
    is made one as it enters (`kosika/sets.py`), so a binary search finds what
    is there in O(log n). The walk cannot name a shape it does not match, and
    such a value keeps the order its source gave it: a miss is not proof of
    absence, and only then does this fall back to every element.
    """

    low, high = 0, len(items)
    while low < high:
        middle = (low + high) // 2
        order = _element_order(items[middle], item)
        if order == 0:
            return True
        if order < 0:
            low = middle + 1
        else:
            high = middle
    return _contains(items, item)


def _set_add(items: list[Any], item: Any) -> list[Any]:
    return set_of([*items, item])


def _set_remove(items: list[Any], item: Any) -> list[Any]:
    return [kept for kept in items if not _contains([kept], item)]


def _set_union(items: list[Any], other: list[Any]) -> list[Any]:
    return set_of([*items, *other])


def _set_intersect(items: list[Any], other: list[Any]) -> list[Any]:
    return [kept for kept in items if _set_has(other, kept)]


def _best(items: list[Any], field: str, largest: bool) -> Any:
    if not items:
        return None
    # max/min keep the first of equal elements, so ties are deterministic.
    pick = max if largest else min
    return pick(items, key=lambda item: item[field])


def _group_by(items: list[Any], field: str) -> dict[str, list[Any]]:
    groups: dict[str, list[Any]] = {}
    for item in items:
        groups.setdefault(item[field], []).append(item)
    return groups


#: A whole power may not be larger than this, so a result stays a size a
#: person could read and a run cannot be made to work for ever.
MAX_POWER = 1000


def _power(base: Any, exponent: Any) -> Any:
    """A number raised to a power. Whole numbers stay exact; a power that
    is not whole goes through decimals and is rounded to nine places."""

    if exponent == int(exponent):
        times = int(exponent)
        if abs(times) > MAX_POWER:
            raise RuntimeError(
                f"power needs an exponent between -{MAX_POWER} and {MAX_POWER}"
            )
        if times < 0 and base == 0:
            raise RuntimeError("0 cannot be raised to a negative power")
        try:
            if times >= 0:
                result = base**times
            elif isinstance(base, int):
                result = 1 / (base**-times)
            else:
                result = base**times
        except OverflowError:
            raise RuntimeError("power gives a number too large to hold") from None
        if isinstance(result, float):
            if math.isinf(result) or math.isnan(result):
                raise RuntimeError("power gives a number too large to hold")
            result = round(result, 9)
            return (
                int(result) if result == int(result) and abs(result) < 1e15 else result
            )
        return result
    if base < 0:
        raise RuntimeError("power needs a whole exponent when the number is negative")
    try:
        result = round(float(base) ** float(exponent), 9)
    except (OverflowError, ZeroDivisionError):
        raise RuntimeError("power gives a number too large to hold") from None
    return int(result) if result == int(result) and abs(result) < 1e15 else result


def _index_of(items: list[Any], item: Any) -> int | None:
    # Same rule as `==` and `contains`: true is never equal to 1.
    for position, candidate in enumerate(items):
        if isinstance(candidate, bool) == isinstance(item, bool) and candidate == item:
            return position
    return None


def _text_index_of(text: str, part: str) -> int | None:
    if part == "":
        raise RuntimeError("index_of needs a non-empty text to look for")
    position = text.find(part)
    return None if position < 0 else position


def _lines(text: str) -> list[str]:
    """A text as its lines, without their line ends. A file is read this
    way, so the limit is that of any array, not the small one of `split`."""

    return _bounded(text.splitlines())


def _chars(text: str) -> list[str]:
    if len(text) > MAX_SPLIT_PARTS:
        raise RuntimeError(f"chars produced more than {MAX_SPLIT_PARTS} parts")
    return list(text)


def _pad(text: str, width: Any, fill: str, left: bool) -> str:
    name = "pad_left" if left else "pad_right"
    if isinstance(width, bool) or width != int(width) or width < 0:
        raise RuntimeError(f"{name} needs a whole width that is not negative")
    if len(fill) != 1:
        raise RuntimeError(f"{name} needs exactly one character to fill with")
    if width > MAX_TEXT_LENGTH:
        raise RuntimeError(f"{name} would exceed {MAX_TEXT_LENGTH} characters")
    return text.rjust(int(width), fill) if left else text.ljust(int(width), fill)


def _contains(items: list[Any], item: Any) -> bool:
    # Same rule as `==`: true is never equal to 1.
    return any(
        isinstance(candidate, bool) == isinstance(item, bool) and candidate == item
        for candidate in items
    )


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:].lower()


def _count_part(text: str, part: str) -> int:
    if not part:
        raise RuntimeError("count needs a part that is not empty")
    return text.count(part)


def _repeat(text: str, times: Any) -> str:
    count = _count(times, "repeat")
    if len(text) * count > MAX_TEXT_LENGTH:
        raise RuntimeError(f"repeat would exceed {MAX_TEXT_LENGTH} characters")
    return text * count


def _clamp(value: Any, low: Any, high: Any) -> Any:
    if low > high:
        raise RuntimeError("clamp needs low to be no more than high")
    return low if value < low else high if value > high else value


def _log(value: Any) -> float:
    if value <= 0:
        raise RuntimeError("log needs a number above zero")
    return round(math.log(value), 9) + 0.0


def _exp(value: Any) -> float:
    try:
        return round(math.exp(value), 9) + 0.0
    except OverflowError as exc:
        raise RuntimeError("exp gives a number too large") from exc


def _to_fixed(value: Any, digits: Any) -> str:
    if isinstance(digits, bool) or digits != int(digits) or not 0 <= digits <= 20:
        raise RuntimeError("to_fixed needs a whole number of digits from 0 to 20")
    return f"{float(value):.{int(digits)}f}"


def _count_item(items: list[Any], item: Any) -> int:
    return sum(
        1
        for candidate in items
        if isinstance(candidate, bool) == isinstance(item, bool) and candidate == item
    )


_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _date(text: str, name: str) -> datetime.date:
    """A date written YYYY-MM-DD, as `now` gives one."""

    try:
        if not _DATE.fullmatch(text):
            raise ValueError
        return datetime.date(int(text[:4]), int(text[5:7]), int(text[8:]))
    except ValueError:
        raise RuntimeError(
            f"{name} needs a date written YYYY-MM-DD, got {text!r}"
        ) from None


def _add_days(text: str, days: Any) -> str:
    if isinstance(days, bool) or days != int(days):
        raise RuntimeError("add_days needs a whole number of days")
    try:
        return (
            _date(text, "add_days") + datetime.timedelta(days=int(days))
        ).isoformat()
    except OverflowError:
        raise RuntimeError("add_days goes past the years 1 to 9999") from None


def _days_until(text: str, other: str) -> int:
    return (_date(other, "days_until") - _date(text, "days_until")).days


METHODS: tuple[Method, ...] = (
    Method("Text", "length", (), "Number", lambda text: len(text)),
    Method("Text", "upper", (), "Text", lambda text: text.upper()),
    Method("Text", "lower", (), "Text", lambda text: text.lower()),
    Method("Text", "trim", (), "Text", lambda text: text.strip()),
    Method("Text", "trim_start", (), "Text", lambda text: text.lstrip()),
    Method("Text", "trim_end", (), "Text", lambda text: text.rstrip()),
    Method(
        "Text", "contains", (("part", "Text"),), "Bool", lambda text, part: part in text
    ),
    Method(
        "Text",
        "starts_with",
        (("prefix", "Text"),),
        "Bool",
        lambda text, prefix: text.startswith(prefix),
    ),
    Method(
        "Text",
        "ends_with",
        (("suffix", "Text"),),
        "Bool",
        lambda text, suffix: text.endswith(suffix),
    ),
    Method("Text", "split", (("separator", "Text"),), "Text[]", _split),
    Method("Number", "floor", (), "Number", lambda value: _whole(value, "floor")),
    Method("Number", "ceil", (), "Number", lambda value: _whole(value, "ceil")),
    Method("Number", "round", (), "Number", lambda value: _whole(value, "round")),
    Method(ANY_ARRAY, "length", (), "Number", lambda items: len(items)),
    Method(
        ANY_ARRAY,
        "append",
        (("item", ELEMENT),),
        RECEIVER,
        lambda items, item: _bounded([*items, item]),
    ),
    Method(
        ANY_ARRAY,
        "concat",
        (("other", RECEIVER),),
        RECEIVER,
        lambda items, other: _bounded([*items, *other]),
    ),
    Method(ANY_ARRAY, "reverse", (), RECEIVER, lambda items: list(reversed(items))),
    Method(ANY_ARRAY, "unique", (), RECEIVER, _unique),
    Method("Number[]", "sort", (), RECEIVER, lambda items: sorted(items)),
    Method("Text[]", "sort", (), RECEIVER, lambda items: sorted(items)),
    Method("Number[]", "sum", (), "Number", lambda items: sum(items)),
    Method("Number[]", "min", (), "Number?", lambda items: min(items, default=None)),
    Method("Number[]", "max", (), "Number?", lambda items: max(items, default=None)),
    Method(
        "Number[]",
        "average",
        (),
        "Number?",
        lambda items: sum(items) / len(items) if items else None,
    ),
    Method(
        ANY_ARRAY,
        "sort_by",
        (("field", FIELD_SORTABLE),),
        RECEIVER,
        lambda items, field: sorted(items, key=lambda item: item[field]),
    ),
    Method(
        ANY_ARRAY,
        "sum_by",
        (("field", FIELD_NUMBER),),
        "Number",
        lambda items, field: sum(item[field] for item in items),
    ),
    Method(
        ANY_ARRAY,
        "min_by",
        (("field", FIELD_SORTABLE),),
        ELEMENT + "?",
        lambda items, field: _best(items, field, False),
    ),
    Method(
        ANY_ARRAY,
        "max_by",
        (("field", FIELD_SORTABLE),),
        ELEMENT + "?",
        lambda items, field: _best(items, field, True),
    ),
    Method(ANY_ARRAY, "group_by", (("field", FIELD_TEXT),), RECEIVER + "{}", _group_by),
    Method(
        ANY_ARRAY, "slice", (("start", "Number"), ("end", "Number")), RECEIVER, _slice
    ),
    Method("Text", "slice", (("start", "Number"), ("end", "Number")), "Text", _slice),
    Method("Number", "to_text", (), "Text", lambda value: format_number(value)),
    Method(
        "Number",
        "to",
        (("end", "Number"),),
        "Number[]",
        lambda start, end: _range(start, end, True),
    ),
    Method(
        "Number",
        "until",
        (("end", "Number"),),
        "Number[]",
        lambda start, end: _range(start, end, False),
    ),
    Method(
        ANY_ARRAY,
        "set",
        (("key", "Number"), ("value", ELEMENT)),
        RECEIVER,
        _array_set,
    ),
    Method(
        "Number",
        "min",
        (("other", "Number"),),
        "Number",
        lambda a, b: b if b < a else a,
    ),
    Method(
        "Number",
        "max",
        (("other", "Number"),),
        "Number",
        lambda a, b: b if b > a else a,
    ),
    Method("Text", "to_number", (), "Number?", _to_number),
    Method(
        ANY_ARRAY, "first", (), ELEMENT + "?", lambda items: items[0] if items else None
    ),
    Method(
        ANY_ARRAY, "last", (), ELEMENT + "?", lambda items: items[-1] if items else None
    ),
    Method(
        ANY_OPTIONAL,
        "or",
        (("default", ELEMENT),),
        ELEMENT,
        lambda value, default: default if value is None else value,
    ),
    Method(ANY_OPTIONAL, "exists", (), "Bool", lambda value: value is not None),
    Method(ANY_OPTIONAL, "value", (), ELEMENT, _require),
    Method(
        ANY_MAP,
        "get",
        (("key", "Text"),),
        ELEMENT + "?",
        lambda entries, key: entries.get(key),
    ),
    Method(
        ANY_MAP, "has", (("key", "Text"),), "Bool", lambda entries, key: key in entries
    ),
    Method(ANY_MAP, "set", (("key", "Text"), ("value", ELEMENT)), RECEIVER, _map_set),
    Method(
        ANY_MAP,
        "remove",
        (("key", "Text"),),
        RECEIVER,
        lambda entries, key: {k: v for k, v in entries.items() if k != key},
    ),
    Method(ANY_MAP, "keys", (), "Text[]", lambda entries: list(entries)),
    Method(
        ANY_MAP, "values", (), ELEMENT + "[]", lambda entries: list(entries.values())
    ),
    Method(ANY_MAP, "length", (), "Number", lambda entries: len(entries)),
    Method(ANY_SET, "has", (("item", ELEMENT),), "Bool", _set_has),
    Method(ANY_SET, "add", (("item", ELEMENT),), RECEIVER, _set_add),
    Method(ANY_SET, "remove", (("item", ELEMENT),), RECEIVER, _set_remove),
    Method(ANY_SET, "union", (("other", RECEIVER),), RECEIVER, _set_union),
    Method(ANY_SET, "intersect", (("other", RECEIVER),), RECEIVER, _set_intersect),
    Method(ANY_SET, "items", (), ELEMENT + "[]", lambda items: list(items)),
    Method(ANY_SET, "length", (), "Number", lambda items: len(items)),
    Method(ANY_ARRAY, "contains", (("item", ELEMENT),), "Bool", _contains),
    Method("Number", "sin", (), "Number", lambda value: _wave(value, "sin")),
    Method("Number", "cos", (), "Number", lambda value: _wave(value, "cos")),
    Method("Number", "sqrt", (), "Number", _sqrt),
    Method("Number", "abs", (), "Number", lambda value: abs(value)),
    Method("Number", "power", (("exponent", "Number"),), "Number", _power),
    Method("Number", "is_whole", (), "Bool", lambda value: value == int(value)),
    Method(ANY_ARRAY, "index_of", (("item", ELEMENT),), "Number?", _index_of),
    Method("Text", "index_of", (("part", "Text"),), "Number?", _text_index_of),
    Method("Text", "chars", (), "Text[]", _chars),
    Method("Text", "lines", (), "Text[]", _lines),
    Method(
        "Text",
        "pad_left",
        (("width", "Number"), ("fill", "Text")),
        "Text",
        lambda text, width, fill: _pad(text, width, fill, True),
    ),
    Method(
        "Text",
        "pad_right",
        (("width", "Number"), ("fill", "Text")),
        "Text",
        lambda text, width, fill: _pad(text, width, fill, False),
    ),
    Method("Text", "is_empty", (), "Bool", lambda text: len(text) == 0),
    Method(ANY_ARRAY, "is_empty", (), "Bool", lambda items: len(items) == 0),
    Method("Text", "take", (("count", "Number"),), "Text", _take),
    Method(ANY_ARRAY, "take", (("count", "Number"),), RECEIVER, _take),
    Method("Text", "drop", (("count", "Number"),), "Text", _drop),
    Method(ANY_ARRAY, "drop", (("count", "Number"),), RECEIVER, _drop),
    Method("Text", "words", (), "Text[]", _words),
    Method("Text", "replace", (("old", "Text"), ("new", "Text")), "Text", _replace),
    Method(
        "Text",
        "trim_marks",
        (("marks", "Text"),),
        "Text",
        lambda text, marks: text.strip(marks + " \t\r\n"),
    ),
    Method(
        "Text[]",
        "join",
        (("separator", "Text"),),
        "Text",
        lambda items, separator: separator.join(items),
    ),
    # Vectors and matrices. A vector is a Number[], a matrix a Number[][].
    # The arithmetic is in kosika.matrices: exact for whole numbers, and done
    # by NumPy for decimals when it is installed.
    Method(
        "Number[]", "plus", (("other", "Number[]"),), "Number[]", matrices.vector_plus
    ),
    Method(
        "Number[]", "minus", (("other", "Number[]"),), "Number[]", matrices.vector_minus
    ),
    Method(
        "Number[]", "scaled", (("by", "Number"),), "Number[]", matrices.vector_scaled
    ),
    Method("Number[]", "dot", (("other", "Number[]"),), "Number", matrices.dot),
    Method("Number[]", "cross", (("other", "Number[]"),), "Number[]", matrices.cross),
    Method("Number[]", "norm", (), "Number", matrices.norm),
    Method("Number[]", "mean", (), "Number", matrices.mean),
    Method("Number", "identity", (), "Number[][]", matrices.identity),
    Method("Number", "zeros", (("columns", "Number"),), "Number[][]", matrices.zeros),
    Method("Number[][]", "rows", (), "Number", lambda m: matrices.shape(m)[0]),
    Method("Number[][]", "columns", (), "Number", lambda m: matrices.shape(m)[1]),
    Method("Number[][]", "transpose", (), "Number[][]", matrices.transpose),
    Method(
        "Number[][]", "plus", (("other", "Number[][]"),), "Number[][]", matrices.plus
    ),
    Method(
        "Number[][]", "minus", (("other", "Number[][]"),), "Number[][]", matrices.minus
    ),
    Method("Number[][]", "scaled", (("by", "Number"),), "Number[][]", matrices.scaled),
    Method(
        "Number[][]", "times", (("other", "Number[][]"),), "Number[][]", matrices.times
    ),
    Method(
        "Number[][]", "apply", (("vector", "Number[]"),), "Number[]", matrices.apply
    ),
    Method(
        "Number[][]", "power", (("exponent", "Number"),), "Number[][]", matrices.power
    ),
    Method("Number[][]", "trace", (), "Number", matrices.trace),
    Method("Number[][]", "determinant", (), "Number", matrices.determinant),
    Method("Number[][]", "inverse", (), "Number[][]", matrices.inverse),
    Method("Number[][]", "solve", (("right", "Number[]"),), "Number[]", matrices.solve),
    # Relations and graphs, as matrices of 0s and 1s.
    Method("Number[][]", "is_reflexive", (), "Bool", matrices.is_reflexive),
    Method("Number[][]", "is_symmetric", (), "Bool", matrices.is_symmetric),
    Method("Number[][]", "is_antisymmetric", (), "Bool", matrices.is_antisymmetric),
    Method("Number[][]", "is_transitive", (), "Bool", matrices.is_transitive),
    Method(
        "Number[][]",
        "bool_times",
        (("other", "Number[][]"),),
        "Number[][]",
        matrices.bool_times,
    ),
    Method("Number[][]", "closure", (), "Number[][]", matrices.closure),
    # What a model learns with, a whole batch in one call (learning_ops.py).
    Method(
        "Number[][]",
        "each_times",
        (("other", "Number[][]"),),
        "Number[][]",
        learning_ops.each_times,
    ),
    Method("Number[][]", "tanh", (), "Number[][]", learning_ops.tanh),
    Method("Number[][]", "tanh_slope", (), "Number[][]", learning_ops.tanh_slope),
    Method("Number[][]", "sigmoid", (), "Number[][]", learning_ops.sigmoid),
    Method("Number[][]", "relu", (), "Number[][]", learning_ops.relu),
    Method("Number[][]", "relu_slope", (), "Number[][]", learning_ops.relu_slope),
    Method("Number[][]", "exp", (), "Number[][]", learning_ops.exp),
    Method("Number[][]", "softmax", (), "Number[][]", learning_ops.softmax),
    Method(
        "Number[][]",
        "plus_row",
        (("row", "Number[]"),),
        "Number[][]",
        learning_ops.plus_row,
    ),
    Method("Number[][]", "column_sums", (), "Number[]", learning_ops.column_sums),
    Method("Number[][]", "row_argmax", (), "Number[]", learning_ops.row_argmax),
    Method(
        "Number[][]",
        "cross_entropy",
        (("classes", "Number[]"),),
        "Number",
        learning_ops.cross_entropy,
    ),
    Method(
        "Number[]",
        "one_hot",
        (("classes", "Number"),),
        "Number[][]",
        learning_ops.one_hot,
    ),
    Method(
        "Number",
        "noise",
        (("columns", "Number"), ("seed", "Number")),
        "Number[][]",
        learning_ops.noise,
    ),
    Method(
        "Text[]", "top_words", (("count", "Number"),), "Text[]", learning_ops.top_words
    ),
    Method(
        "Text[]",
        "bag_of_words",
        (("vocabulary", "Text[]"),),
        "Number[][]",
        learning_ops.bag_of_words,
    ),
    Method(
        "Number[][]",
        "adjacency",
        (("nodes", "Number"),),
        "Number[][]",
        matrices.adjacency,
    ),
    Method(
        "Number[][]",
        "directed_adjacency",
        (("nodes", "Number"),),
        "Number[][]",
        lambda edges, nodes: matrices.adjacency(edges, nodes, True),
    ),
    Method("Number[][]", "degrees", (), "Number[]", matrices.degrees),
    Method(
        "Number[][]",
        "neighbours",
        (("node", "Number"),),
        "Number[]",
        matrices.neighbours,
    ),
    Method(
        "Number[][]",
        "shortest_path",
        (("start", "Number"), ("end", "Number")),
        "Number[]",
        matrices.shortest_path,
    ),
    Method("Number[][]", "components", (), "Number[][]", matrices.components),
    # Text, numbers, lists and dates, as people use them every day.
    Method("Text", "capitalize", (), "Text", _capitalized),
    Method(
        "Text",
        "title",
        (),
        "Text",
        lambda text: " ".join(_capitalized(word) for word in text.split(" ")),
    ),
    Method("Text", "count", (("part", "Text"),), "Number", _count_part),
    Method("Text", "repeat", (("times", "Number"),), "Text", _repeat),
    Method("Text", "reverse", (), "Text", lambda text: text[::-1]),
    Method(
        "Number", "clamp", (("low", "Number"), ("high", "Number")), "Number", _clamp
    ),
    Method("Number", "log", (), "Number", _log),
    Method("Number", "exp", (), "Number", _exp),
    Method("Number", "to_fixed", (("digits", "Number"),), "Text", _to_fixed),
    Method(ANY_ARRAY, "count", (("item", ELEMENT),), "Number", _count_item),
    Method("Text", "add_days", (("days", "Number"),), "Text", _add_days),
    Method("Text", "days_until", (("other", "Text"),), "Number", _days_until),
    Method(
        "Text",
        "weekday",
        (),
        "Text",
        lambda text: _WEEKDAYS[_date(text, "weekday").weekday()],
    ),
)


def _candidates(receiver_type: str) -> list[Method]:
    # The outermost suffix decides: `Text[]?` is an optional, not an array.
    if receiver_type.endswith("?"):
        return [method for method in METHODS if method.receiver == ANY_OPTIONAL]
    if receiver_type.endswith("#"):
        return [method for method in METHODS if method.receiver == ANY_SET]
    if receiver_type.endswith("{}"):
        return [method for method in METHODS if method.receiver == ANY_MAP]
    found = [method for method in METHODS if method.receiver == receiver_type]
    if receiver_type.endswith("[]"):
        found += [method for method in METHODS if method.receiver == ANY_ARRAY]
    return found


def resolve_for_value(value: Any, name: str) -> Method:
    """Find the method a checked call meant, from the runtime value."""

    optional = next(
        (m for m in METHODS if m.receiver == ANY_OPTIONAL and m.name == name), None
    )
    if optional is not None:
        return optional
    if isinstance(value, dict):
        return resolve("Any{}", name)
    if isinstance(value, list):
        # A vector and a matrix share method names, such as `plus`. The
        # value itself says which one this is.
        exact = _value_type(value)
        for method in METHODS:
            if method.name == name and method.receiver == exact:
                return method
        # The checker already matched the element type; at run time an empty
        # array has none to inspect, so array methods are found by name alone.
        for method in METHODS:
            if method.name == name and method.receiver.endswith(("[]", ANY_ARRAY)):
                return method
        # A set is a list at run time, so its own methods are found by name.
        for method in METHODS:
            if method.name == name and method.receiver == ANY_SET:
                return method
    return resolve(_value_type(value), name)


def _value_type(value: Any) -> str:
    if isinstance(value, str):
        return "Text"
    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, (int, float)):
        return "Number"
    if isinstance(value, list):
        # An empty array has no element to inspect; every array method the
        # checker allows on it behaves the same whatever the element type.
        return f"{_value_type(value[0])}[]" if value else "Text[]"
    return "Record"


def resolve(receiver_type: str, name: str) -> Method:
    """Find the method for a receiver type, or explain what exists instead."""

    candidates = _candidates(receiver_type)
    for method in candidates:
        if method.name == name:
            if (
                method.name in ("contains", "unique")
                and method.receiver == ANY_ARRAY
                and receiver_type[:-2] not in _SCALARS
            ):
                raise MethodError(
                    f"{method.name} works on arrays of Text, Number, or Bool, "
                    f"not {receiver_type!r}"
                )
            return method
    available = ", ".join(sorted({method.name for method in candidates}))
    if not available:
        raise MethodError(
            f"{receiver_type!r} values have no methods; methods exist on Text, "
            "Number, and arrays"
        )
    hint = did_you_mean(name, (method.name for method in candidates))
    if receiver_type.endswith("?"):
        hint += (
            " The value may be absent, so reach its own methods through "
            ".or(default: ...) or .value() first."
        )
    raise MethodError(
        f"{receiver_type!r} has no method {name!r}; available: {available}.{hint}"
    )


def _concrete(type_name: str, receiver_type: str) -> str:
    if receiver_type.endswith("?"):
        element = receiver_type[:-1]
    elif receiver_type.endswith("#"):
        element = receiver_type[:-1]
    elif receiver_type.endswith(("[]", "{}")):
        element = receiver_type[:-2]
    else:
        element = receiver_type
    concrete = type_name.replace(RECEIVER, receiver_type).replace(ELEMENT, element)
    # `first()` on an array of optionals is still optional once, not twice.
    return concrete[:-1] if concrete.endswith("??") else concrete


def parameter_types(method: Method, receiver_type: str) -> tuple[tuple[str, str], ...]:
    """The method's parameters with receiver and element types filled in."""

    return tuple(
        (name, _concrete(type_name, receiver_type))
        for name, type_name in method.parameters
    )


def return_type(method: Method, receiver_type: str) -> str:
    return _concrete(method.returns, receiver_type)


def call(method: Method, receiver: Any, arguments: dict[str, Any]) -> Any:
    return method.apply(receiver, *(arguments[name] for name, _ in method.parameters))
