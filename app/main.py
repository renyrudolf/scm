from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import (
    authenticate,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_current_user,
)
from app.database import Base, SessionLocal, engine, get_session
from app.filters import (
    ALLOWED_OPERATORS,
    ALLOWED_SORT_DIRECTIONS,
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    DEFAULT_SORT_BY,
    DEFAULT_SORT_DIR,
    MAX_FILTERS,
    MAX_IN_VALUES,
    MAX_PAGE_SIZE,
    apply_filters,
    apply_pagination,
    apply_sort,
    validate_pagination,
)
from app.models import Item


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _seed_demo_items()
    yield


async def _seed_demo_items() -> None:
    async with SessionLocal() as session:
        existing_id = await session.scalar(select(Item.id).limit(1))
        if existing_id is not None:
            return

        session.add_all(
            [
                Item(
                    sku="A1",
                    status="pending",
                    warehouse_id=1,
                    created_at=datetime(2025, 1, 1, 9, 0, 0),
                ),
                Item(
                    sku="A2",
                    status="done",
                    warehouse_id=1,
                    created_at=datetime(2025, 1, 2, 9, 0, 0),
                ),
                Item(
                    sku="B1",
                    status="pending",
                    warehouse_id=2,
                    created_at=datetime(2025, 1, 3, 9, 0, 0),
                ),
            ]
        )
        await session.commit()


app = FastAPI(lifespan=lifespan)

# CORS is open so a local frontend can connect without extra setup.
# Production code would restrict this to known origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class AuthUser(BaseModel):
    username: str
    role: str


class FilterCondition(BaseModel):
    field: str = Field(description="Item field to filter by.")
    op: str = Field(
        description="Operator to apply.",
        json_schema_extra={"enum": sorted(ALLOWED_OPERATORS)},
    )
    value: Any | None = Field(
        default=None,
        description="'in' expects a list. 'is null' must omit value or send null.",
    )

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"field": "status", "op": "=", "value": "pending"},
                {"field": "warehouse_id", "op": "in", "value": [1, 2]},
                {"field": "created_at", "op": ">", "value": "2025-01-01T00:00:00"},
            ]
        },
    )


class SearchRequest(BaseModel):
    filters: list[FilterCondition] = Field(
        default_factory=list,
        description=(
            "Structured filters combined with AND. "
            f"Maximum {MAX_FILTERS} filters; 'in' accepts up to {MAX_IN_VALUES} values."
        ),
    )
    page: int = Field(
        default=DEFAULT_PAGE,
        description="Page number, starting at 1.",
    )
    page_size: int = Field(
        default=DEFAULT_PAGE_SIZE,
        description=f"Rows per page. Allowed range: 1-{MAX_PAGE_SIZE}.",
    )
    sort_by: str = Field(
        default=DEFAULT_SORT_BY,
        description="Item field used for ordering.",
        json_schema_extra={"enum": ["id", "sku", "status", "warehouse_id", "created_at"]},
    )
    sort_dir: str = Field(
        default=DEFAULT_SORT_DIR,
        description="Sort direction.",
        json_schema_extra={"enum": sorted(ALLOWED_SORT_DIRECTIONS)},
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "filters": [
                        {"field": "status", "op": "=", "value": "pending"},
                        {"field": "warehouse_id", "op": "=", "value": 1},
                    ],
                    "page": 1,
                    "page_size": 50,
                    "sort_by": "sku",
                    "sort_dir": "asc",
                }
            ]
        }
    )


class ItemOut(BaseModel):
    id: int
    sku: str
    status: str
    warehouse_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    items: list[ItemOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    sort_by: str
    sort_dir: str


@app.post("/auth/login")
async def login(payload: LoginRequest) -> TokenPair:
    if not authenticate(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inv\u00e1lidas",
        )
    return TokenPair(
        access_token=create_access_token(payload.username),
        refresh_token=create_refresh_token(payload.username),
    )


@app.post("/auth/refresh")
async def refresh(payload: RefreshRequest) -> TokenPair:
    subject = decode_refresh_token(payload.refresh_token)
    return TokenPair(
        access_token=create_access_token(subject),
        refresh_token=create_refresh_token(subject),
    )


@app.get("/auth/me")
async def me(user: Annotated[str, Depends(get_current_user)]) -> AuthUser:
    return AuthUser(username=user, role="admin" if user == "admin" else "user")


@app.post("/items/search")
async def search_items(
    payload: SearchRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    _user: Annotated[str, Depends(get_current_user)],
) -> SearchResponse:
    validate_pagination(payload.page, payload.page_size)
    stmt = select(Item)
    stmt = apply_filters(stmt, payload.filters)
    total_items = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    total_items = total_items or 0
    total_pages = (total_items + payload.page_size - 1) // payload.page_size if total_items else 0

    stmt = apply_sort(stmt, payload.sort_by, payload.sort_dir)
    stmt = apply_pagination(stmt, payload.page, payload.page_size)
    result = await session.execute(stmt)

    return SearchResponse(
        items=[ItemOut.model_validate(i) for i in result.scalars().all()],
        page=payload.page,
        page_size=payload.page_size,
        total_items=total_items,
        total_pages=total_pages,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir.lower(),
    )
