"""Response models for the Courses tab (see docs/COURSES_CONTRACT.md)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from api.courses.blocks import Block
from api.schemas import Section


class NextLecture(BaseModel):
    starts_at: datetime
    label: str


class CourseCard(BaseModel):
    id: int
    name: str
    instructor: str | None = None
    instructor_linkedin: str | None = None
    kind: Literal["core", "other"] = "core"
    term: str
    starts_on: date | None = None
    ends_on: date | None = None
    lectures: int = 0
    upcoming: int = 0
    materials: int = 0
    summaries: int = 0
    next_lecture: NextLecture | None = None


class TermGroup(BaseModel):
    term: str
    courses: list[CourseCard]


class UnsortedCount(BaseModel):
    count: int = 0


class CoursesOut(BaseModel):
    terms: list[TermGroup]
    unsorted: UnsortedCount


class Attachment(BaseModel):
    title: str
    url: str


class Recording(BaseModel):
    title: str
    url: str


class ActionItem(BaseModel):
    title: str
    description: str | None = None
    assignee: str | None = None
    status: str = "PENDING"


class Person(BaseModel):
    name: str | None = None
    email: str | None = None


class Summary(BaseModel):
    document_id: int
    title: str
    at: datetime | None = None
    label: str | None = None
    duration_min: int | None = None
    notes_md: str = ""
    action_items: list[ActionItem] = Field(default_factory=list)
    attendees: list[Person] = Field(default_factory=list)
    url: str | None = None
    dismiss_url: str


class NoteAI(BaseModel):
    model: str | None = None
    free_tier: bool = True


class HandNote(BaseModel):
    id: int
    lecture_id: int | None = None
    label: str
    created_at: datetime
    image_url: str
    blocks: list[Block]
    edited: bool = False
    ai: NoteAI = Field(default_factory=NoteAI)
    dismiss_url: str


class NoteIn(BaseModel):
    model_config = {"extra": "forbid"}
    image_b64: str
    mime: str
    ai_consent: bool = False
    label: str | None = Field(default=None, max_length=120)


class NotePatch(BaseModel):
    model_config = {"extra": "forbid"}
    blocks: list[Block] = Field(max_length=300)


class Lecture(BaseModel):
    id: int
    number: int | None = None  # None for cancelled lectures (listed, not numbered)
    title: str
    starts_at: datetime
    ends_at: datetime
    label: str
    status: Literal["upcoming", "past", "cancelled"]
    room: str | None = None
    meeting_link: str | None = None
    attendance_required: bool = False
    notes: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)
    recording: Recording | None = None
    groups: list[Section] = Field(default_factory=list)
    my_notes: list[HandNote] = Field(default_factory=list)
    summary: Summary | None = None


class CourseDetail(BaseModel):
    course: CourseCard
    lectures: list[Lecture]
    course_wide: list[Section]


class PickerLecture(BaseModel):
    id: int
    label: str
    number: int | None = None


class PickerCourse(BaseModel):
    course_id: int
    name: str
    term: str
    lectures: list[PickerLecture]


class UnsortedOut(BaseModel):
    summaries: list[Summary]
    picker: list[PickerCourse]


class AttachIn(BaseModel):
    document_id: int
