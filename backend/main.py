import os
from datetime import date
from typing import Optional
import jwt
import requests
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

app = FastAPI(title="BionicPRO Reports Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

KEYCLOAK_JWKS_URL = os.getenv(
    "KEYCLOAK_JWKS_URL",
    "http://keycloak:8080/realms/reports-realm/protocol/openid-connect/certs",
)
CLICKHOUSE_URL = os.getenv("CLICKHOUSE_URL", "http://clickhouse:8123/")

security = HTTPBearer()
jwks_client = jwt.PyJWKClient(KEYCLOAK_JWKS_URL)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    token = credentials.credentials
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
        username = payload.get("preferred_username")
        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="В токене отсутствует идентификатор пользователя",
            )
        return username
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Срок действия токена истёк",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Невалидный токен авторизации: {exc}",
        )


def query_clickhouse(sql: str) -> list[dict]:
    resp = requests.post(
        CLICKHOUSE_URL,
        params={"query": f"{sql} FORMAT JSON"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("data", [])


@app.get("/reports")
def get_user_report(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: str = Depends(get_current_user),
):
    # 1. Проверяем границу периода, уже обработанного Airflow
    meta_rows = query_clickhouse(
        "SELECT max(last_processed_date) AS max_date "
        "FROM bionicpro_olap.etl_metadata FINAL "
        "WHERE pipeline_name = 'bionicpro_reports_etl'"
    )
    max_processed_str = meta_rows[0].get("max_date") if meta_rows else None
    if not max_processed_str or max_processed_str == "1970-01-01":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Данные отчётов ещё не подготовлены ETL-процессом Airflow.",
        )

    max_processed_date = date.fromisoformat(max_processed_str)

    if date_to and date_to > max_processed_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Запрошенный период ({date_to}) ещё не обработан Airflow. "
                f"Данные доступны по {max_processed_date} включительно."
            ),
        )

    if date_from and date_from > max_processed_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Начальная дата ({date_from}) позже последнего обновления витрины "
                f"({max_processed_date})."
            ),
        )

    # 2. Запрашиваем готовый отчёт из OLAP строго по current_user из JWT
    conditions = [f"user_id = '{current_user}'"]
    if date_from:
        conditions.append(f"report_date >= '{date_from.isoformat()}'")
    if date_to:
        conditions.append(f"report_date <= '{date_to.isoformat()}'")

    where_clause = " AND ".join(conditions)
    rows = query_clickhouse(
        f"""
        SELECT
            user_id,
            full_name,
            email,
            prosthesis_model,
            serial_number,
            report_date,
            total_actions,
            avg_myo_signal_mv,
            avg_response_time_ms,
            min_battery_level
        FROM bionicpro_olap.user_reports_mart FINAL
        WHERE {where_clause}
        ORDER BY report_date
        """
    )

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Отчёт по вашему протезу за выбранный период не найден.",
        )

    return {
        "user": current_user,
        "processed_up_to": max_processed_str,
        "records": rows,
    }