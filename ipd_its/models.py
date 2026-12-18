"""Data objects: courses and questionnaires."""
from dataclasses import dataclass, field

from .questions import COURSE_QUESTIONS, LECTURER_QUESTIONS


class IpdError(Exception):
    """An error that stops the program, with a message for the user."""


@dataclass
class Course:
    code: str
    name: str
    option: str = ""  # <option> value in the site's dropdown
    lecturers: list[str] = field(default_factory=list)
    done: bool = False
    done_lecturers: set[str] = field(default_factory=set)

    def pending(self):
        """Unfilled questionnaires: the course first, then its lecturers."""
        course = [] if self.done else [Questionnaire(self)]
        return course + [Questionnaire(self, n) for n in self.lecturers if n not in self.done_lecturers]


@dataclass
class Questionnaire:
    """A course questionnaire, or a lecturer questionnaire when `lecturer` is set."""
    course: Course
    lecturer: str | None = None

    @property
    def label(self):
        return f"{self.course.name} / {self.lecturer}" if self.lecturer else self.course.name

    @property
    def questions(self):
        return LECTURER_QUESTIONS if self.lecturer else COURSE_QUESTIONS

    @property
    def prefix(self):
        """Radio field prefix in the form: MK1..MK10 or DO1..DO10."""
        return "DO" if self.lecturer else "MK"


def normalize(text):
    return " ".join(text.split())
