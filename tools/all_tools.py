# all_tools.py
import requests
import os
from langchain_core.tools import tool
from langchain_tavily import TavilySearch
from dotenv import load_dotenv

load_dotenv()

@tool
def get_weather(city: str) -> str:
    """
    Fetches the current weather for a specific city.
    Use this to decide if outdoor activities are appropriate.
    """
    print(f"Fetching weather for {city}")
    api_key = os.getenv("OPENWEATHERMAP_API_KEY")
    base_url = "http://api.openweathermap.org/data/2.5/weather"

    params = {
        "q": city,
        "appid": api_key,
        "units": "metric"  # This converts Kelvin to Celsius automatically
    }

    try:
        response = requests.get(base_url, params=params)
        response.raise_for_status()
        data = response.json()

        temp = data["main"]["temp"]
        desc = data["weather"][0]["description"]
        humidity = data["main"]["humidity"]

        return f"The current weather in {city} is {temp}°C with {desc}. Humidity is {humidity}%."

    except Exception as e:
        return f"Error fetching weather for {city}: {str(e)}"


@tool
def get_local_events(city: str) -> str:
    """
    Fetches scheduled events for the user's organization.
    Use this to see what activities are planned in the user's calendar.
    """
    token = os.getenv("EVENTBRITE_PRIVATE_TOKEN")
    org_id = os.getenv("ORG_ID") #"2998317626093"  # Your ID from the response
    url = f"https://eventbriteapi.com{org_id}/events/"

    headers = {"Authorization": f"Bearer {token}"}

    try:
        response = requests.get(url, headers=headers)
        data = response.json()
        events = data.get('events', [])

        if not events:
            return "No events found in your planner."

        result = "Current Events:\n"
        for e in events:
            name = e['name']['text']
            start = e['start']['local']
            result += f"- {name} (Starts: {start})\n"
        return result
    except Exception as e:
        return f"Error fetching events: {str(e)}"

# Tavily tool
search_tool = TavilySearch(max_results=5)