from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import JSONResponse
import openmeteo_requests
import requests_cache
from retry_requests import retry
import pandas as pd
from datetime import datetime, timedelta

# Import predictor
from ..utils.prediction import ImprovedWeatherCodePredictor

router = APIRouter()

# Setup API Client once (global)
cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
openmeteo = openmeteo_requests.Client(session=retry_session)

# Load model once at startup
predictor = ImprovedWeatherCodePredictor()
predictor.load_model("D:/hackovate/fastapi-streamlit-app/backend/app/utils/improved_weather_predictor.joblib")

# Airport dictionary: map airport name to lat/lon
AIRPORT_COORDS = {
    "ahmedabad":   {"latitude": 23.07722,   "longitude": 72.63472},
    "surat":       {"latitude": 21.117658,  "longitude": 72.745258},  
    "vadodara":    {"latitude": 22.336201,  "longitude": 73.226303},   
    "rajkot":      {"latitude": 22.309237,  "longitude": 70.7795585},  
    "bhavnagar":   {"latitude": 21.75222,   "longitude": 72.18528},    
    "porbandar":   {"latitude": 21.648611,  "longitude": 69.657222},  
    "keshod":      {"latitude": 21.3171,    "longitude": 70.2704},   
    "gandhidham": {"latitude": 23.1127, "longitude": 70.1003},  
     "deesa": {"latitude": 19.0760, "longitude": 72.8777},

}


def predict_weathercode(sample_data: dict) -> float:
    """Predict next3h_max_weathercode using the trained model."""
    prediction = predictor.predict(sample_data)
    return float(prediction)


@router.get("/thunderstrome")
def get_forecast(
    airport: str = Query(..., description="Airport name (e.g., ahmedabad, delhi)")
):
    # Lookup airport
    coords = AIRPORT_COORDS.get(airport.lower())
    if not coords:
        raise HTTPException(status_code=400, detail=f"Unknown airport: {airport}")

    latitude = coords["latitude"]
    longitude = coords["longitude"]

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "weathercode",
            "pressure_msl",
            "apparent_temperature",
            "precipitation_probability",
            "precipitation",
            "surface_pressure",
            "windspeed_10m",
            "winddirection_10m",
            "windgusts_10m",
            "dew_point_2m",
            "cloudcover"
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
        "time": timestamps.tz_convert("Asia/Kolkata"),
        "temperature_2m": hourly.Variables(0).ValuesAsNumpy(),
        "relative_humidity_2m": hourly.Variables(1).ValuesAsNumpy(),
        "weather_code": hourly.Variables(2).ValuesAsNumpy(),
        "pressure_msl": hourly.Variables(3).ValuesAsNumpy(),
        "apparent_temperature": hourly.Variables(4).ValuesAsNumpy(),
        "precipitation_probability": hourly.Variables(5).ValuesAsNumpy(),
        "precipitation": hourly.Variables(6).ValuesAsNumpy(),
        "surface_pressure": hourly.Variables(7).ValuesAsNumpy(),
        "wind_speed_10m": hourly.Variables(8).ValuesAsNumpy(),
        "wind_direction_10m": hourly.Variables(9).ValuesAsNumpy(),
        "wind_gusts_10m": hourly.Variables(10).ValuesAsNumpy(),
        "dew_point_2m": hourly.Variables(11).ValuesAsNumpy(),
        "cloud_cover": hourly.Variables(12).ValuesAsNumpy(),
    })

    # Select nearest target hour
    now = datetime.now().astimezone()
    if now.minute <= 30:
        target_hour = now.replace(minute=0, second=0, microsecond=0)
    else:
        target_hour = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)

    row = df[df["time"] == target_hour]
    if row.empty:
        closest_idx = (df["time"] - target_hour).abs().idxmin()
        row = df.loc[[closest_idx]]

    # Convert row to dict
    result = row.iloc[0].to_dict()
    result["time"] = str(result["time"])  # datetime → string

    # Prediction
    prediction = predict_weathercode(result)

    return JSONResponse(content={
        "airport": airport,
        "forecast": result,
        "predicted_next3h_max_weathercode": prediction
    })
