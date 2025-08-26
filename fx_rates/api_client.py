import requests
import logging
import time
from datetime import date, datetime
from typing import List, Optional
from time import sleep

from .models import Series, Observation, ApiResponse


class RiksbankApiClient:

    BASE_URL = "https://api.riksbank.se/swea/v1"

    FX_SERIES = {
        'SEKUSDPMI': 'USD/SEK',
        'SEKEURPMI': 'EUR/SEK',
        'SEKGBPPMI': 'GBP/SEK',
        'SEKJPYPMI': 'JPY/SEK',
        'SEKNOKPMI': 'NOK/SEK',
        'SEKDKKPMI': 'DKK/SEK',
        'SEKCHFPMI': 'CHF/SEK'
    }

    def __init__(self, timeout: int = 30, retry_attempts: int = 3):
        self.timeout = timeout
        self.retry_attempts = retry_attempts
        self.session = requests.Session()
        self.logger = logging.getLogger(__name__)
        self.last_request_time = 0

        self.session.headers.update({
            'User-Agent': 'Python-FX-Rates/1.0.0',
            'Accept': 'application/json',
            'Cache-Control': 'no-cache'
        })

    def _make_request(self, endpoint: str, params: Optional[dict] = None) -> ApiResponse:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"

        current_time = time.time()
        time_since_last_request = current_time - self.last_request_time
        if time_since_last_request < 2:
            wait_time = 2 - time_since_last_request
            self.logger.debug(f"Rate limiting: waiting {wait_time:.1f} seconds")
            sleep(wait_time)

        for attempt in range(self.retry_attempts):
            try:
                self.logger.debug(f"Making request to {url} with params: {params}")

                response = self.session.get(url, params=params, timeout=self.timeout)
                self.last_request_time = time.time()

                self.logger.debug(f"Response status: {response.status_code}")

                if response.status_code == 429:
                    self.logger.warning(f"Rate limited (429), waiting 10 seconds...")
                    sleep(10)
                    continue

                if response.status_code == 404:
                    self.logger.warning(f"Resource not found (404): {url}")
                    return ApiResponse.error_response(f"Resource not found: {endpoint}")

                if response.status_code == 400:
                    self.logger.warning(f"Bad request (400): {url}")
                    return ApiResponse.error_response(f"Bad request: {endpoint}")

                response.raise_for_status()

                json_data = response.json()
                self.logger.debug(f"Response data keys: {list(json_data.keys()) if isinstance(json_data, dict) else type(json_data)}")

                return ApiResponse.success_response(json_data)

            except requests.exceptions.RequestException as e:
                self.logger.warning(f"Request failed (attempt {attempt + 1}): {e}")

                if attempt == self.retry_attempts - 1:
                    return ApiResponse.error_response(f"Request failed after {self.retry_attempts} attempts: {str(e)}")

                sleep(3 * (attempt + 1))

        return ApiResponse.error_response("Unexpected error in request handling")

    def get_fx_series(self) -> List[Series]:
        self.logger.info("Getting FX series using predefined list")

        fx_series = []
        for series_id, description in self.FX_SERIES.items():
            try:
                series = Series(
                    id=series_id,
                    group_id='130',
                    description=description,
                    unit='SEK',
                    source='Riksbank'
                )
                fx_series.append(series)
            except ValueError as e:
                self.logger.warning(f"Skipping invalid series {series_id}: {e}")
                continue

        self.logger.info(f"Created {len(fx_series)} FX series")
        return fx_series

    def get_latest_observations(self, series_id: str) -> List[Observation]:
        self.logger.debug(f"Fetching latest observations for series: {series_id}")

        endpoint = f"observations/latest/{series_id}"

        response = self._make_request(endpoint)

        if response.success:
            observations = self._parse_single_observation_response(response.data, series_id)
            self.logger.debug(f"Successfully got {len(observations)} observations from {endpoint}")
            return observations
        else:
            self.logger.warning(f"Failed to get observations for {series_id}: {response.error_message}")
            return []

    def _parse_single_observation_response(self, data: dict, series_id: str) -> List[Observation]:
        observations = []

        self.logger.debug(f"Parsing single observation response for {series_id}")
        self.logger.debug(f"Response data: {data}")

        try:
            if isinstance(data, dict) and 'date' in data and 'value' in data:
                date_str = data.get('date', '')
                value = data.get('value')

                if date_str:
                    try:
                        obs_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                    except ValueError:
                        try:
                            obs_date = datetime.strptime(date_str, '%Y-%m-%dT%H:%M:%S').date()
                        except ValueError:
                            self.logger.warning(f"Could not parse date: {date_str}")
                            return observations
                else:
                    self.logger.warning(f"No date found in response")
                    return observations

                if value is not None:
                    try:
                        value = float(value)

                        observation = Observation(
                            series_id=series_id,
                            date=obs_date,
                            value=value
                        )
                        observations.append(observation)
                        self.logger.debug(f"Parsed observation: {obs_date} = {value}")

                    except (ValueError, TypeError):
                        self.logger.warning(f"Could not parse value: {value}")
                else:
                    self.logger.warning(f"No value found in response")
            else:
                self.logger.warning(f"Unexpected response structure: {data}")

        except Exception as e:
            self.logger.error(f"Error parsing response for {series_id}: {e}")

        self.logger.debug(f"Successfully parsed {len(observations)} observations")
        return observations

    def get_observations_for_period(self, series_id: str, start_date: date, end_date: date) -> List[Observation]:
        self.logger.debug(f"Fetching observations for {series_id} from {start_date} to {end_date}")

        params = {
            'seriesid': series_id,
            'from': start_date.isoformat(),
            'to': end_date.isoformat()
        }

        response = self._make_request("observations", params)

        if response.success:
            observations = self._parse_observations_response(response.data, series_id)
            self.logger.debug(f"Period request returned {len(observations)} observations")
            return observations
        else:
            self.logger.error(f"Failed to fetch period data for {series_id}: {response.error_message}")
            return []

    def _parse_observations_response(self, data: dict, series_id: str) -> List[Observation]:
        observations = []

        self.logger.debug(f"Parsing observations response for {series_id}, data keys: {list(data.keys()) if isinstance(data, dict) else 'not dict'}")

        try:
            series_data = None

            if 'series' in data and isinstance(data['series'], list) and len(data['series']) > 0:
                series_data = data['series'][0]
                self.logger.debug("Found series array structure")

            elif 'observations' in data:
                series_data = data
                self.logger.debug("Found direct observations structure")

            elif isinstance(data, list):
                series_data = {'observations': data}
                self.logger.debug("Found direct array structure")

            if series_data and 'observations' in series_data:
                obs_data = series_data['observations']
                self.logger.debug(f"Found {len(obs_data) if isinstance(obs_data, list) else 'non-list'} observations")

                if isinstance(obs_data, list):
                    for item in obs_data:
                        try:
                            date_str = item.get('date', '')
                            if not date_str:
                                continue

                            try:
                                obs_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                            except ValueError:
                                try:
                                    obs_date = datetime.strptime(date_str, '%Y-%m-%dT%H:%M:%S').date()
                                except ValueError:
                                    self.logger.warning(f"Could not parse date: {date_str}")
                                    continue

                            value = item.get('value')
                            if value is None:
                                continue

                            try:
                                value = float(value)
                            except (ValueError, TypeError):
                                self.logger.warning(f"Could not parse value: {value}")
                                continue

                            observation = Observation(
                                series_id=series_id,
                                date=obs_date,
                                value=value
                            )
                            observations.append(observation)

                        except Exception as e:
                            self.logger.warning(f"Error parsing observation: {e}")
                            continue

        except Exception as e:
            self.logger.error(f"Error parsing response for {series_id}: {e}")

        self.logger.debug(f"Successfully parsed {len(observations)} observations")
        return observations