from datetime import datetime
from uuid import UUID
from pydantic import Field, field_validator, model_validator
from app.schemas.domain import Input, Output
from app.services.ai.parking_spaces.geometry import validate_polygon


class ParkingBayInput(Input):
    bay_id: UUID
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=500)

    @field_validator("polygon")
    @classmethod
    def normalized_simple_polygon(cls, value):
        try:
            return list(validate_polygon(value))
        except (ValueError, TypeError) as exc:
            raise ValueError(str(exc)) from None


class ParkingBayRead(Output):
    bay_id: str
    polygon: list[list[float]]
    created_at: datetime
    updated_at: datetime


class CameraParkingLayoutReplace(Input):
    reference_width: int = Field(gt=0, le=16384)
    reference_height: int = Field(gt=0, le=16384)
    active: bool = False
    bays: list[ParkingBayInput] = Field(max_length=1000)

    @model_validator(mode="after")
    def unique_ids_and_active_layout(self):
        ids = [bay.bay_id for bay in self.bays]
        if len(ids) != len(set(ids)):
            raise ValueError("Bay IDs must be unique within a camera layout.")
        if self.active and not self.bays:
            raise ValueError("An active camera layout must contain at least one bay.")
        return self


class CameraParkingLayoutActive(Input):
    active: bool


class CameraParkingLayoutRead(Output):
    layout_id: str
    camera_id: int
    reference_width: int
    reference_height: int
    active: bool
    has_reference_frame: bool
    created_at: datetime
    updated_at: datetime
    bays: list[ParkingBayRead]
