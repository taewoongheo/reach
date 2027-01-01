"""Whose videos are collected, and which studies are looked for."""

# The account whose comparison videos the first format was taken from.
EXAMPLE = "dialedlift"

# Accounts about training with weights, and a few that explain the body.
TIKTOK = """
dialedlift torq.method thequietgains gymxrays tenziolabs pennateapp gigagoose.fit fueltolift_
swolotips trstnn.lifts concannonfit skeletmotion coachbunny_gym bandu.fit animate2d dr_sapien
thedawgfacts manuqer trainiq.lab tylerpath jeremyethier deltabolic neildang_fitness tekio_app
overall.fitness1 nucerlifts trainerbuilt throttr synod.fit getupform thehypertrophypage
drmikeisraetel acco.lifts joechenn masstrainers markandcoach bigprotalks dr_jimstoppani
visionownitknow gavmobrien joonyfit coach.frizzle jamesashpolefitness _dylanharrigan
""".split()

GROWTH = '(hypertrophy[tiab] OR "muscle thickness"[tiab] OR "muscle growth"[tiab])'
TRAINING = '("resistance training"[tiab] OR "strength training"[tiab])'

# Studies in which two ways to train were tried for weeks and the muscles were measured.
PUBMED = [
    f"{TRAINING} AND {GROWTH} AND {way}"
    for way in (
        '("range of motion"[tiab] OR partial[tiab] OR "muscle length"[tiab])',
        '("drop set"[tiab] OR "drop sets"[tiab] OR "drop-set"[tiab] OR superset*[tiab])',
        '("rest interval"[tiab] OR "rest intervals"[tiab] OR "inter-set rest"[tiab])',
        '("free weights"[tiab] OR "free-weight"[tiab] OR machine[tiab] OR cable[tiab])',
        "(tempo[tiab] OR velocity[tiab] OR eccentric[tiab]) AND (slow[tiab] OR fast[tiab])",
        '("training frequency"[tiab] OR "split-body"[tiab] OR "full-body"[tiab])',
        '("training volume"[tiab] OR "single set"[tiab] OR "multiple sets"[tiab])',
        '("low-load"[tiab] OR "low load"[tiab] OR "light load"[tiab] OR "load progression"[tiab])',
        '("to failure"[tiab] OR "muscular failure"[tiab] OR "repetitions in reserve"[tiab])',
        '(squat[tiab] OR "leg press"[tiab] OR "leg extension"[tiab] OR "hip thrust"[tiab])',
        '("bench press"[tiab] OR "push-up"[tiab] OR "lateral raise"[tiab] OR pulldown[tiab])',
        "(biceps[tiab] OR triceps[tiab]) AND (curl[tiab] OR extension[tiab])",
        "(calf[tiab] OR calves[tiab] OR gastrocnemius[tiab])",
        '(hamstring*[tiab] OR "leg curl"[tiab] OR "Nordic"[tiab])',
        '("exercise order"[tiab] OR "exercise selection"[tiab] OR "single-joint"[tiab])',
        '("attentional focus"[tiab] OR "time of day"[tiab] OR stretching[tiab])',
    )
]
