import json
import math
import time
from collections import defaultdict
from statistics import mean, median

from fastapi.testclient import TestClient

from app.api import app
from app.database import connect


TOP_K = 5
SAMPLES_PER_INDUSTRY = 10


def main():

    # Deterministic, stratified sample of companies.
    with connect() as conn:

        companies = conn.execute(
            """
            WITH ranked AS (
                SELECT
                    registration_number,
                    industry,
                    ROW_NUMBER() OVER (
                        PARTITION BY industry
                        ORDER BY MD5(
                            registration_number || ':evaluation-v1'
                        )
                    ) AS row_num
                FROM companies
                WHERE is_active
                    AND industry IS NOT NULL
                    AND embedding_source = 'description'
            )
            SELECT registration_number, industry
            FROM ranked
            WHERE row_num <= %s
            ORDER BY industry, registration_number
            """,
            (SAMPLES_PER_INDUSTRY,),
        ).fetchall()

        industry_counts = conn.execute(
            """
            SELECT industry, COUNT(*) AS count
            FROM companies
            WHERE is_active
            GROUP BY industry
            """
        ).fetchall()

    if not companies:
        raise RuntimeError("No companies available for evaluation")

    counts = {
        row["industry"]: row["count"]
        for row in industry_counts
    }

    total_active = sum(counts.values())

    latencies = []
    match_rates = []
    random_baselines = []
    industry_results = defaultdict(list)

    with TestClient(app) as client:

        # Warm up the application.
        for company in companies[:5]:
            response = client.get(
                f"/companies/{company['registration_number']}/similar",
                params={"limit": TOP_K},
            )
            response.raise_for_status()

        for company in companies:

            start = time.perf_counter()

            response = client.get(
                f"/companies/{company['registration_number']}/similar",
                params={"limit": TOP_K},
            )

            latency = (time.perf_counter() - start) * 1000

            response.raise_for_status()
            results = response.json()["recommendations"]

            if len(results) != TOP_K:
                raise RuntimeError("Unexpected recommendation count")

            matches = sum(
                result["industry"] == company["industry"]
                for result in results
            )

            match_rate = matches / TOP_K

            baseline = (
                (counts[company["industry"]] - 1)
                / (total_active - 1)
            )

            latencies.append(latency)
            match_rates.append(match_rate)
            random_baselines.append(baseline)

            industry_results[
                company["industry"]
            ].append(match_rate)

    sorted_latencies = sorted(latencies)

    p95_index = math.ceil(
        0.95 * len(sorted_latencies)
    ) - 1

    summary = {
        "sample_size": len(companies),
        "top_k": TOP_K,
        "industry_match_rate": round(mean(match_rates), 4),
        "random_baseline": round(mean(random_baselines), 4),
        "latency_ms": {
            "median": round(median(latencies), 2),
            "p95": round(sorted_latencies[p95_index], 2),
            "max": round(max(latencies), 2),
        },
        "per_industry": {
            industry: {
                "samples": len(rates),
                "match_rate": round(mean(rates), 4),
            }
            for industry, rates in sorted(industry_results.items())
        },
    }

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()