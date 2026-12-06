"""Small reference corpus for retrieval-augmented answers. Passages are short paraphrased
summaries of the named public sources and MUST be clinically reviewed before launch.
Phase 3+ can swap this for a FAISS/Chroma index over full documents."""
import re

REFS = [
    {"id": 1, "title": "CDC – Urgent Maternal Warning Signs", "url": "https://www.cdc.gov/hearher/maternal-warning-signs/index.html",
     "text": "Urgent warning signs during and after pregnancy include headache that won't go away or gets worse, dizziness or fainting, changes in vision, fever, trouble breathing, chest pain or fast-beating heart, severe belly pain that doesn't go away, severe swelling, redness or pain in the legs or arms, baby moving less or not at all, vaginal bleeding or fluid leaking, thoughts of hurting yourself or your baby, and overwhelming tiredness. Call emergency services or go to the hospital."},
    {"id": 2, "title": "ACOG – Preeclampsia and High Blood Pressure During Pregnancy", "url": "https://www.acog.org/womens-health/faqs/preeclampsia-and-high-blood-pressure-during-pregnancy",
     "text": "Preeclampsia is a pregnancy complication with high blood pressure, usually after 20 weeks, sometimes with protein in the urine or signs of organ stress. Symptoms can include severe headaches, vision changes, upper abdominal pain, nausea or vomiting, sudden swelling and shortness of breath. It needs medical evaluation; blood pressure checks at every prenatal visit help detect it."},
    {"id": 3, "title": "WHO – Recommendations on antenatal care for a positive pregnancy experience", "url": "https://www.who.int/publications/i/item/9789241549912",
     "text": "Antenatal care should include regular contacts with a health professional, monitoring of blood pressure, anaemia screening and iron and folic acid supplementation as advised, healthy eating and staying physically active, tetanus vaccination, and counselling about danger signs and birth preparedness. Contacts are recommended at least eight times during pregnancy."},
    {"id": 4, "title": "WHO – Recommendations on antenatal care (nutrition & activity)", "url": "https://www.who.int/publications/i/item/9789241549912",
     "text": "Pregnant women are advised to eat a healthy balanced diet with enough energy and protein, daily iron and folic acid supplements as prescribed, and to limit caffeine. Regular moderate physical activity such as walking is generally encouraged unless a clinician advises otherwise. Alcohol and tobacco should be avoided."},
    {"id": 5, "title": "ACOG – Morning Sickness: Nausea and Vomiting of Pregnancy", "url": "https://www.acog.org/womens-health/faqs/morning-sickness-nausea-and-vomiting-of-pregnancy",
     "text": "Mild nausea and vomiting is common in early pregnancy. Small frequent meals, ginger and rest may help. Severe vomiting where a woman cannot keep fluids down, loses weight or becomes dehydrated needs medical care."},
    {"id": 6, "title": "ACOG – Gestational Diabetes", "url": "https://www.acog.org/womens-health/faqs/gestational-diabetes",
     "text": "Gestational diabetes is high blood sugar first found in pregnancy, usually screened between 24 and 28 weeks. Management may include meal planning, physical activity, glucose monitoring and sometimes medicine, as directed by the care team."},
    {"id": 7, "title": "WHO – Postnatal care of the mother and newborn", "url": "https://www.who.int/publications/i/item/9789241506649",
     "text": "Mothers should have postnatal checks in the first 24 hours and again around day 3, between days 7 and 14, and at six weeks. Seek urgent care for heavy bleeding, fever, severe headache, foul-smelling discharge, painful swollen legs, breathing difficulty or low mood that affects daily life."},
    {"id": 8, "title": "WHO – Infant and young child feeding (breastfeeding)", "url": "https://www.who.int/news-room/fact-sheets/detail/infant-and-young-child-feeding",
     "text": "Breastfeeding is recommended to start within the first hour after birth and exclusively for the first six months, then continuing with complementary foods. Mothers having difficulty should seek support from a trained health worker or lactation counsellor."},
    {"id": 9, "title": "ACOG – Nutrition During Pregnancy", "url": "https://www.acog.org/womens-health/faqs/nutrition-during-pregnancy",
     "text": "During pregnancy, extra iron, folic acid, calcium, vitamin D, choline, and protein support fetal growth and maternal health. Eat balanced meals with whole grains, lentils, leafy greens, dairy or fortified foods, and stay well hydrated. Avoid unpasteurized dairy, raw or undercooked meat and fish, and limit caffeine."},
    {"id": 10, "title": "ACOG – Physical Activity and Exercise During Pregnancy and the Postpartum Period", "url": "https://www.acog.org/clinical/clinical-guidance/committee-opinion/articles/2020/04/physical-activity-and-exercise-during-pregnancy-and-the-postpartum-period",
     "text": "If pregnancy is uncomplicated, moderate-intensity aerobic and strength activities such as brisk walking, prenatal yoga, gentle stretching, and pelvic floor exercises are generally beneficial for about 150 minutes per week. Stop exercising and contact a clinician if you experience vaginal bleeding, dizziness, shortness of breath before exertion, chest pain, headache, muscle weakness, or fluid leaking."},
]
_STOP = set("the a an and or of to in is are for with my i me it be can what how do does should about on at".split())


def _tok(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in _STOP}


def retrieve(question: str, k: int = 3) -> list[dict]:
    q = _tok(question)
    scored = sorted(((len(q & _tok(r["title"] + " " + r["text"])), r) for r in REFS), key=lambda x: -x[0])
    return [r for s, r in scored[:k] if s > 0]
