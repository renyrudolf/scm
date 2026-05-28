from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import DateTime, Integer, Select, String, inspect
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.models import Item

ALLOWED_OPERATORS = {"=", "!=", ">", "<", "like", "in", "is null"}
ALLOWED_SORT_DIRECTIONS = {"asc", "desc"}
MAX_FILTERS = 10
MAX_IN_VALUES = 50
DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 500
DEFAULT_SORT_BY = "id"
DEFAULT_SORT_DIR = "asc"


def apply_filters(stmt: Select, filters: Sequence[Any] | None) -> Select:
    """Apply validated, parameterized filters to an Item query."""
    if not filters:
        return stmt

    if len(filters) > MAX_FILTERS:
        _bad_request(f"Se admiten como maximo {MAX_FILTERS} filtros por peticion.")

    columns = _allowed_item_columns()
    for index, condition in enumerate(filters):
        field = _read_attr(condition, "field")
        op = _normalize_operator(_read_attr(condition, "op"))
        value = _read_attr(condition, "value", None)

        column = columns.get(field)
        if column is None:
            allowed = ", ".join(sorted(columns))
            _bad_request(f"Filtro {index}: columna '{field}' no permitida. Usa una de: {allowed}.")

        if op not in ALLOWED_OPERATORS:
            allowed = ", ".join(sorted(ALLOWED_OPERATORS))
            _bad_request(f"Filtro {index}: operador '{op}' no permitido. Usa uno de: {allowed}.")

        stmt = stmt.where(_build_expression(column, op, value, index))

    return stmt


def apply_sort(stmt: Select, sort_by: str, sort_dir: str) -> Select:
    columns = _allowed_item_columns()
    column = columns.get(sort_by)
    if column is None:
        allowed = ", ".join(sorted(columns))
        _bad_request(f"Ordenacion '{sort_by}' no permitida. Usa una de: {allowed}.")

    normalized_dir = sort_dir.strip().lower()
    if normalized_dir not in ALLOWED_SORT_DIRECTIONS:
        allowed = ", ".join(sorted(ALLOWED_SORT_DIRECTIONS))
        _bad_request(f"Direccion de ordenacion '{sort_dir}' no permitida. Usa una de: {allowed}.")

    direction = column.desc() if normalized_dir == "desc" else column.asc()
    if sort_by == "id":
        return stmt.order_by(direction)
    return stmt.order_by(direction, Item.id.asc())


def apply_pagination(stmt: Select, page: int, page_size: int) -> Select:
    validate_pagination(page, page_size)
    return stmt.offset((page - 1) * page_size).limit(page_size)


def validate_pagination(page: int, page_size: int) -> None:
    if page < 1:
        _bad_request("La pagina debe ser mayor o igual que 1.")
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        _bad_request(f"page_size debe estar entre 1 y {MAX_PAGE_SIZE}.")


def _allowed_item_columns() -> dict[str, InstrumentedAttribute]:
    mapper = inspect(Item)
    return {prop.key: getattr(Item, prop.key) for prop in mapper.column_attrs}


def _build_expression(
    column: InstrumentedAttribute,
    op: str,
    value: Any,
    index: int,
):
    if op == "is null":
        if value is not None:
            _bad_request(f"Filtro {index}: 'is null' no acepta value.")
        return column.is_(None)

    if op == "in":
        if not isinstance(value, list):
            _bad_request(f"Filtro {index}: 'in' requiere una lista de valores.")
        if not value:
            _bad_request(f"Filtro {index}: 'in' requiere al menos un valor.")
        if len(value) > MAX_IN_VALUES:
            _bad_request(f"Filtro {index}: 'in' admite como maximo {MAX_IN_VALUES} valores.")
        return column.in_([_coerce_value(column, item, index) for item in value])

    if value is None:
        _bad_request(f"Filtro {index}: el operador '{op}' requiere value.")

    coerced = _coerce_value(column, value, index)
    if op == "=":
        return column == coerced
    if op == "!=":
        return column != coerced
    if op == ">":
        return column > coerced
    if op == "<":
        return column < coerced
    if op == "like":
        if not isinstance(column.property.columns[0].type, String):
            _bad_request(f"Filtro {index}: 'like' solo se permite sobre columnas de texto.")
        if not isinstance(coerced, str):
            _bad_request(f"Filtro {index}: 'like' requiere un texto.")
        return column.like(coerced)

    _bad_request(f"Filtro {index}: operador '{op}' no implementado.")


def _coerce_value(column: InstrumentedAttribute, value: Any, index: int) -> Any:
    column_type = column.property.columns[0].type

    if isinstance(column_type, Integer):
        if isinstance(value, bool) or not isinstance(value, int):
            _bad_request(f"Filtro {index}: '{column.key}' requiere un entero.")
        return value

    if isinstance(column_type, String):
        if not isinstance(value, str):
            _bad_request(f"Filtro {index}: '{column.key}' requiere un texto.")
        return value

    if isinstance(column_type, DateTime):
        if isinstance(value, datetime):
            return value
        if not isinstance(value, str):
            _bad_request(f"Filtro {index}: '{column.key}' requiere una fecha ISO-8601.")
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Filtro {index}: '{column.key}' no es una fecha ISO-8601 valida.",
            ) from exc

    return value


def _read_attr(condition: Any, key: str, default: Any = ...) -> Any:
    if isinstance(condition, dict):
        if key in condition:
            return condition[key]
    elif hasattr(condition, key):
        return getattr(condition, key)

    if default is not ...:
        return default
    _bad_request(f"Cada filtro debe incluir '{key}'.")


def _normalize_operator(op: Any) -> str:
    if not isinstance(op, str):
        _bad_request("El operador del filtro debe ser texto.")
    return op.strip().lower()


def _bad_request(detail: str) -> None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
