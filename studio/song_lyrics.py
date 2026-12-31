"""How each song is sung: the sheet's lyrics with key words and hook lines repeated for rhythm.

The first line is always the memory hook exactly as the sheet has it. Every sheet line is kept.
"""

ARRANGED = {
    "SCI-01-01": """[Hook]
Join, split, kick out, swap, give-and-take.
Join, join! Split, split! Kick out, swap, give-and-take!
[Verse]
Join is combination, two become one,
Split is decomposition, one comes undone,
Kick out is displacement, the stronger takes the seat,
Swap is double displacement, partners trade and meet,
[Hook]
Join, split, kick out, swap, give-and-take!
[Verse]
Give-and-take is redox, redox, oxygen moves on,
One side gains it, the other side's is gone.
[Hook]
Join, join! Split, split! Kick out, swap, give-and-take!
Join, split, kick out, swap, give-and-take!""",
    "SCI-02-03": """[Hook]
Will Grandpa please bake bread?
Bake bread, bake bread! Will Grandpa please bake bread?
[Verse]
Will: washing soda, ten waters inside,
Grandpa: gypsum, with two to hide,
Please: plaster of Paris, only a half, only a half,
[Hook]
Will Grandpa please bake bread?
[Verse]
Bake: baking soda, the baker's craft,
Bread: bleaching powder, keeps water clean,
Five useful salts, now you have seen.
[Hook]
Bake bread, bake bread! Will Grandpa please bake bread?
Will Grandpa please bake bread?""",
    "SCI-05-01": """[Hook]
My old sister sells lovely apples.
My old sister, my old sister, sells lovely apples!
[Verse]
My is mouth, mouth, the chewing's begun,
Old: oesophagus, pushing it on,
Sister: stomach, stomach, churning it round,
[Hook]
My old sister sells lovely apples!
[Verse]
Sells: small intestine, where the goodness is found,
Lovely: large intestine, water drawn back,
Apples: anus, the end of the track.
[Hook]
My old sister, my old sister, sells lovely apples!
My old sister sells lovely apples!""",
    "SCI-05-03": """[Hook]
Vicky and Vani argue.
Vicky and Vani, Vicky and Vani, Vicky and Vani argue!
[Verse]
Vicky: a vein, a vein brings the blood back in,
And: the atrium, where it waits to begin,
Vani: the ventricle, pumps, pumps, pumps with might,
Argue: an artery carries it out of sight,
[Hook]
Vicky and Vani, Vicky and Vani argue!
[Verse]
Right side, right side, to the lungs for air,
Left side, left side, to the body, everywhere.
[Hook]
Vicky and Vani, Vicky and Vani, Vicky and Vani argue!
Vicky and Vani argue!""",
    "SCI-05-06": """[Hook]
Catch light, split water, cook carbs.
Catch, catch, catch light! Split, split, split water! Cook, cook, cook carbs!
[Verse]
Chlorophyll catches the light of the sun,
Light splits water, the work has begun,
[Hook]
Catch light, split water, cook carbs!
[Verse]
Hydrogen stays and oxygen's freed,
Carbon dioxide becomes the sugar we need.
[Hook]
Catch, catch, catch light! Split, split, split water! Cook, cook, cook carbs!
Catch light, split water, cook carbs!""",
    "SCI-10-03": """[Hook]
Crabs in pyjamas love reading overnight.
Crabs in pyjamas, crabs in pyjamas, love reading overnight!
[Verse]
Crabs: cornea, cornea, where light comes through,
In: the iris, the iris, sizing the view,
Pyjamas: pupil, the opening small,
[Hook]
Crabs in pyjamas love reading overnight!
[Verse]
Love: the lens, the lens, focusing all,
Reading: retina, the image lands,
Overnight: optic nerve, the brain understands.
[Hook]
Crabs in pyjamas, crabs in pyjamas, love reading overnight!
Crabs in pyjamas love reading overnight!""",
    "SST-H1-01": """[Hook]
Heart, brain, sword, crown.
Heart, brain, sword, crown! Heart, brain, sword, crown!
[Verse]
Heart is Mazzini, Mazzini, Young Italy's dream,
Brain is Cavour, Cavour, the diplomat's scheme,
[Hook]
Heart, brain, sword, crown!
[Verse]
Sword is Garibaldi, his Red Shirts won,
Crown: Victor Emmanuel, eighteen sixty-one, eighteen sixty-one!
[Hook]
Heart, brain, sword, crown! Heart, brain, sword, crown!
Heart, brain, sword, crown!""",
    "SST-P5-01": """[Hook]
A gentle island draws friends.
A gentle island, a gentle island, a gentle island draws friends!
[Verse]
A: accountable rulers, answering all,
Gentle: growth of the economy, large and small,
Island: inequality, cut down, cut down,
[Hook]
A gentle island draws friends!
[Verse]
Draws: diversity, room in every town,
Friends: freedom and dignity for each one,
That's how a democracy's judged when it's done.
[Hook]
A gentle island, a gentle island, a gentle island draws friends!
A gentle island draws friends!""",
    "SST-G1-01": """[Hook]
All black rocks lie across fields.
All black rocks, all black rocks, lie across fields!
[Verse]
All: alluvial, alluvial, the river's gift,
Black: black soil, black soil, cotton's lift,
Rocks: red and yellow, iron in the grain,
[Hook]
All black rocks lie across fields!
[Verse]
Lie: laterite, laterite, leached by rain,
Across: arid, arid, sandy and dry,
Fields: forest soil, on hills up high.
[Hook]
All black rocks, all black rocks, lie across fields!
All black rocks lie across fields!""",
    "SST-E3-01": """[Hook]
I can do repayments.
I can, I can, I can do repayments!
[Verse]
I: interest rate, interest rate, the price of the loan,
Can: collateral, collateral, something you own,
[Hook]
I can do repayments!
[Verse]
Do: documents, documents, papers to show,
Repayments: how you return, return what you owe.
[Hook]
I can, I can, I can do repayments!
I can do repayments!""",
}


def arranged(code, lyrics):
    """The singing version, or the sheet's own lyrics with the hook doubled when none is written."""
    if code in ARRANGED:
        return ARRANGED[code]
    return "\n".join(line + "\n" + line if section == "hook" else line for section, line in _tagged(lyrics))


def _tagged(lyrics):
    section = "hook"
    for line in filter(None, (raw.strip() for raw in lyrics.splitlines())):
        if line.startswith("["):
            section = line.strip("[]").lower()
            yield "tag", line
        else:
            yield section, line
