"""Shared pagination primitives for list endpoints.

Every list endpoint paginates through this utility (guide §API Standards)
so unbounded result sets never leave the service layer.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")

MAX_PAGE_SIZE = 200


class PageParams(BaseModel):
    """Normalized, clamped pagination request parameters."""

    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


def clamp_page_params(page: int, page_size: int) -> PageParams:
    """Clamp raw query values into safe bounds."""

    page = max(1, page)
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    return PageParams(page=page, page_size=page_size)


class Page(BaseModel, Generic[T]):
    """A single page of results plus pagination metadata."""

    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


def build_page(items: list[T], total: int, params: PageParams) -> Page[T]:
    """Assemble a :class:`Page` from a slice of items and the total count."""

    pages = (total + params.page_size - 1) // params.page_size if total else 0
    return Page(
        items=items,
        total=total,
        page=params.page,
        page_size=params.page_size,
        pages=pages,
    )


__all__ = ["PageParams", "Page", "clamp_page_params", "build_page", "MAX_PAGE_SIZE"]
