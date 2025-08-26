from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class Series:

    id: str
    group_id: str
    description: str
    unit: Optional[str] = None
    source: Optional[str] = None

    def __post_init__(self):
        if not self.id:
            raise ValueError("Series ID cannot be empty")
        if not self.group_id:
            raise ValueError("Group ID cannot be empty")
        if not self.description:
            raise ValueError("Description cannot be empty")


@dataclass
class Observation:

    series_id: str
    date: date
    value: float

    def __post_init__(self):
        if not self.series_id:
            raise ValueError("Series ID cannot be empty")
        if self.value < 0:
            raise ValueError("Exchange rate value cannot be negative")


@dataclass
class ApiResponse:

    success: bool
    data: Optional[dict] = None
    error_message: Optional[str] = None

    @classmethod
    def success_response(cls, data: dict) -> "ApiResponse":
        return cls(success=True, data=data)

    @classmethod
    def error_response(cls, message: str) -> "ApiResponse":
        return cls(success=False, error_message=message)