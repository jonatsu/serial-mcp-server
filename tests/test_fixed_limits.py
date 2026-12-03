"""The "Fixed limits" table in docs/reference/configuration.md names each limit's constant and states its value.

Every row is checked against the code, so a changed constant or a new row in a shape this parser does not know
fails here instead of leaving the table wrong.
"""

from __future__ import annotations

import importlib
import inspect
import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

CONFIGURATION_DOC = Path(__file__).parent.parent / "docs" / "reference" / "configuration.md"
TABLE_HEADING = "## Fixed limits"
TABLE_HEADER = ("Limit", "Value", "When reached", "Constant")

SIZE_UNITS = {"KiB": 1024, "MiB": 1024 * 1024}
TIME_UNITS = {"ms": Fraction(1, 1000), "s": Fraction(1)}
# Constant names that end like this hold a time, in the unit the suffix names.
TIME_SUFFIXES = {"_MS": Fraction(1, 1000), "_SECONDS": Fraction(1), "_S": Fraction(1)}

# A whole number, with a space between thousands groups as the table writes it (`1 048 576`).
QUANTITY = re.compile(r"(?P<number>\d{1,3}(?: \d{3})+|\d+)(?: (?P<unit>KiB|MiB|ms|s|characters)\b)?")
# A bare number followed by one of these is a quantity in a unit this parser would not convert.
UNKNOWN_UNIT = re.compile(r"\s+(?:seconds?|minutes?|hours?|milliseconds?|bytes?|KB|MB|min|h|m)\b")
DEFAULT_ARGUMENT = re.compile(r"Default of `(?P<parameter>\w+)` in `(?P<function>\w+)`")


@dataclass(frozen=True)
class Row:
    limit: str
    value: str
    constant: str


def read_rows() -> list[Row]:
    lines = CONFIGURATION_DOC.read_text(encoding="utf-8").splitlines()
    start = lines.index(TABLE_HEADING)
    rows: list[Row] = []
    header_seen = False
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        if not line.startswith("|"):
            continue
        cells = tuple(cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1])
        if not header_seen:
            assert cells == TABLE_HEADER, f"unexpected header of the Fixed limits table: {cells}"
            header_seen = True
        elif not set("".join(cells)) <= set("- "):
            assert len(cells) == len(TABLE_HEADER), f"row with {len(cells)} cells: {line[:80]}"
            rows.append(Row(limit=cells[0], value=cells[1], constant=cells[3]))
    assert rows, f"no rows under {TABLE_HEADING!r}"
    return rows


@dataclass(frozen=True)
class Quantity:
    """A value as the table writes it: a number and its unit, if any."""

    number: int
    unit: str | None


def parse_quantities(value: str, count: int) -> list[Quantity]:
    """Return the first *count* comma-separated segments of a Value cell as quantities.

    The rest of the cell, such as `across all connections`, is commentary.
    """
    segments = [segment.strip() for segment in value.split(", ")]
    assert len(segments) >= count, f"Value {value!r} has fewer than {count} comma-separated parts"
    quantities: list[Quantity] = []
    for segment in segments[:count]:
        match = QUANTITY.search(segment)
        assert match, f"no number in {segment!r}"
        if match["unit"] is None:
            tail = segment[match.end() :]
            assert not UNKNOWN_UNIT.match(tail), f"unknown unit in {segment!r}"
        quantities.append(Quantity(int(match["number"].replace(" ", "")), match["unit"]))
    return quantities


def parse_constants(cell: str) -> tuple[str, list[str]]:
    """Return the module path and the constant names of a Constant cell, or the default argument it names."""
    ticked = re.findall(r"`([^`]+)`", cell)
    assert len(ticked) >= 2, f"Constant cell {cell!r} needs a constant and a module path"
    *names, path = ticked
    assert path.endswith(".py"), f"the last item of {cell!r} must be a module path"
    return "serial_mcp_server." + path.removesuffix(".py").replace("/", "."), names


def constant_values(cell: str) -> list[tuple[str, Any]]:
    module_name, names = parse_constants(cell)
    module = importlib.import_module(module_name)
    default = DEFAULT_ARGUMENT.match(cell)
    if default:
        parameters = inspect.signature(getattr(module, default["function"])).parameters
        assert default["parameter"] in parameters, f"{default['function']} has no {default['parameter']!r}"
        return [(default["parameter"], parameters[default["parameter"]].default)]
    values: list[tuple[str, Any]] = []
    for name in names:
        # A dotted name is a class attribute, such as `ScriptJobs._MAX_FINISHED`.
        value: Any = module
        for part in name.split("."):
            value = getattr(value, part)
        values.append((name.rsplit(".", 1)[-1], value))
    return values


def in_base_units(quantity: Quantity) -> Fraction:
    """Bytes for a size, seconds for a time, and the plain number otherwise."""
    if quantity.unit in SIZE_UNITS:
        return Fraction(quantity.number * SIZE_UNITS[quantity.unit])
    if quantity.unit in TIME_UNITS:
        return quantity.number * TIME_UNITS[quantity.unit]
    return Fraction(quantity.number)


def code_in_base_units(name: str, value: Any) -> Fraction:
    assert isinstance(value, (int, float)), f"{name} is {value!r}, not a number"
    for suffix, scale in TIME_SUFFIXES.items():
        if name.endswith(suffix):
            return Fraction(value).limit_denominator(1_000_000) * scale
    return Fraction(value)


def row_id(row: Row) -> str:
    return re.sub(r"[^\w]+", "-", row.constant.split("`")[1]).strip("-")


@pytest.mark.parametrize("row", read_rows(), ids=row_id)
def test_value_in_table_equals_constant_in_code(row: Row) -> None:
    constants = constant_values(row.constant)
    quantities = parse_quantities(row.value, len(constants))
    for (name, value), quantity in zip(constants, quantities, strict=True):
        is_time_in_code = any(name.endswith(suffix) for suffix in TIME_SUFFIXES)
        assert (quantity.unit in TIME_UNITS) == is_time_in_code, (
            f"row {row.limit!r}: Value {row.value!r} and {name} disagree on whether this is a time"
        )
        assert in_base_units(quantity) == code_in_base_units(name, value), (
            f"row {row.limit!r}: Value {row.value!r} but {name} = {value!r}"
        )


def test_table_names_each_constant_once() -> None:
    names = [name for row in read_rows() for name, _ in constant_values(row.constant)]
    assert len(names) == len(set(names))


@pytest.mark.parametrize(
    ("value", "count"),
    [
        ("a lot", 1),
        ("5 minutes", 1),
        ("64 KiB, depth", 2),
        ("64 KiB", 2),
    ],
)
def test_value_in_an_unknown_shape_fails(value: str, count: int) -> None:
    with pytest.raises(AssertionError):
        parse_quantities(value, count)


@pytest.mark.parametrize("cell", ["`MAX_READ_BYTES`", "`MAX_READ_BYTES`, mcp/tools/io", "n/a"])
def test_constant_cell_in_an_unknown_shape_fails(cell: str) -> None:
    with pytest.raises(AssertionError):
        parse_constants(cell)
