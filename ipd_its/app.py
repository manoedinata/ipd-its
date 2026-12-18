"""The list, sync and isi (submit) commands."""
from .models import IpdError
from .ratings import RatingStore


class App:
    def __init__(self, site, folder, course_filter="", ask=input):
        self.site = site
        self.ask = ask
        self.courses = [c for c in site.courses() if course_filter.lower() in c.name.lower()]
        if not self.courses:
            raise IpdError("No matching course.")
        self.store = RatingStore(folder, site.period())
        self.account = site.account()
        print(f"Account: {self.account}\n")

    def list(self):
        def mark(done):
            return "OK   " if done else "BELUM"  # same words as the site
        for course in self.courses:
            self.site.refresh_status(course)
            print(f"{mark(course.done)}  {course.code} {course.name}")
            for name in course.lecturers:
                print(f"  {mark(name in course.done_lecturers)}  {name}")

    def sync(self):
        for course in self.courses:
            self.site.refresh_status(course)
            for q in course.pending():
                print("created" if self.store.create(q) else "exists ", self.store.path(q))

    def submit(self, target):
        queue = self._queue(target)
        if not queue:
            print("Nothing is ready to submit.")
            return
        print()
        for q, ratings, comment in queue:
            print(f"SUBMIT     {q.label}\n           ratings {' '.join(map(str, ratings))} | {comment}")
        print(f"\n{len(queue)} questionnaire(s) as {self.account}. They CANNOT be changed after submitting.")
        if self.ask("Type 'yes' to submit: ").strip().lower() != "yes":
            print("Cancelled, nothing was submitted.")
            return
        for q, ratings, comment in queue:  # the first error stops everything
            self.site.submit(q, ratings, comment)
            print("SUBMITTED ", q.label)

    def _queue(self, target):
        """Questionnaires ready to submit; the others are printed with the reason."""
        queue = []
        for course in self.courses:
            self.site.refresh_status(course)
            course_ready = course.done
            for q in course.pending():
                if target == ("mk" if q.lecturer else "dosen"):
                    continue
                try:
                    ratings, comment = self.store.read(q)
                    if q.lecturer and not course_ready:
                        raise ValueError("the course questionnaire must be filled first")
                except ValueError as e:
                    print(f"SKIPPED    {q.label}: {e}")
                    continue
                if not q.lecturer:
                    course_ready = True
                queue.append((q, ratings, comment))
        return queue
