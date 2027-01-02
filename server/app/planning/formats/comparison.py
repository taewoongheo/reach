"""The comparison format: two ways to train next to each other, and a study that says who won.

Taken from the 26 comparison videos of one account. The numbers in `style` are their medians.
"""

from app.planning.formats.schema import Format, Question, Search, Slot

COMPARISON = Format(
    name="comparison",
    title="비교",
    about="같은 근육을 키우는 두 방법을 나란히 놓고, 연구 결과로 어느 쪽이 이겼는지 말합니다.",
    topic_shape=(
        "A vs B: two ways to train the same muscle or reach the same goal, such as two exercises, "
        "two ways to do the sets, or two ranges of motion."
    ),
    style=(
        "About 80 words in total and never more than 95, which is 30 seconds when spoken. Short "
        "fragments, the way one lifter tells another: '16 guys, 6 weeks, triceps pushdowns.' "
        "Plain gym words a fifteen-year-old knows, never the words of a paper. Only a few round "
        "numbers. It is sure of itself: no 'small study, but'. No greeting, no call to follow, no "
        "name of a study or a scientist."
    ),
    slots=[
        Slot(
            name="hook",
            title="훅",
            about="첫 문장. 이긴 쪽과 차이를 바로 말해 놀라게 합니다.",
            job=(
                "One sentence of about 9 to 15 words that stands on its own and is almost hard to "
                "believe. Say who won and by how much, in words or as a ratio: 'twice as much', "
                "'almost halved', '40% more'. When both came out the same, say that the famous "
                "one isn't better. Name the muscle. Never vague, such as 'is not the best way', "
                "and never a question with an easy answer."
            ),
            examples=[
                "One drop set grew the triceps twice as much as three full sets.",
                "Flat plus incline bench grew less upper chest than incline alone.",
                "Slow reps almost halved their bench gains.",
                "This is going to piss some people off, but the cable lateral raise isn't better.",
            ],
            sums_up="result",
        ),
        Slot(
            name="setup",
            title="인원과 기간",
            about="몇 명이 몇 주 동안 했는지 짧게 말해 진짜 실험임을 보여 줍니다.",
            job=(
                "How many people, how many weeks, and the exercise or the muscle. Fragments, not a "
                "full sentence. The two sides come in the next part, so they are not named here. "
                "It is one study with real people in it, never a review of many studies."
            ),
            examples=["16 guys, 6 weeks, triceps pushdowns."],
            required=True,
            is_fact=True,
        ),
        Slot(
            name="sides",
            title="A와 B",
            about="두 집단이 각각 무엇을 했는지 말합니다. 다들 하는 방법이 먼저 나옵니다.",
            job=(
                "What each group did, one short sentence per side, and that everything else was "
                "the same. The way everyone does it comes first."
            ),
            examples=[
                "Half did three sets of 12, resting between each one. The other half did one set "
                "of 12, dropped the weight and kept going.",
                "One arm did pushdowns, the other did overhead extensions. Same cable, same sets.",
            ],
            is_fact=True,
        ),
        Slot(
            name="taunt",
            title="편들기",
            about="질 쪽이 맞아 보이게 한마디 거들어 결과를 궁금하게 만듭니다.",
            job=(
                "A short aside about one of the two groups that were just described, in 3 to 15 "
                "words. It makes the side that is about to lose look right: it is what everyone "
                "does, it felt harder, it looked like the easy job. Said about the people in the "
                "study, as 'they', 'the slow group' or 'the upright one'. Never about some other "
                "guy, and never a sentence that could stand in any other video. So the examples "
                "are for the idea, and their words are not used again."
            ),
            examples=[
                "And it was over in a fraction of the time.",
                "The lifting group thought they had the easy job.",
                "The upright one, that's how everyone sits.",
                "And Nordics are supposed to be the king of hamstring exercises.",
                "The push-up guys never touched a barbell.",
                "It looked weaker the whole time.",
            ],
        ),
        Slot(
            name="measurement",
            title="측정",
            about="어떻게 쟀는지 말하며 결과 직전에 뜸을 들입니다.",
            job=(
                "How they found out, in one short sentence that builds tension. It may ask the "
                "viewer to guess, but only when the first line did not say who won."
            ),
            examples=[
                "Then they scanned their arms with an MRI.",
                "Now guess which leg grew more. Then they scanned the front of the quad.",
            ],
            is_fact=True,
        ),
        Slot(
            name="result",
            title="결과",
            about="진 쪽 숫자, 이긴 쪽 숫자, 그래서 무슨 뜻인지를 차례로 말합니다.",
            job=(
                "The number of the side that lost, then the number of the side that won. One "
                "pair of numbers only, the one that proves the first line. Without a number for "
                "each side there is no result, and a number nobody can picture, such as an effect "
                "size, is none: it is in percent, millimeters, kilos or the like. Then one short "
                "line with what it means. When both are the same, say so and add the catch."
            ),
            examples=[
                "Three sets, plus 5%. One drop set, plus 10. Less time, twice the growth.",
                "Dumbbells, plus 4%. Cables, plus 4. Same growth. So stop waiting for the cable.",
            ],
            required=True,
            is_fact=True,
        ),
        Slot(
            name="share",
            title="공유 대상",
            about="진 쪽 방법을 쓰는 친구를 떠올리게 해서 공유하게 합니다.",
            job=(
                "'Send this to the friend who ...' with one habit of someone who does the side "
                "that lost, so exact that the viewer thinks of a name. At most 12 words, and not "
                "the detail that was already used before the result."
            ),
            examples=[
                "Send this to the guy who spends an hour on arms.",
                "Send this to the friend who does every bench on chest day.",
            ],
        ),
    ],
    searches=[
        Search(
            name="study",
            title="두 방법을 직접 비교한 연구",
            wanted=(
                "A study with real people that compared exactly the two sides of the topic, and "
                "gives each side a result as a number that a viewer can picture: percent, "
                "millimeters, kilos or the like. A study about something similar does not count."
            ),
            query="A study compared {topic}.",
            slots=["setup", "sides", "measurement", "result"],
            library="facts",
            count=10,
            one_source=True,
        ),
        Search(
            name="taunt",
            title="한쪽을 편들거나 놀리는 말",
            wanted="What people say when they defend one of the two sides or laugh at the other.",
            example="I'll just do three drop sets then lol",
            slots=["taunt"],
            library="comments",
            count=20,
        ),
        Search(
            name="share",
            title="친구의 운동 습관을 놀리는 말",
            wanted="What people say when they tease a friend about how he does this in the gym.",
            example="bro rests ten minutes between sets and calls it a workout",
            slots=["share"],
            library="comments",
            count=20,
        ),
        Search(
            name="hook",
            title="비슷한 비교 영상의 첫 문장",
            wanted="The first line of a video with a similar comparison.",
            example="One drop set grew the triceps twice as much as three full sets.",
            slots=["hook"],
            library="hooks",
            count=10,
            same_format=True,
            hits_only=True,
        ),
    ],
    questions=[
        Question(
            # "From a single picture" ruled out drop sets against normal sets, the best video of
            # the account. What takes time, such as resting or going on, has to count as well.
            title="소리 없이 나란히 보여 줘도 다르게 보이나",
            text=(
                "Two people do A and B next to each other in one silent shot. Would a viewer see "
                "that they do something different, such as another exercise, position or speed, or "
                "one of them resting while the other keeps going?"
            ),
            required=True,
        ),
        Question(
            title="A와 B의 목적이 같은가",
            text=(
                "Do A and B have the same goal, so that someone would do one instead of the other?"
            ),
            required=True,
        ),
        Question(
            title="헬스장에 다니는 많은 사람이 이미 한쪽을 하고 있나",
            text="Do many people who go to a gym already do one of the two?",
            required=False,
        ),
        Question(
            title="결과를 들으면 반박하고 싶어지나",
            text="Would the result make some of them want to argue against it?",
            required=False,
        ),
        # The end of the video is a pair of numbers.
        Question(
            title="두 결과의 차이가 큰가 (1.5배 이상)",
            text=(
                "Is the gap between the two results big, such as one and a half times as much or "
                "more?"
            ),
            required=False,
        ),
    ],
)
