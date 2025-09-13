from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
import openmeteo_requests
import requests_cache
from retry_requests import retry
import pandas as pd
from datetime import datetime, timedelta

router = APIRouter()

# Setup API Client once (global)
cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
openmeteo = openmeteo_requests.Client(session=retry_session)


@router.get("/forecast")
def get_forecast(
    latitude: float = Query(..., description="Latitude"),
    longitude: float = Query(..., description="Longitude")
):
    """
    Get forecast for the nearest current/next hour depending on the current time.
    Example:
      - If current time is 4:20 → returns 4:00 data
      - If current time is 4:40 → returns 5:00 data
    """
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "dew_point_2m",
            "precipitation",
            "cloudcover",
            "windspeed_10m",
            "windgusts_10m",
            "weathercode"
        ],
        "forecast_days": 1,
        "timezone": "auto"
    }

    responses = openmeteo.weather_api(url, params=params)
    response = responses[0]

    # Build DataFrame
    hourly = response.Hourly()
    timestamps = pd.date_range(
        start=pd.to_datetime(hourly.Time(), unit="s", utc=True),
        end=pd.to_datetime(hourly.TimeEnd(), unit="s", utc=True),
        freq=pd.Timedelta(seconds=hourly.Interval()),
        inclusive="left"
    )

    df = pd.DataFrame({
        "timestamp": timestamps.tz_convert("Asia/Kolkata"),
        "temperature": hourly.Variables(0).ValuesAsNumpy(),
        "humidity": hourly.Variables(1).ValuesAsNumpy(),
        "dew_point": hourly.Variables(2).ValuesAsNumpy(),
        "precipitation": hourly.Variables(3).ValuesAsNumpy(),
        "cloudcover": hourly.Variables(4).ValuesAsNumpy(),
        "windspeed": hourly.Variables(5).ValuesAsNumpy(),
        "windgusts": hourly.Variables(6).ValuesAsNumpy(),
        "weathercode": hourly.Variables(7).ValuesAsNumpy()
    })

    # Select nearest target hour
    now = datetime.now().astimezone()
    if now.minute <= 30:
        target_hour = now.replace(minute=0, second=0, microsecond=0)
    else:
        target_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)

    row = df[df["timestamp"] == target_hour]

    if row.empty:
        # fallback → pick closest timestamp available
        closest_idx = (df["timestamp"] - target_hour).abs().idxmin()
        row = df.loc[[closest_idx]]

    # Convert row to dict
    result = row.iloc[0].to_dict()
    result["timestamp"] = str(result["timestamp"])

    return JSONResponse(content=result)
