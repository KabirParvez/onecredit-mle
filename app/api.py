import logging
from datetime import datetime
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.database import connect
from app.events import InvalidEvent, normalize_registration


app = FastAPI(
    title="Company Recommendation API",
    version="1.0.0",
)

logger = logging.getLogger(__name__)


class CompanyCard(BaseModel):
    registration_number: str
    company_name: str | None
    industry: str | None
    state: str | None


class CompanyProfile(CompanyCard):
    nature_of_business: str | None
    updated_at: datetime
    is_active: bool
    embedding_source: str | None


class SimilarCompany(CompanyCard):
    similarity_score: float
    embedding_source: str | None


class RecommendationResponse(BaseModel):
    registration_number: str
    count: int
    recommendations: list[SimilarCompany]


def validate_registration(registration_number: str) -> str:
    try:
        return normalize_registration(registration_number)

    except InvalidEvent as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(
    request: Request,
    exc: psycopg.OperationalError,
):
    logger.warning("Database connection unavailable")

    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable"},
    )


@app.get("/health")
def health():
    with connect() as conn:
        conn.execute("SELECT 1 FROM companies LIMIT 1")

    return {"status": "ok"}


@app.get(
    "/companies/{registration_number}",
    response_model=CompanyProfile,
)
def get_company(registration_number: str):

    registration = validate_registration(registration_number)

    with connect() as conn:
        company = conn.execute(
            """
            SELECT registration_number,
                   company_name,
                   nature_of_business,
                   industry,
                   state,
                   updated_at,
                   is_active,
                   embedding_source
            FROM companies
            WHERE registration_number = %s
            """,
            (registration,),
        ).fetchone()

    if company is None:
        raise HTTPException(
            status_code=404,
            detail="Company not found",
        )

    return company


@app.get(
    "/companies/{registration_number}/similar",
    response_model=RecommendationResponse,
)
def get_similar_companies(
    registration_number: str,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
):

    registration = validate_registration(registration_number)

    with connect() as conn:
        with conn.transaction():

            conn.execute(
                """
                SET TRANSACTION ISOLATION LEVEL
                REPEATABLE READ, READ ONLY
                """
            )

            source = conn.execute(
                """
                SELECT is_active
                FROM companies
                WHERE registration_number = %s
                """,
                (registration,),
            ).fetchone()

            if source is None:
                raise HTTPException(
                    status_code=404,
                    detail="Company not found",
                )

            if not source["is_active"]:
                raise HTTPException(
                    status_code=410,
                    detail="Company is inactive",
                )

            recommendations = conn.execute(
                """
                SELECT
                    candidate.registration_number,
                    candidate.company_name,
                    candidate.industry,
                    candidate.state,
                    candidate.embedding_source,
                    1 - (
                        candidate.embedding <=> source.embedding
                    ) AS similarity_score

                FROM companies AS candidate
                CROSS JOIN companies AS source

                WHERE source.registration_number = %s
                    AND source.is_active
                    AND candidate.is_active
                    AND candidate.registration_number
                        != source.registration_number
                    AND candidate.embedding_model
                        = source.embedding_model

                ORDER BY
                    candidate.embedding <=> source.embedding,
                    candidate.registration_number

                LIMIT %s
                """,
                (registration, limit),
            ).fetchall()

    return {
        "registration_number": registration,
        "count": len(recommendations),
        "recommendations": recommendations,
    }