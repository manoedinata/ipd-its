"""Reads and submits SIAKAD questionnaires through a Playwright page."""
import re
from urllib.parse import parse_qs, urljoin, urlparse

from .models import Course, IpdError, normalize
from .questions import LECTURER_QUESTIONS_S1, LECTURER_QUESTIONS_S2


class Siakad:
    HOST = "akademik.its.ac.id"
    URL = f"https://{HOST}/ipd_kuesionermk.php"

    def __init__(self, page):
        self.page = page

    # ---------- reading ----------

    def courses(self):
        """All courses of the active period, with lecturer names from the history table."""
        self._open()
        programme = self.page.locator("#sJur option:checked").inner_text()
        # other levels are unknown: if they differ, submitting is refused
        lecturer_questions = LECTURER_QUESTIONS_S2 if "S-2" in programme else LECTURER_QUESTIONS_S1
        result = []
        for cells in self.page.locator("table.GridStyle_yudisium tr").evaluate_all(
                "rs => rs.map(r => [...r.cells].map(c => c.innerText.trim()))"):
            if len(cells) != 6 or cells[0] == "NO":
                continue
            _, code, name, lecturer = map(normalize, cells[:4])
            if code:
                result.append(Course(code, name, lecturer_questions=lecturer_questions))
            if lecturer != "TEAM TEACHING":
                result[-1].lecturers.append(lecturer)
        options = self.page.locator("#mk_kuesioner option").evaluate_all("os => os.map(o => [o.value, o.text])")
        for course in result:
            matches = [v for v, text in options if v and text.strip().startswith(course.code + " ")]
            if len(matches) != 1:
                raise IpdError(f"{course.code}: found {len(matches)} dropdown options, expected 1.")
            course.option = matches[0]
        return result

    def period(self):
        """For example 2026-1. The course questionnaire page must be open."""
        return "-".join(self.page.locator(s).input_value() for s in ("#thnAjaran", "#semesterTerm"))

    def account(self):
        """The logged-in student, e.g. "5027000000, Budi Santoso"."""
        match = re.search(r"User ID:\s*(\d+,[^\n]*?)\s*(?:Hak Akses|\n|$)", self.page.locator("body").inner_text())
        if not match:
            raise IpdError("The logged-in account could not be read from the page.")
        return normalize(match[1])

    def refresh_status(self, course):
        """Read the status from the form itself, because the history table lags by up to 1 hour."""
        course.done = self._select(course)
        if not course.done:
            course.questions = self._questions()
        urls = self._lecturer_urls(course) if course.done else {}
        course.done_lecturers = {name for name, url in urls.items() if not url or self._lecturer_done(url)}

    # ---------- submitting ----------

    def submit(self, q, ratings, comment):
        """Submit one questionnaire, then check that the site recorded it. Cannot be undone."""
        self._open_form(q)
        self._fill_form(q, ratings, comment)
        self.refresh_status(q.course)
        if not (q.lecturer in q.course.done_lecturers if q.lecturer else q.course.done):
            raise IpdError(f"{q.label}: submitted, but the site still shows it as unfilled. Check manually.")

    def _open_form(self, q):
        course_done = self._select(q.course)
        if not q.lecturer:
            if course_done:
                raise IpdError(f"{q.label}: already filled.")
            return
        if not course_done:
            raise IpdError(f"{q.course.name}: the course questionnaire must be filled first.")
        url = self._lecturer_urls(q.course)[q.lecturer]
        if not url:
            raise IpdError(f"{q.label}: already filled.")
        if self._lecturer_done(url):
            raise IpdError(f"{q.label}: already filled.")
        if q.course.name not in normalize(self.page.locator("#form2 h3").first.inner_text()):
            raise IpdError(f"{q.label}: the opened form belongs to a different course.")

    def _fill_form(self, q, ratings, comment):
        page = self.page
        radios = set(page.locator("#form2 input[type=radio]").evaluate_all("es => es.map(e => e.name)"))
        if self._questions() != q.questions or radios != {f"{q.prefix}{i}" for i in range(1, len(q.questions) + 1)}:
            raise IpdError("The questions on the site differ from the script. Nothing was submitted for this form.")
        for i, rating in enumerate(ratings, 1):
            page.locator(f"#form2 input[name={q.prefix}{i}][value='{rating}']").check()
        page.locator("#txtKomentar").fill(comment)
        page.locator("#chkPermanent").check()
        with page.expect_navigation():
            page.locator("#form2 input[type=submit]").click()

    def _questions(self):
        return [normalize(t) for t in self.page.locator("#form2 td > div[style*='bold']").all_inner_texts()]

    # ---------- navigation ----------

    def _open(self, url=URL, marker="#sipform"):
        self.page.goto(url)
        if urlparse(self.page.url).hostname != self.HOST or not self.page.locator(marker).count():
            raise IpdError(f"The SIAKAD session has expired. Open {self.URL} in Chrome until the table "
                           "shows, wait 30 seconds, then try again.")

    def _select(self, course):
        """Select a course; True if its questionnaire is filled. The site keeps the choice in the session."""
        self._open()
        with self.page.expect_navigation():
            self.page.evaluate("""v => { const f = document.forms.sipform;
                f.act.value = 'mkchange'; f.mk_kuesioner.value = v; f.submit(); }""", course.option)
        heading = self.page.locator("#form2 h3")
        if not heading.count() or not normalize(heading.first.inner_text()).startswith(course.code + " "):
            raise IpdError(f"{course.name}: the site shows a different course.")
        if self.page.locator("input[name=MK1]").count():
            return False
        if "Anda sudah mengisi kuesioner untuk matakuliah ini" in self.page.locator("#form2").inner_text():
            return True
        raise IpdError(f"{course.name}: unrecognized page.")

    def _lecturer_done(self, url):
        """Open a lecturer's form; True if filled. The course page may still link to a filled form."""
        nip = parse_qs(urlparse(url).query).get("nip", [""])[0]
        self._open(url, "#form2")
        if not nip or f"[{nip}]" not in " ".join(self.page.locator("#form2 h3").all_inner_texts()):
            raise IpdError(f"The opened form does not belong to the lecturer with NIP '{nip}'.")
        if self.page.locator("input[name=DO1]").count():
            return False
        if "Anda sudah mengisi kuesioner untuk dosen di matakuliah ini" in self.page.locator("#form2").inner_text():
            return True
        raise IpdError(f"Unrecognized lecturer page for NIP {nip}.")

    def _lecturer_urls(self, course):
        """{lecturer: form URL, or None if listed as filled}. A filled course's page must be open."""
        result = {}
        for text, href in self.page.locator("#form2 table.FilterBox tr").evaluate_all(
                "rs => rs.map(r => [r.cells[0].innerText, r.querySelector('a')?.getAttribute('href') ?? null])"):
            name = self._match_name(normalize(text).split(" - ", 1)[-1], course.lecturers)
            if name in result:
                raise IpdError(f"{course.name}: two rows match {name}")
            result[name] = urljoin(self.URL, href) if href else None
        if set(result) != set(course.lecturers):
            raise IpdError(f"{course.name}: the form and the table list different lecturers.")
        return result

    @staticmethod
    def _match_name(plain, titled):
        """Name without titles (form) -> name with titles (table). Exactly one must match.

        The form may shorten a word to its first letters, e.g. "Budi S" for "Budi Santoso".
        """
        def words(s):
            return re.findall(r"[^\W_]+", s.lower())
        matches = [t for t in titled if all(any(w.startswith(p) for w in words(t)) for p in words(plain))]
        if len(matches) != 1:
            raise IpdError(f"Lecturer '{plain}' matches {len(matches)} of {titled}")
        return matches[0]
