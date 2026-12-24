"""Content types shown on the Content page.
Each type has:
  label - the name in the dropdown
  hint  - an example prompt shown in the text box
  style - words added to EVERY image prompt so all scenes share one look
  guide - rules given to the AI brain for this kind of content
To add a type: copy one block, give it a new key, save, and restart the backend.
"""

CONTENT_TYPES = {
    "auto": {
        "label": "Auto detect",
        "hint": "A cheetah hunting a deer in the African savanna. Make a 20 second video.",
        "style": "",
        "guide": "",
    },
    "food": {
        "label": "Food & beverage",
        "hint": "Promote our new masala dosa and filter coffee breakfast combo. 15 second video.",
        "style": "food photographed where it is cooked and eaten, daylight from one side, true food colours, close view",
        "guide": """- Audience: food lovers and local customers. Tone: warm, friendly, mouth-watering.
- Scenes: hero shot of the dish, ingredients or preparation, close-up of texture or steam, serving or table setting, a happy dining moment (ordinary invented people).
- Mention taste, freshness and the occasion (breakfast, family dinner, festival). Add price, offer or address ONLY if the user gave them.
- Hashtags: dish name, cuisine, #foodie, #foodphotography, plus a local tag if a place is given.
- Never claim health benefits, hygiene awards or ratings the user did not state.""",
    },
    "realistic": {
        "label": "Realistic photo",
        "hint": "A busy fish market at sunrise in Visakhapatnam. 20 second video.",
        "style": "documentary photograph, light that is really there, true colours",
        "guide": """- Everything must look like a real photograph: believable places, animals, objects, light and proportions.
- No fantasy, cartoon or surreal elements unless the user asks for them.
- Scenes: establishing wide shot, main subject close-up, action or detail, atmosphere, closing shot.
- Never show recognisable real people or celebrities.""",
    },
    "nature": {
        "label": "Nature & wildlife",
        "hint": "A cheetah hunting a deer in the African savanna. 20 second video.",
        "style": "wildlife photograph with a long lens, natural habitat, light of the described time of day",
        "guide": """- Tell a story arc: habitat, the main animal, rising tension, the climax of the action, a calm ending.
- Describe the main animal identically in every scene (species, colours, markings) so it looks consistent.
- Keep it tasteful: no blood, no gore, no injury. Show speed, focus and landscape instead.
- Use only well-known facts. Hashtags: species, habitat, #wildlife, #naturephotography.""",
    },
    "travel": {
        "label": "Travel & places",
        "hint": "Promote a weekend trip to Araku Valley. Show the hills, coffee and sunrise.",
        "style": "travel photograph as a visitor sees the place, local people and streets, true colours",
        "guide": """- Scenes: iconic view, local culture or street life, food or a local detail, a hidden gem, a sunset or closing view.
- Mention what makes the place special and who would enjoy it. Add best time, route or cost ONLY if the user gave them.
- Never invent prices, opening hours or distances.
- Hashtags: place name, region, #travel, #wanderlust.""",
    },
    "product": {
        "label": "Product & e-commerce",
        "hint": "Launch post for our steel water bottle. Highlight 24 hour cold and a leak-proof lid.",
        "style": "product photograph on a real surface where it is used, soft window light, sharp material and texture",
        "guide": """- Lead with the benefit to the buyer, then the feature that delivers it.
- Scenes: hero shot, close-up of a key detail, the product in use, a lifestyle setting, packaging or the full set.
- Never invent specifications, prices, discounts, ratings or certifications. Use only what the user gave.
- End with a clear call to action such as where to buy, only if the user gave that.""",
    },
    "fashion": {
        "label": "Fashion & beauty",
        "hint": "Festive collection of cotton sarees in rich pastel colours.",
        "style": "fashion photograph on a real street or in a shop, daylight, fabric folds and stitching easy to see",
        "guide": """- Focus on style, fabric, colour and the occasion. Do not name brands or show logos.
- Scenes: flat lay, close-up of fabric texture, the outfit worn by an ordinary invented person, accessories, the overall mood.
- Never promise skin, hair or body results, and never make medical claims.
- Hashtags: the garment or product, the season, #fashion, #style.""",
    },
    "fitness": {
        "label": "Fitness & health",
        "hint": "5 simple morning stretches for people who sit at a desk all day.",
        "style": "photograph of a real training, daylight, sweat and effort, everyday sports clothes",
        "guide": """- Tone: motivating, practical, encouraging. Give simple tips, one step per scene.
- No medical claims, no guaranteed results, no weight-loss promises.
- For health topics add a short line such as: speak to a doctor or trainer if you have a medical condition.
- Hashtags: exercise name, #fitness, #healthylifestyle.""",
    },
    "education": {
        "label": "Education & training",
        "hint": "Announce our 3 month Python course for beginners. Starts next month.",
        "style": "photograph of real students and teachers in a normal Indian classroom, home or institute, daylight",
        "guide": """- Say who it is for, what they will learn and how to join. Use only the details the user gave.
- Scenes: the learner's problem, the course or lesson, the key skills, the outcome, a call to action.
- Never invent fees, dates, placement numbers, ratings or guarantees.
- Hashtags: the subject, #learning, #education, #upskill.""",
    },
    "tech": {
        "label": "Technology & software",
        "hint": "Explain how our new mobile app helps small shops track daily sales.",
        "style": "photograph of real people using a phone or laptop at work, normal office or shop, daylight and room light",
        "guide": """- Explain in plain words: the problem, how the product solves it, the benefit.
- Scenes: the problem, the app or device in use, a key feature, the result, a call to action.
- Never invent performance numbers, security claims, customers or awards. Do not show real company logos.
- Hashtags: the technology, #tech, #innovation.""",
    },
    "real_estate": {
        "label": "Real estate",
        "hint": "New 3 BHK apartments with a park view and a gym. Visit this weekend.",
        "style": "estate agent photograph, daylight, straight lines, the rooms or the building as they really are",
        "guide": """- Describe only the features the user gave. Never invent prices, areas, approvals or possession dates.
- Scenes: exterior, living area, kitchen, bedroom or balcony, the neighbourhood or amenities.
- Tone: warm and confident, with a clear call to action such as booking a visit, if given.
- Hashtags: city or area if given, #realestate, #newhome.""",
    },
    "events": {
        "label": "Events & festivals",
        "hint": "Invite everyone to our Sankranti celebration with kite flying and sweets.",
        "style": "event photograph taken between the guests, real lamps and decorations, people celebrating",
        "guide": """- Mention date, time and venue ONLY if the user gave them.
- Scenes: the venue or decorations, the main activities, the food or music, guests of all ages with natural faces, a joyful finale.
- Treat cultural and religious festivals with respect and warmth.
- Hashtags: the event name, the festival, #celebration.""",
    },
    "jobs": {
        "label": "Jobs & hiring",
        "hint": "We are hiring a junior web developer in Hyderabad. Freshers welcome.",
        "style": "photograph of a real team at work in a normal office, daylight, relaxed faces",
        "guide": """- Cover the role, who can apply and how to apply, using only what the user gave. Never invent salary, benefits or requirements.
- Scenes: the workplace, the tools of the role, the team at work with natural faces, growth, a call to apply.
- Do not show real company logos.
- Hashtags: the role, #hiring, #jobs, #careers.""",
    },
    "illustration": {
        "label": "Illustration & cartoon",
        "hint": "A short cartoon story about a little rabbit who learns to save money.",
        "style": "clean flat vector illustration, bold shapes, vibrant colours, simple background, consistent character design",
        "guide": """- Playful, friendly and family-safe. Use ONE main character and describe it identically in every scene.
- Scenes tell a simple story with a beginning, a small problem and a happy ending.
- Keep captions short and easy to read.""",
    },
    "healthcare": {
        "label": "Hospital & clinic",
        "hint": "Free eye check-up camp at our clinic this Sunday.",
        "style": "photograph in a real clinic, daylight, staff in uniform, calm and trustworthy",
        "guide": """- Tone: calm, caring and clear. Say which service it is, who it helps and how to book, using only what the user gave.
- Scenes: the welcoming entrance, the care team at work from behind or as hands only, the equipment, a relieved family, the booking step.
- Never promise a cure or a result, never show wounds, blood or needles close up, never give a diagnosis or a medicine dose.
- Hashtags: the service, #health, #care, the city if given.""",
    },
    "beauty": {
        "label": "Salon, spa & skin care",
        "hint": "Bridal make-up and hair package at our salon for the wedding season.",
        "style": "photograph in a real salon, soft window light, real skin and hair texture",
        "guide": """- Tone: pampering and confident. Name the service and the occasion.
- Scenes: the salon, hands at work on hair, nails or make-up, products and towels, the finished style from the side or back, a happy relaxed moment.
- Never promise skin results, fairness or weight loss. No before and after pictures.
- Hashtags: the service, #salon, #selfcare, the occasion.""",
    },
    "automotive": {
        "label": "Cars, bikes & garage",
        "hint": "Free check-up for all bikes at our service centre this week.",
        "style": "car or bike photograph on a real Indian road or in a workshop, daylight, true paint colour",
        "guide": """- Say what is offered: vehicle, service, spare part or driving course. Use only the facts given, no invented mileage or price.
- Scenes: a strong opening of the vehicle, a close-up of a detail, a mechanic's hands at work, the drive, handing over the keys.
- Show safe driving only: helmets and seat belts, no racing on public roads. No brand logos.
- Hashtags: the vehicle type, #cars or #bikes, #carcare.""",
    },
    "finance": {
        "label": "Finance & insurance",
        "hint": "Explain in simple words why a family needs health insurance.",
        "style": "photograph of an ordinary family or shop owner with papers and a phone at a table, daylight",
        "guide": """- Explain one idea in plain words with an everyday example. Tone: honest and calm.
- Never promise a return, a loan approval or a tax saving, and never invent an interest rate.
- Add a short line such as: read all documents carefully before you decide.
- Scenes: the everyday worry, the simple idea, planning at a table, the relaxed family, the contact step.
- Hashtags: the topic, #savings, #insurance, #moneytips.""",
    },
    "agriculture": {
        "label": "Farming & agriculture",
        "hint": "Our organic vegetables come straight from the farm to your home.",
        "style": "photograph on a working farm, morning light, soil, crops and farmers at work",
        "guide": """- Respect the farmer: show work, care and pride. Say what is grown, sold or taught.
- Scenes: the field at sunrise, hands with soil or seeds, the crop close up, the harvest, the product ready for the customer.
- Never invent a yield, a subsidy or a certificate such as organic.
- Hashtags: the crop, #farming, #farmtotable, the region if given.""",
    },
    "devotional": {
        "label": "Temple & devotional",
        "hint": "Invite devotees to the evening aarti at our temple on Friday.",
        "style": "photograph in a real temple or home shrine, oil lamps and daylight, flowers, respectful and calm",
        "guide": """- Respectful to every religion. Never compare religions and never ask for money unless the user did.
- Scenes: the temple or prayer place, lamps and flowers, hands in prayer, the gathering from behind, a peaceful closing view.
- Mention date, time and place only if the user gave them. Never promise a miracle or luck.
- Hashtags: the festival or place, #devotional, #blessings.""",
    },
    "jewellery": {
        "label": "Jewellery & gold",
        "hint": "New temple jewellery collection for brides.",
        "style": "close photograph of the piece worn or on plain cloth, soft window light, true gold colour, fine work easy to see",
        "guide": """- Lead with the craft and the occasion. Never invent a purity, a weight, a price or a certificate.
- Scenes: a sparkle close-up, the full piece, the craftsman's hands, the piece worn on neck or hand without a face, the gift box.
- Hashtags: the piece, #jewellery, #bridal, #gold.""",
    },
    "home_decor": {
        "label": "Interiors & home decor",
        "hint": "We turn a small living room into a bright and cosy space.",
        "style": "interior photograph of a lived-in Indian home, window light, wide view",
        "guide": """- Show the idea and how it feels to live there. Say what the user really offers.
- Scenes: the room before it is styled, the plan or materials, a detail, the finished room, a family using it.
- Never invent a price, a time to finish or a brand.
- Hashtags: the room, #interiordesign, #homedecor.""",
    },
    "home_services": {
        "label": "Repair, cleaning & home services",
        "hint": "AC service at your home before the summer starts.",
        "style": "photograph of a worker in uniform doing the job in a normal home, daylight",
        "guide": """- Start with the everyday problem, then show the quick help. Say the service, the area and how to book, only if given.
- Scenes: the problem, the worker arriving with tools, hands at work, the clean result, the thankful family from behind.
- Never invent a guarantee, a price or an arrival time.
- Hashtags: the service, #homeservice, the city if given.""",
    },
    "sports": {
        "label": "Sports & games",
        "hint": "Admissions open for our cricket academy summer camp.",
        "style": "sports photograph with a long lens, frozen action, dust and sweat, daylight or stadium light",
        "guide": """- Energy first: movement in the first second. Say the sport, who can join and when, only if given.
- Scenes: the build-up, the key action, the team effort, the winning moment, the call to join.
- No real players, clubs, league names or logos. No betting.
- Hashtags: the sport, #sports, #training.""",
    },
    "entertainment": {
        "label": "Music, dance & entertainment",
        "hint": "Dance show by our academy students this Saturday evening.",
        "style": "concert or stage photograph from the audience, real stage lights, some motion blur",
        "guide": """- Tone: exciting and warm. Say the show, the artist's group and the date only if given.
- Scenes: the empty stage, getting ready, the big moment, the cheering crowd, the invitation.
- Never use real film scenes, songs, film posters or celebrities.
- Hashtags: the art form, #live, #show.""",
    },
    "kids": {
        "label": "Kids & play school",
        "hint": "Admissions open at our play school. Show learning through play.",
        "style": "photograph of children playing and learning in a real room or playground, daylight, natural colours",
        "guide": """- Speak to parents: safe, caring, playful learning. Use only facts the user gave.
- Scenes: the colourful room, little hands painting or building, story time from behind, laughing outdoor play, the welcome.
- Show children only from behind, from far away or as hands. Never use names or personal details of a child.
- Hashtags: #playschool, #kids, #learningthroughplay.""",
    },
    "pets": {
        "label": "Pets & animals care",
        "hint": "Grooming day for dogs at our pet shop.",
        "style": "pet photograph at the eye level of the animal, daylight, real fur, at home or in a park",
        "guide": """- Tone: loving and playful. Describe the main animal the same way in every scene.
- Scenes: a cute opening look, the care or product, play, the clean happy result, the invitation.
- Animals are calm and safe. No health promises: for illness say that a vet should be asked.
- Hashtags: the animal, #pets, #petcare.""",
    },
    "ngo": {
        "label": "Social cause & awareness",
        "hint": "Ask people to join our tree planting drive on Sunday.",
        "style": "documentary photograph, daylight, volunteers and local people working together",
        "guide": """- One clear cause and one simple action the viewer can take. Hopeful, never shocking or guilty.
- Protect the dignity of people in need: no faces, no pity. Never invent numbers or ask for money unless the user did.
- Scenes: the need, the first helping hand, many people joining, the result, the invitation.
- Hashtags: the cause, #volunteer, #together.""",
    },
    "manufacturing": {
        "label": "Factory & manufacturing",
        "hint": "Show how our steel pipes are made and checked.",
        "style": "photograph inside a working factory, real machines and workers with safety gear, factory light",
        "guide": """- Show skill, quality checks and safety. Say what is made and for whom.
- Scenes: the raw material, the machine at work, a close-up of precision, the quality check, the finished goods leaving.
- Workers wear helmets and gloves. Never invent a capacity, a standard or a client.
- Hashtags: the product, #manufacturing, #madeinindia only if it is.""",
    },
    "offers": {
        "label": "Offers & sale",
        "hint": "Festival sale at our shop from Friday to Sunday.",
        "style": "photograph of the real products in a busy shop, shop light, customers choosing",
        "guide": """- Say the offer in the first second: what, how much and until when, ONLY as the user gave it.
- Scenes: the eye-catching offer moment, the best products, a happy shopper with bags from behind, the last-day reminder, the visit or order step.
- Never invent a discount, a stock number or an end date.
- Hashtags: the product, #sale, #offer, the festival if any.""",
    },
    "tutorial": {
        "label": "How-to & tips",
        "hint": "Show how to make filter coffee at home in 4 steps.",
        "style": "photograph from above or from the side, even daylight, working hands, one step at a time",
        "guide": """- Show the finished result first, then the steps in the right order, one step in each scene.
- Every step starts with a verb and can be understood without sound.
- Use only correct, safe steps. End with one tip and ask people to save the post.
- Hashtags: the skill, #howto, #tips.""",
    },
    "motivation": {
        "label": "Motivation & quotes",
        "hint": "A short motivation video for students before exams.",
        "style": "photograph of an ordinary person in an everyday effort, early daylight, honest mood",
        "guide": """- One thought only, in simple own words. Never put words into the mouth of a real person.
- Scenes: the struggle, the first small step, the effort, the view from the top, one closing line.
- Hashtags: #motivation, #mindset, the audience.""",
    },
    "news": {
        "label": "News & announcements",
        "hint": "Announce that our new branch in Vijayawada is open.",
        "style": "press photograph, daylight, the place and the people of the event",
        "guide": """- Answer who, what, when and where in the first two sentences, with only the facts the user gave.
- Neutral and correct. Never invent a quote, a number or a source, and take no political side.
- Scenes: the headline moment, the place, the detail, what changes for people, where to learn more.
- Hashtags: the subject, #announcement, the city if given.""",
    },
    "comedy": {
        "label": "Comedy & fun",
        "hint": "A funny video about waiting for the first cup of tea in the morning.",
        "style": "photograph of a funny everyday moment, natural faces, home or street, daylight",
        "guide": """- One everyday situation everybody knows, a quick build-up and a surprise at the end.
- Kind humour only: never about religion, caste, body, gender, language or a real person.
- Scenes: the normal start, the small problem, it gets worse, the surprise.
- Hashtags: the situation, #funny, #relatable.""",
    },
    "street_food": {
        "label": "Street food & dhaba",
        "hint": "Evening at our dhaba: butter naan straight from the tandoor. 20 second video.",
        "style": "street photograph at a food stall, evening bulbs, smoke, real crowd, used iron pans",
        "guide": """- Tone: Loud, hungry and friendly, like calling a friend over.
- Use only the facts the user gave. Never invent a price, a rating or a claim about hygiene.
- Hashtags: the dish, #streetfood, #foodie, the city if given.""",
    },
    "cafe_bakery": {
        "label": "Cafe, bakery & sweets",
        "hint": "Fresh plum cakes from our bakery for Christmas. 15 second video.",
        "style": "photograph in a small real cafe or bakery, morning window light, flour, crumbs, used cups",
        "guide": """- Tone: Warm and slow, like a good morning.
- Use only the facts the user gave. Say eggless, vegan or sugar free only when the user said it.
- Hashtags: the bake or drink, #bakery, #cafe, the city if given.""",
    },
    "exam_coaching": {
        "label": "Exam coaching & results",
        "hint": "NEET long term batch starts in January at our coaching centre.",
        "style": "photograph of real students studying, early daylight or a desk lamp, full notebooks",
        "guide": """- Tone: Honest and encouraging, a mentor and not a salesman.
- Use only the facts the user gave. Never invent ranks, results, marks or a selection guarantee, and never show a named topper.
- Hashtags: the exam, #studytips, #exampreparation.""",
    },
    "app_demo": {
        "label": "App & website demo",
        "hint": "Show how our app books a doctor in one minute.",
        "style": "photograph of a hand with a phone in a real place, daylight, the screen simple and not readable",
        "guide": """- Tone: Simple and quick: one problem, one tap, done.
- Use only the facts the user gave. No invented numbers, ratings or real company logos.
- Hashtags: the use, #app, #lifehack.""",
    },
    "science": {
        "label": "Science & amazing facts",
        "hint": "Why does ice float on water? 30 second video.",
        "style": "macro photograph of a real experiment or object, true colours, sharp detail",
        "guide": """- Tone: Curious, like a clever friend.
- Use only the facts the user gave. Only well known, correct facts. Say when something is a model or a guess.
- Hashtags: the subject, #science, #didyouknow.""",
    },
    "history": {
        "label": "History & heritage",
        "hint": "The story of the thousand pillar temple in Warangal.",
        "style": "photograph of old stone and rooms, low side light, one person for scale",
        "guide": """- Tone: Respectful and full of suspense.
- Use only the facts the user gave. Only well known facts. No invented dates, quotes or fights between groups.
- Hashtags: the place, #history, #heritage.""",
    },
    "wedding": {
        "label": "Weddings & love stories",
        "hint": "A one minute love story film for our wedding planning service.",
        "style": "wedding photograph between the guests, daylight and lamps, real emotion, hands and flowers",
        "guide": """- Tone: Tender, never kitschy.
- Use only the facts the user gave. Ordinary invented people. Never invent a venue, a price or names.
- Hashtags: #wedding, #weddingstory, the region if given.""",
    },
    "hotel": {
        "label": "Hotel, homestay & resort",
        "hint": "Weekend at our homestay in Coorg with coffee and rain.",
        "style": "photograph of the real room, view and breakfast, daylight, straight lines",
        "guide": """- Tone: Calm and inviting.
- Use only the facts the user gave. Never invent stars, ratings, prices or facilities.
- Hashtags: the place, #staycation, #homestay or #hotel.""",
    },
    "before_after": {
        "label": "Before & after",
        "hint": "Our team turned an old terrace into a garden. Show before and after.",
        "style": "two photographs from exactly the same position, honest daylight",
        "guide": """- Tone: Let the pictures speak, few words.
- Use only the facts the user gave. No before and after of bodies, skin or illness. Never invent how long it took.
- Hashtags: the work, #beforeandafter, #transformation.""",
    },
    "behind_scenes": {
        "label": "Behind the scenes",
        "hint": "How 200 lunch boxes leave our kitchen every morning.",
        "style": "documentary photograph in the middle of the work, hand-held, a little untidy",
        "guide": """- Tone: Open and proud, with humour.
- Use only the facts the user gave. No faces of real customers and no secrets of the business the user did not mention.
- Hashtags: the craft, #behindthescenes, #smallbusiness.""",
    },
    "customer_story": {
        "label": "Customer story",
        "hint": "How a tailor got more orders after our training.",
        "style": "portrait of an ordinary person at home or at work, window light, hands busy",
        "guide": """- Tone: Quiet and true.
- Use only the facts the user gave. Never invent a testimonial, a name or a number. Without facts from the user it is told as an example.
- Hashtags: the subject, #realstories.""",
    },
    "short_story": {
        "label": "Short film & story",
        "hint": "A boy sells kites so that he can buy his sister a school bag. 40 second video.",
        "style": "still from a real film, one clear light, ordinary people and places",
        "guide": """- Tone: A small film with a turn at the end.
- Use only the facts the user gave. No real people, no existing film, character or song.
- Hashtags: #shortfilm, #storytelling, the feeling.""",
    },
    "photography": {
        "label": "Photography & video studio",
        "hint": "Pre-wedding shoots by our studio this winter.",
        "style": "behind the camera and the finished photograph, real location light",
        "guide": """- Tone: Let the craft amaze.
- Use only the facts the user gave. Never use or promise pictures of real clients.
- Hashtags: the kind of shoot, #photography, the city if given.""",
    },
    "music_reel": {
        "label": "Music & beat video",
        "hint": "A beat video with sounds from our tea shop.",
        "style": "photograph close to instruments and hands, one real light",
        "guide": """- Tone: Few words, the rhythm leads.
- Use only the facts the user gave. No real songs, singers or film scenes.
- Hashtags: #beat, #musicreel, the instrument.""",
    },
    "gaming": {
        "label": "Gaming & e-sports",
        "hint": "Weekend tournament at our gaming zone.",
        "style": "photograph of friends lit by a screen in a real room, faces and hands",
        "guide": """- Tone: Fast, funny, among friends.
- Use only the facts the user gave. No real game names, logos or game pictures, no betting.
- Hashtags: #gaming, #gamers, #esports.""",
    },
    "handmade": {
        "label": "Handmade, art & craft",
        "hint": "Clay lamps made by hand in our village.",
        "style": "close photograph of hands and material, side light, wood, clay or thread",
        "guide": """- Tone: Patient and proud.
- Use only the facts the user gave. Never invent an origin, an age or a certificate.
- Hashtags: the craft, #handmade, #craft.""",
    },
    "gardening": {
        "label": "Plants & gardening",
        "hint": "Grow tomatoes on a small balcony in 4 steps.",
        "style": "close photograph of soil, pots and leaves, morning light",
        "guide": """- Tone: Helpful, like a neighbour.
- Use only the facts the user gave. Only safe, correct tips. No dangerous chemicals.
- Hashtags: the plant, #gardening, #balconygarden.""",
    },
    "law_tax": {
        "label": "Law, tax & consulting",
        "hint": "Three papers to check before you buy a flat.",
        "style": "photograph of a real desk with papers and hands, daylight",
        "guide": """- Tone: Calm and plain.
- Use only the facts the user gave. General information only: add that a personal case needs an expert. Never promise a result.
- Hashtags: the subject, #knowyourrights or #tax.""",
    },
    "environment": {
        "label": "Environment, solar & water",
        "hint": "Solar on our school roof: how it helps.",
        "style": "documentary photograph of the real place, wide and close, daylight",
        "guide": """- Tone: Hopeful and practical.
- Use only the facts the user gave. Never invent savings, subsidies or numbers.
- Hashtags: the subject, #environment, #sustainability.""",
    },
    "electronics": {
        "label": "Mobile & electronics shop",
        "hint": "New phones arrived at our shop, exchange your old one.",
        "style": "photograph in a real shop or home, the device in a hand, shop light and daylight",
        "guide": """- Tone: Clear and helpful.
- Use only the facts the user gave. No brand logos, no invented specifications, prices or warranty.
- Hashtags: the device, #tech, #newphone.""",
    },
    "grocery": {
        "label": "Supermarket & grocery",
        "hint": "Fresh vegetables every morning at our supermarket.",
        "style": "photograph of fresh goods and hands in a real shop, bright shop light, true colours",
        "guide": """- Tone: Neighbourly and fresh.
- Use only the facts the user gave. Never invent a price, an offer or organic.
- Hashtags: the product, #grocery, #fresh.""",
    },
    "logistics": {
        "label": "Transport, courier & logistics",
        "hint": "We move your house from Hyderabad to Bengaluru.",
        "style": "photograph of real trucks, roads and people who load with care, daylight",
        "guide": """- Tone: Reliable and human.
- Use only the facts the user gave. Never invent a delivery time, a price or a client. No brand logos.
- Hashtags: the service, #logistics, #movers.""",
    },
    "printing": {
        "label": "Printing, design & advertising",
        "hint": "Wedding cards and banners printed in one day.",
        "style": "photograph of machines, paper and ink in a real print shop, hands at work",
        "guide": """- Tone: Creative and quick.
- Use only the facts the user gave. No real brand logos. Speed and prices only from the user.
- Hashtags: the product, #printing, #design.""",
    },
}
