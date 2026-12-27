from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated
from app.db.models import FacilityAccess
from app.schemas.analytics import Prediction

PreferenceText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]

class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vehicle_type: PreferenceText | None = None
    preferred_facility_id: int | None = Field(default=None, gt=0)
    accessibility_required: bool = False
    parking_category: PreferenceText | None = None

class Recommendation(BaseModel):
    facility_id: int
    name: str
    address: str
    description: str | None
    access_type: FacilityAccess
    accessible: bool | None
    parking_category: str | None
    capacity: int | None
    availability: Literal["confirmed", "estimated", "unknown"]
    recommended: bool
    confirmed_available: int | None
    compatible_available: int | None
    confirmed_occupied: int | None
    estimated_available: int | None
    estimated_occupied: int | None
    uncertain: int | None
    unknown_spaces: int | None
    occupancy_percentage: float | None
    last_updated: datetime | None
    reasons: list[str]
    forecasts: list[Prediction]
    forecast_note: str | None

class Recommendations(BaseModel):
    items: list[Recommendation]
    freshness_minutes: int
    ranking: str
