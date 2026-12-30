"""What each video shows: the whole stop first, then one shot for each verse line, in lyric order.

They follow the sheet's "What the student sees" and "Palace walk" columns. A mnemonic without shots here
gets them from those columns directly.
"""

STYLE = (
    "Bright, richly coloured storybook illustration for a school study video. Clean ink outlines, soft light, one clear "
    "subject, landscape. Keep every head well below the top edge, the top left corner plain background, and the bottom fifth simple. Any students shown are Indian teenagers in school "
    "clothes. Absolutely no text, letters, numbers, formulas or labels anywhere."
)

# Lines whose picture has a face in the top left corner.
LABEL_RIGHT = {"Heart is Mazzini, Young Italy's dream,"}

SHOTS = {
    "SCI-01-01": [
        "A school chemistry lab bench with five glass trays in a row: a burning magnesium ribbon; a lump of white limestone; an iron nail in blue solution; two beakers pouring together into a yellow cloud; a black powder heated in a glass tube.",
        "Close view of the first tray: a strip of magnesium ribbon burning in air with a dazzling white flame, a small pile of white ash under it, two streams of light merging into one.",
        "Close view of the second tray: one lump of white limestone heated strongly from below, cracking into two parts, a white crumbly solid on the left and a puff of gas rising on the right.",
        "Close view of the third tray: a grey iron nail standing in blue copper sulphate solution in a test tube, a reddish-brown copper coat forming on the nail and the solution turning pale green.",
        "Close view of the fourth tray: two clear colourless solutions poured from two test tubes into one beaker, a bright yellow solid cloud forming and settling.",
        "Close view of the fifth tray: black copper oxide powder in a horizontal glass tube heated by a burner, turning reddish-brown copper at one end while a gas flows through, small glowing blue balls being passed from the powder to the gas.",
        "Two friendly cartoon atoms side by side: the left one happily holding a glowing blue ball it has just received, the right one with open empty hands.",
    ],
    "SCI-02-03": [
        "A school lab store cupboard with five big glass jars of white powders and crystals in a row, and a cheerful Indian grandfather in an apron taking fresh bread out of a small oven beside the jars.",
        "Close view of a jar of large clear washing soda crystals, ten shiny water droplets hanging around it, and a clean folded shirt with soap bubbles beside it.",
        "The grandfather holding a chunk of white gypsum rock crystal, with exactly two shiny water droplets floating above it.",
        "A white plaster cast on a smiling student's arm, a bowl of white plaster paste beside it, and one single water droplet cut in half floating above the bowl.",
        "The grandfather sprinkling white baking soda powder from a spoon into dough, and a sponge cake rising beside it.",
        "White bleaching powder being spooned into a tank of water, the water turning from cloudy to sparkling clean, a glass of clean water beside it.",
        "The five glass jars of white powders and crystals in a row on the shelf, glowing proudly, the grandfather and two students giving thumbs up.",
    ],
    "SCI-05-01": [
        "A hotel service corridor laid out as one route: an arched door shaped like a smiling mouth, then a long conveyor belt carrying food, a big round mixing drum, a buffet counter, a wringer machine, and an exit door where an old lady sells red apples.",
        "The start of the corridor: an arched doorway shaped like a wide open mouth with white teeth chewing a sandwich.",
        "Balls of food pushed along a long soft pink tube-shaped conveyor by squeezing rings, moving downwards.",
        "A big pink stomach-shaped mixing drum churning food round and round with yellow lemon juice splashing in.",
        "A long buffet counter winding in many coils, its walls covered with tiny soft pink finger-like bumps that pick up glowing bits of food.",
        "A wide pink ribbed tube being squeezed by laundry wringer rollers, blue water drops drawn out of it and flowing back into a bucket.",
        "The end of the corridor: a plain exit door with a chute into a covered bin, and the old lady waving beside her basket of red apples.",
    ],
    "SCI-05-03": [
        "A bright gym with two young Indian women on side-by-side treadmills arguing playfully, and between them a large screen showing a simple glowing human heart, blue on one side and red on the other.",
        "A blue tube carrying round red blood cells into the top of a large cartoon heart, the cells sliding in like on a water slide.",
        "Inside the upper chamber of the cartoon heart: a cosy waiting room where round blood cell characters sit on benches waiting by a trapdoor valve in the floor.",
        "The thick muscular lower chamber of the cartoon heart squeezing powerfully, blood cells shooting upwards, a strong arm flexing beside it.",
        "A strong red artery tube carrying blood cells quickly away out of the top of the heart into the distance.",
        "On the gym screen: a heart and a pair of pink lungs joined by two tubes. The tube going from the blue side of the heart to the lungs is dark blue and full of dark blue blood cells. The tube coming back from the lungs to the red side of the heart is bright red with bright red cells. Fresh air swirls into the lungs.",
        "A bright red stream of blood cells flowing from the heart out to a whole running body silhouette, reaching the head, arms and legs.",
    ],
    "SCI-05-06": [
        "A sunny farm greenhouse bench with one large green potted leaf in sunlight, tiny pores on its underside taking in air, water rising up its stem from the roots, bubbles leaving the leaf.",
        "Close view of the green leaf: sunbeams caught by many small bright green chloroplasts inside the leaf cells, glowing.",
        "Inside the leaf: a sunbeam striking a blue water droplet and splitting it into small white balls on one side and red balls on the other.",
        "Inside the leaf: small white balls stay and are carried along on a green tray, while pairs of red balls float out of a leaf pore as bubbles into the sky.",
        "Inside the leaf: a tiny kitchen where a leaf chef takes grey and red gas molecules from the air and cooks them into a pile of sparkling white sugar cubes.",
    ],
    "SCI-10-03": [
        "An optician's shop window at a metro station with a giant cut-away model of a human eye, and beside it a friendly red crab in striped pyjamas reading a book under a night lamp.",
        "Close view of the front of the giant eye model: a clear curved transparent dome at the very front with rays of light passing through it.",
        "Close front view of an eye: a colourful brown and gold ring-shaped iris, with small muscles changing the size of the dark opening in its centre.",
        "Close front view of an eye with its round black pupil in the centre, a thin beam of light passing through the small opening.",
        "Cut-away side view: a clear flexible convex lens held by small muscles inside the eye, bending rays of light to meet at one point.",
        "Cut-away side view: the curved back wall inside the eye like a cinema screen, showing a small upside-down picture of a tree.",
        "A bundle of glowing yellow nerve fibres running from the back of the eye to a happy glowing brain.",
    ],
    "SST-H1-01": [
        "A university history corridor with four big gold-framed portraits of 19th century Italian men in a row: a dark-bearded thinker with his hand on his glowing heart; a round-faced diplomat with small glasses and a short beard at a negotiating table; a bearded soldier in a red shirt raising a sword; a European king in military uniform with a very large moustache and a golden crown. Two students look up at them.",
        "The first portrait comes to life: the dark-bearded 19th century Italian thinker with his hand on his glowing heart, dreaming of a map of Italy shining in the clouds, young people with green, white and red flags behind him.",
        "The second portrait comes to life: the round-faced 19th century Italian diplomat with small glasses at a negotiating table, thinking hard, moving chess pieces over a map, his head softly glowing.",
        "The third portrait comes to life: the bearded 19th century Italian soldier in a red shirt raising a shining sword, leading a crowd of volunteers in red shirts.",
        "The fourth portrait comes to life: a 19th century European king in blue military uniform with a very large moustache, a golden crown on his head, green, white and red flags waving and people cheering in an Italian square.",
    ],
    "SST-P5-01": [
        "A university convocation hall with five colourful picture banners hanging in a row, and on the stage a painted backdrop of a gentle green island where a group of friends arrive by boat.",
        "A leader standing at a desk answering questions from a crowd of citizens of all ages holding up their hands, an open ledger on the desk.",
        "A growing economy: small shops, a market, a factory and tall buildings rising in steps on a green hill with a rising golden arrow.",
        "A wide gap between a rich house and a poor house being closed by people building a bridge and sharing bread, the ground becoming level.",
        "A town square where Indian people of many religions and regions, in different traditional clothes, share one long table happily.",
        "A wide open park seen from further back, empty blue sky filling the whole top left. In the middle distance and to the right, a woman and a man walk side by side with dignity, hands free, broken chains on the ground behind them, white doves flying on the right.",
        "A balance scale in the convocation hall being checked by students, with small figures of happy citizens on it.",
    ],
    "SST-G1-01": [
        "An Indian rural bus stand with a large picture board showing six fields of different coloured soil in a row, and big black rocks lying across the fields behind it.",
        "A wide Indian river plain with soft light-brown silt left by the river, green rice and wheat fields, a farmer smiling.",
        "A field of deep black cracked soil with rows of white fluffy cotton plants, a farmer picking cotton.",
        "A field of red and yellow soil on a dry plateau with old reddish rocks, millet growing.",
        "Heavy monsoon rain washing through brick-red soil on a hillside, water carrying minerals down, a stack of cut red laterite bricks beside it.",
        "A dry sandy desert in Rajasthan with golden dunes, a camel, a thorny bush and hot sun.",
        "Dark rich soil on the floor of a hill forest in the Himalayas, tall pine trees on steep slopes, fallen leaves.",
    ],
    "SST-E3-01": [
        "A bank kiosk in a food court where an Indian woman who runs a food stall sits across from a friendly bank clerk, with a pile of coins, a set of shop papers, a folder of documents and a calendar on the counter.",
        "The bank clerk placing a small extra stack of gold coins on top of a big stack of coins, showing the extra that is paid for a loan.",
        "The stall owner handing her shop papers and a small model of her stall to the clerk, who locks them safely in a glass box.",
        "Close view of a desk with a folder of documents, an identity card with a simple face picture, and a hand signing with a pen.",
        "A calendar with one coin placed on each month in turn, the stall owner happily handing over a coin to the clerk.",
    ],
}


def shots_for(row, verses):
    """[(name, prompt)]: the wide shot and one for each verse line."""
    made = SHOTS.get(row["ID"])
    if made:
        if len(made) != len(verses) + 1:
            raise ValueError(f"{row['ID']} has {len(verses)} verse lines but {len(made) - 1} shots")
        return made
    scene = row["What the student sees (the scene)"]
    place = f"{row['Memory palace']}, {row['Spot']}"
    return [f"{place}: {scene}"] + [
        f"{place}. The part of this scene that shows \"{line}\", large and clear: {scene}" for line in verses
    ]
