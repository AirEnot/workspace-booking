from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EquipmentName(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)


class EquipmentQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    equipment_id: int = Field(gt=0, le=2**63 - 1)
    quantity: int = Field(gt=0, le=2**31 - 1)


class InventoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EquipmentQuantity] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_equipment(self) -> Self:
        if len({item.equipment_id for item in self.items}) != len(self.items):
            raise ValueError("Каждый вид оборудования указывается один раз")
        return self
