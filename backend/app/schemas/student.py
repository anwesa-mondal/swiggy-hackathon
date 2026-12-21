from pydantic import BaseModel, Field


class StudentUpsert(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    college_id: str = Field(min_length=1, max_length=64)
    hostel: str | None = Field(default=None, max_length=120)


class StudentRead(BaseModel):
    id: str
    name: str
    college_id: str
    hostel: str | None = None
