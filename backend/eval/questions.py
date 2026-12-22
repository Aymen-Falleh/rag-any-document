"""Reader-style questions for the real-book evaluation.

Each item: (question, [regexes the answer must contain], ground-truth regex locating the
passage in the book or None for out-of-scope questions, optional "followup").
Books are NOT in the repo: put your own copies in test_documents/ (see eval/README.md).
"""

NF = "couldn't find"

BOOKS = {
    "ddia": "Kleppmann, Martin _ - libgen.li.pdf",
    "astro": "9780393609394.pdf",
    "silent": "Michaelides, Alex - The Silent Patient(Z-Lib.io).pdf",
    "atomic": "Atomic Habits(Z-Lib.io).pdf",
    "blink": "Blink_ The Power of Thinking Without Thinking (Z-lib.io)-1.pdf",
}

Q = {
    "astro": [
        (
            "Why does the author say we are connected to the universe, not just living in it?",
            ["element|atom|star|chemic"],
            r"We do not simply live in this universe|universe is in us",
        ),
        (
            "Who discovered the cosmic microwave background, and in what year?",
            ["Penzias", "Wilson", "1964"],
            r"Penzias and Robert Wilson",
        ),
        (
            "Why were they measuring microwaves in the first place?",
            ["interfer|noise|communicat|signal"],
            r"Penzias and Wilson sought to measure|noise-free communica",
            "followup",
        ),
        (
            "What is dark energy, according to the author?",
            ["pressure|opposite|repuls|acceler|expan"],
            r"Dark energy is a mysterious pressure|dark energy",
        ),
        (
            "How much time had passed since the beginning when the four forces had become distinct?",
            ["trillionth"],
            r"trillionth of a second has passed",
        ),
        (
            "Which elements are the most common elements of life on Earth?",
            ["hydrogen", "oxygen", "carbon", "nitrogen"],
            r"four most common elements of life",
        ),
        ("What is a good recipe for chocolate cake?", [NF], None),
    ],
    "silent": [
        (
            "Why did Theo want to work at the Grove so badly?",
            ["Alicia"],
            r"uniquely qualified to help Alicia|help Alicia",
        ),
        ("Where was Alicia sent after the trial?", ["Grove"], r"admitted to the Grove|the Grove"),
        (
            "What did Alicia paint after her husband's death and what was it titled?",
            ["Alcestis"],
            r"One word: Alcestis|Alcestis",
        ),
        (
            "Who is the clinical director of the Grove?",
            ["Diomedes"],
            r"clinical director of the Grove",
        ),
        (
            "Who is the narrator and what is his profession?",
            ["Theo", "psychotherapist"],
            r"forensic psychotherapist|Theo Faber",
        ),
        ("What is the capital of Australia?", [NF], None),
    ],
    "ddia": [
        (
            "What are the trade-offs between LSM-trees and B-trees?",
            ["write", "read"],
            r"LSM-trees.{0,200}B-trees|B-trees.{0,200}LSM-trees|Comparing B-Trees and LSM-Trees",
        ),
        (
            "What is a write-ahead log and why do B-trees use one?",
            ["append", "crash|recover|lost"],
            r"write-ahead log",
        ),
        (
            "What is split brain and why is it dangerous?",
            ["leader", "conflict|corrupt|lost|both"],
            r"split brain",
        ),
        (
            "In the social network home timeline case study, how many posts per second are there?",
            ["5,800|5800"],
            r"5,800 posts per second",
        ),
        (
            "Which nonfunctional requirements were examined in the chapter about defining nonfunctional requirements?",
            ["performance", "reliability", "scalability", "maintainability"],
            r"nonfunctional requirements: per.{0,3}formance",
        ),
        (
            "Qu'est-ce que le split brain et pourquoi est-ce dangereux ?",
            ["leader|leaders|chef|maître"],
            r"split brain",
        ),
        ("How do I bake sourdough bread?", [NF], None),
    ],
    "atomic": [
        (
            "What is the difference between goals and systems?",
            ["system", "goal", "process|result"],
            r"Goals are about the results|Systems are about the processes",
        ),
        (
            "If I get 1% better every day for a year, how much better will I be?",
            ["37|thirty-seven"],
            r"thirty-seven times better|37 times better",
        ),
        (
            "What are the four laws of behavior change?",
            ["obvious", "attractive", "easy", "satisfying"],
            r"Make it obvious\. The 2nd law",
        ),
        (
            "What is habit stacking and who did the author learn it from?",
            ["Fogg"],
            r"refer to as habit stacking",
        ),
        ("Explain the two-minute rule.", ["two minutes|2 minutes"], r"two minutes|TWO-MINUTE RULE"),
        (
            "Who was Dave Brailsford and what did he do?",
            ["British Cycling|cycling", "1 percent|one percent|marginal|aggregation|small"],
            r"Brailsford",
        ),
        ("What does the author recommend about cryptocurrency investing?", [NF], None),
    ],
    "blink": [
        (
            "What does Gladwell mean by the adaptive unconscious?",
            ["unconscious", "quick|rapid|fast|judgment|decision|computer"],
            r"adaptive unconscious",
        ),
        ("What is thin-slicing?", ["unconscious", "pattern"], r"Thin-slicing.{0,10}refers to"),
        (
            "Why did experts doubt that the Getty kouros was genuine?",
            ["fake|forg|intuiti|instinct|repulsion|first glance|glimpse"],
            r"kouros",
        ),
        (
            "How accurately can John Gottman predict whether a couple will stay married?",
            ["95"],
            r"95 percent accuracy",
        ),
        (
            "And if he watches them for only fifteen minutes?",
            ["90|go percent"],
            r"watches a couple for fifteen minutes",
            "followup",
        ),
        ("Who was Amadou Diallo?", ["Guinea|peddler|immigrant|shot|police"], r"Amadou Diallo"),
        (
            "What happened in the Millennium Challenge war game?",
            ["Van Riper|Red Team|red team", "won|defeat|sank|sunk|destroy|lost|sixteen"],
            r"Millennium Challenge",
        ),
    ],
}
