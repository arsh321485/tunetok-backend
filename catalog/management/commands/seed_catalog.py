from django.core.management.base import BaseCommand

from catalog.models import Chapter, Item, Subject
from catalog.queries import PHOTO_LYRICS, PHOTO_NOTES, PHOTO_WORDS, SCIENCE_10
from studio.models import ExamQuestion


class Command(BaseCommand):
    help = "Load the sample CBSE Class 10 catalog"

    def handle(self, *args, **options):
        subjects = [
            ("english-10", "English Language & Literature", 20, 1),
            ("maths-10", "Mathematics", 37, 2),
            ("science-10", "Science", 44, 3),
            ("social-10", "Social Science", 31, 4),
        ]
        for slug, name, count, order in subjects:
            Subject.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "board": "CBSE", "class_name": "10", "programme": "", "video_count": count, "order": order},
            )
        for slug, name, order in [
            ("jee-physics", "Physics", 1),
            ("jee-chemistry", "Chemistry", 2),
            ("jee-maths", "Mathematics", 3),
        ]:
            Subject.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "programme": "JEE", "class_name": "", "video_count": 12, "order": order},
            )
        for slug, name, order in [
            ("neet-physics", "Physics", 1),
            ("neet-chemistry", "Chemistry", 2),
            ("neet-biology", "Biology", 3),
        ]:
            Subject.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "programme": "NEET", "class_name": "", "video_count": 16, "order": order},
            )
        science = Subject.objects.get(slug="science-10")
        for number, title, videos in SCIENCE_10:
            chapter, _ = Chapter.objects.update_or_create(
                subject=science, number=number, defaults={"title": title, "summary": f"{videos} videos"}
            )
            if title == "Life Processes":
                self._life(chapter)
            elif not chapter.items.exists():
                Item.objects.create(
                    chapter=chapter,
                    title=f"{title} in 4 minutes",
                    kind="lesson",
                    duration_seconds=245,
                    lyrics=f"A short lesson song for {title}.",
                    study_notes=f"Key ideas from {title}.",
                    words=[{"t": 0.5, "word": title.split()[0], "stands": title, "room": "Gate", "locus": "the sign"}],
                )
        life = Chapter.objects.get(subject=science, title="Life Processes")
        if not ExamQuestion.objects.filter(chapter=life).exists():
            seeds = [
                ("High chance", 5, "Explain double circulation in humans. Why do mammals and birds need it?", "Blood passes through the heart twice in one circuit: once to the lungs and once to the body. It keeps oxygen-rich and oxygen-poor blood apart, which mammals and birds need for a high energy supply."),
                ("High chance", 3, "Compare aerobic and anaerobic respiration, with one example of each.", "Aerobic respiration uses oxygen and releases more energy, as in muscle cells at rest. Anaerobic respiration does not use oxygen, as in yeast or tired muscle, and releases less energy."),
                ("Often asked", 2, "Why is diffusion not enough to supply oxygen to every cell of a large multicellular organism?", "Diffusion is too slow over long distances, so larger animals need a transport system."),
                ("Often asked", 3, "How is the inner lining of the small intestine adapted to absorb digested food?", "It has villi and microvilli that increase the surface area for absorption."),
                ("Often asked", 5, "Draw and label the human excretory system. Describe how a nephron forms urine.", "Kidneys filter blood in the nephron. Useful substances are reabsorbed and urine is formed from the waste that remains."),
                ("Worth revising", 2, "What happens to the guard cells when stomata open and close?", "When guard cells take in water they swell and the stoma opens. When they lose water the stoma closes."),
            ]
            for order, (likelihood, marks, prompt, answer) in enumerate(seeds):
                ExamQuestion.objects.create(
                    chapter=life, likelihood=likelihood, marks=marks, prompt=prompt, answer=answer, order=order
                )
        self.stdout.write(self.style.SUCCESS("Catalog ready"))

    def _life(self, chapter):
        specs = [
            ("Photosynthesis (the song)", "palace", 192, True),
            ("Photosynthesis — lyric video", "lyric", 192, False),
            ("Light and dark reactions in 4 minutes", "lesson", 245, False),
            ("Chlorophyll and the leaf", "palace", 168, False),
            ("Photosynthesis — live acoustic session", "performance", 210, False),
            ("Quiz song: 10 facts to remember", "palace", 140, False),
            ("Photosynthesis explained (lesson)", "lesson", 310, False),
            ("Path of blood, room by room", "palace", 200, True),
        ]
        lyrics = "\n".join(PHOTO_LYRICS)
        for title, kind, duration, free in specs:
            Item.objects.update_or_create(
                chapter=chapter,
                title=title,
                defaults={
                    "kind": kind,
                    "duration_seconds": duration,
                    "free_this_week": free,
                    "lyrics": lyrics,
                    "study_notes": PHOTO_NOTES,
                    "words": PHOTO_WORDS,
                },
            )
        social = Subject.objects.filter(slug="social-10").first()
        if social and not social.chapters.exists():
            chapter = Chapter.objects.create(subject=social, number=1, title="Nationalism in India", summary="Freedom movement")
            Item.objects.create(
                chapter=chapter,
                title="Nationalism in India in 4 minutes",
                kind="lesson",
                duration_seconds=245,
                free_this_week=True,
                lyrics="A four minute walk through the freedom movement.",
                study_notes="Non-cooperation, civil disobedience and the movements that built mass politics.",
                words=[{"t": 0.4, "word": "Swaraj", "stands": "Self-rule", "room": "Gate", "locus": "the flag"}],
            )
