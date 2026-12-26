"""What makes the posts of every business and content type travel, apart from the filming (that is playbook.py).

One line for every content type of content_types.py:
  music    mood of the background music (soundbank.py finds the track with these words)
  effect   the one real sound that belongs to this subject
  search   the pattern of what people type when they look for this. [..] is filled with the facts of the request, or left out
  tags     what the hashtags are made of
  hook     how the first line of the caption and the first second begin
  slides   what a carousel of this type shows, picture by picture
  hours    good hours to post, India time, when the user has no numbers of their own yet

FORMS says why a reel, a Short, a longer video, a carousel and a single picture work, and how each is made.
All of it is given to the agent for EVERY post, without a click. What viral_study.py learns from famous posts comes on top of it.
The hours follow the everyday life of the people who buy, within the hours that the 2026 studies of Sprout Social, Buffer and Hootsuite found good.
They are a start: as soon as a user has enough posts, the hours can be changed in the calendar.

To add a type: copy one line and use the same key as in content_types.py.
"""
from datetime import datetime, timedelta


def _c(music, effect, search, tags, hook, slides, *hours):
    return {"music": music, "effect": effect, "search": search, "tags": tags, "hook": hook, "slides": slides, "hours": hours}


CRAFT = {
    "food": _c("warm happy acoustic", "food sizzling", "[dish] in [place], best [dish] near me, [cuisine] restaurant [place]", "dish, cuisine, city + food", "the taste in one sensory sentence",
               "finished dish very close, one main ingredient, the hand that cooks, the full table, where and when to eat it", "11:30", "18:30"),
    "street_food": _c("energetic indian percussion", "food sizzling", "street food [place], famous [dish] [area], dhaba near me", "dish, city + street food, area", "the speed, the queue or the secret of the stall",
                      "the boldest hand move, the queue, the dish close, the first bite, how to find the stall", "17:00", "20:00"),
    "cafe_bakery": _c("soft jazz morning", "coffee pouring", "cafe in [place], fresh [bake] near me, birthday cake [place]", "drink or bake, city + cafe, mood", "a small tired moment that this cup solves",
                      "the bake in morning light, the oven or the hand, the cut or the pour, the best seat, opening hours if given", "09:00", "16:30"),
    "realistic": _c("calm documentary", "city street", "[subject] [place], real life [subject], [place] today", "subject, place, documentary", "a detail that makes people ask what happens here",
                    "the wide place, the person, the hands, the busiest moment, the quiet end", "12:00", "18:00"),
    "nature": _c("cinematic epic drums", "wind birds", "[animal] [place], [animal] facts, wildlife [region]", "animal or plant, region, wildlife", "the danger or the secret, not the name of the animal",
                 "the eyes, the wide habitat, the action, one true fact as a picture, the calm end", "12:00", "19:00"),
    "travel": _c("uplifting travel", "ocean waves", "places to visit in [place], [place] trip plan, best time to visit [place]", "place, region, kind of trip", "the feeling of arriving, or the thing nobody knows about the place",
                 "the great view, the way there, the food, the hidden corner, a one-day plan to save", "12:00", "20:00"),
    "hotel": _c("calm elegant piano", "ocean waves", "hotel in [place], family resort near [place], homestay [area]", "place, kind of stay, view", "the first look out of the window",
                "the view, the room with a sign of a guest, breakfast, one quiet corner, how to book", "12:00", "20:00"),
    "product": _c("upbeat modern", "whoosh", "[product] for [use], best [product], buy [product] online", "product, use, who it is for", "the annoying moment that everybody knows",
                  "the problem, the product in use, one detail very close, the result, who it is for and how to order", "12:30", "20:00"),
    "fashion": _c("stylish electronic beat", "whoosh", "[garment] for [occasion], [fabric] [garment], boutique in [place]", "garment, fabric, occasion", "the occasion or the change, never the price",
                  "the full look walking, the fabric close, a second way to wear it, the detail, sizes and how to order if given", "12:00", "20:30"),
    "fitness": _c("powerful workout", "gym weights", "[exercise] correct form, gym in [place], home workout for [goal]", "exercise, goal, city + gym", "the mistake that most people make",
                  "wrong way, right way, the detail of foot or back, how many times, when to train", "06:30", "18:00"),
    "education": _c("bright inspiring", "page turning book", "[course] in [place], learn [skill] for beginners, [course] after [class]", "course or skill, who it is for, city + classes", "the question that students are afraid to ask",
                    "the question, the simple key with real objects, a small task, the result, how to join", "12:30", "19:00"),
    "exam_coaching": _c("motivational piano", "page turning book", "[exam] coaching in [place], how to prepare for [exam], [exam] study plan", "exam, subject, city + coaching", "the worry of the last weeks, answered with one clear step",
                        "the worry, one study habit, one solved example, the plan for a week, how to join", "07:00", "19:30"),
    "tech": _c("modern technology", "keyboard typing", "[service] for [business], what is [term], [software] company [place]", "service, problem, industry", "the hour that people lose every day",
               "the lost hour, the simple cause, how the tool works in one picture, the saved time, the next step", "11:00", "16:00"),
    "app_demo": _c("light electronic", "success chime", "app for [task], how to [task] on phone, free [task] app", "task, app kind, who it is for", "the task in one sentence, done in seconds",
                   "the messy way, the first tap, the second tap, the finished result, where to get it", "11:30", "19:00"),
    "science": _c("curious mysterious", "whoosh", "why does [thing] happen, [topic] explained, amazing facts [topic]", "topic, science, facts", "an everyday thing that is stranger than it looks",
                  "the strange thing, the wrong guess, the real reason with an object, where you see it at home, one question to answer", "12:00", "19:30"),
    "history": _c("epic traditional", "wind", "history of [place], who built [monument], [king or event] story", "place, period, heritage", "one object or detail that hides a story",
                  "the detail today, the time it comes from, the people, the turning point, what is left to visit", "12:00", "19:30"),
    "real_estate": _c("calm elegant corporate", "door opening", "[flats or plots] in [area], 2 BHK near [place], house for sale [area]", "area, kind of home, city + real estate", "a family wish or a morning in the new home, never a list of rooms",
                      "the light in the main room, the kitchen in use, the view, the way to school or work, how to visit", "11:00", "18:30"),
    "events": _c("festive celebration", "crowd cheering", "[event] in [place], [festival] celebration [place], event planner [place]", "event, city, festival", "the second just before it begins",
                 "the empty place, the hands that prepare, the big moment, the faces, date and place if given", "12:00", "19:00"),
    "wedding": _c("romantic piano strings", "crowd cheering", "wedding planner in [place], [theme] wedding decoration, mehendi ideas", "theme, city + wedding, ritual", "a look or a small joke between two people",
                  "a hand, the colours, the ritual, the family laughing, how to ask for a date", "12:00", "20:30"),
    "jobs": _c("confident corporate", "keyboard typing", "[job] jobs in [place], [job] vacancy for freshers, walk-in [place]", "job title, city + jobs, experience", "the first day at work, not the word hiring",
               "a real working moment, what you will do, what you need, what you get if given, how to apply and until when", "09:00", "17:00"),
    "illustration": _c("playful light", "whoosh", "[subject] illustration, [subject] cartoon, drawing of [subject]", "subject, art style, illustration", "the funny or tender idea in one line",
                       "the character, the wish, the trouble, the turn, the smile", "12:00", "19:00"),
    "healthcare": _c("calm gentle", "", "[treatment] in [place], [symptom] what to do, [specialist] near me", "topic, specialist, city + clinic", "a worry that many people keep to themselves, said kindly",
                     "the worry, the sign to watch, one safe habit, when to see a doctor, how to book", "09:00", "18:00"),
    "beauty": _c("soft stylish lounge", "scissors salon", "[service] salon in [place], [hair or skin] care routine, bridal makeup [place]", "service, city + salon, occasion", "the look in the mirror before and after",
                 "before in honest light, the hands at work, the detail, the finished look, how to book", "11:00", "19:00"),
    "automotive": _c("driving rock", "car engine", "[model] service in [place], car wash near me, used [vehicle] [place]", "vehicle, service, city + cars", "the sound that a driver should never ignore",
                     "the sign, the part that causes it, the hands that repair it, the road again, how to book", "10:00", "18:30"),
    "finance": _c("calm confident corporate", "", "how to [goal], [product] for [person], tax saving [year]", "topic, goal, who it is for", "a money question from the kitchen table",
                  "the question, the common mistake, the simple rule, a small example without promises, where to ask", "09:30", "18:00"),
    "law_tax": _c("serious calm", "page turning book", "[document] in [place], how to register [thing], GST return help", "topic, document, city + consultant", "the letter that nobody wants to open",
                  "the letter, what it means, the papers needed, the date to remember, where to ask", "10:00", "17:00"),
    "agriculture": _c("folk acoustic", "birds wind", "[crop] farming tips, [crop] seeds price, organic farming [region]", "crop, region, farming", "what the farmer sees at sunrise and others do not",
                      "the plant or field, the problem close, what the hand does, the healthy result, where to get help", "06:30", "19:00"),
    "gardening": _c("gentle acoustic", "birds garden", "how to grow [plant], indoor plants for [place], nursery near me", "plant, season, home garden", "the plant that everybody kills by accident",
                    "the sad leaf, the cause, the right amount of water or light, the new leaf, where to get the plant", "08:00", "18:00"),
    "devotional": _c("devotional flute", "", "[temple or festival] [place], [festival] pooja time, meaning of [ritual]", "temple or deity as given, festival, place", "a quiet feeling before sunrise",
                     "the lamp, the flowers, the hands, the people together, the meaning in one sentence", "06:00", "18:30"),
    "jewellery": _c("elegant classical", "success chime", "[jewellery] designs, bridal [jewellery] [place], lightweight gold [jewellery]", "piece, occasion, city + jewellery", "the person who will wear it and why today",
                    "the piece on a real hand or neck, the craft close, the occasion, a second piece, how to visit", "11:30", "19:30"),
    "home_decor": _c("cozy lounge", "door opening", "[room] interior ideas, modular kitchen [place], small [room] design", "room, style, city + interiors", "the corner that nobody uses at home",
                     "the corner before, the idea, the material close, the room lived in, how to ask for a plan", "11:00", "19:30"),
    "home_services": _c("friendly upbeat", "hammer tools", "[service] near me, [service] in [place], how to fix [problem]", "service, problem, city + home service", "the small noise or drop at two in the morning",
                        "the problem, the quick first help, the right tool, the clean result, how to call", "09:00", "18:00"),
    "sports": _c("powerful stadium", "crowd cheering", "[sport] coaching in [place], [sport] tips, [tournament] [place]", "sport, skill, city + sports", "the second that decides everything",
                 "the face before the start, the movement, the mistake to avoid, the team, how to join", "07:00", "18:30"),
    "entertainment": _c("dance party", "crowd cheering", "[artist kind] show [place], dance class near me, live music [place]", "art form, city, event", "the silence before the first note",
                        "behind the curtain, the first move, the crowd, the best second, date and tickets if given", "13:00", "20:00"),
    "music_reel": _c("rhythmic beat", "whoosh", "[mood] music, [instrument] cover, new [style] song", "instrument, style, mood", "the strongest beat first",
                     "the instrument, the hands, the room, the peak, a question about the song", "13:00", "20:30"),
    "kids": _c("playful happy children", "applause", "play school in [place], activities for [age] year olds, preschool admission [place]", "age, activity, city + play school", "a funny and wise sentence that a child could say",
               "the mess, the try, the proud face, what was learned, how to visit", "09:30", "19:00"),
    "pets": _c("playful acoustic", "birds garden", "[pet] care tips, vet near me, [breed] food", "animal, breed, care", "what the animal would say if it could",
               "the look, the sign, the right care, the happy animal, where to get help", "08:30", "19:30"),
    "ngo": _c("hopeful emotional piano", "birds wind", "how to help [cause], volunteer in [place], [cause] awareness", "cause, city, volunteer", "one person and one day, never a large number first",
              "one person, the need with dignity, what helpers do, the change, one small thing to do today", "11:00", "19:00"),
    "environment": _c("hopeful nature", "birds wind", "solar panel for home [place], save water at home, [topic] facts", "topic, solution, city", "something that is thrown away every day",
                      "the waste, the simple change, the tool at work, the result after a month if given, how to begin", "10:00", "18:30"),
    "manufacturing": _c("industrial driving", "hammer construction", "[product] manufacturer in [place], [material] supplier, how [product] is made", "product, material, city + manufacturer", "the glowing, cutting or falling moment of the machine",
                        "raw material, the strongest step, the check by hand, the finished parts, how to order", "10:00", "16:00"),
    "handmade": _c("gentle folk", "page turning paper", "handmade [thing], [craft] from [place], custom gift for [person]", "craft, material, handmade", "the hours that nobody sees",
                   "the material, the hands, a mistake that became nice, the finished piece in use, how to order", "12:00", "20:00"),
    "offers": _c("upbeat energetic", "cash register", "[product] offer [place], [festival] sale, discount on [product]", "product, festival or sale, city", "what people do with it, then the offer exactly as given",
                 "the wish, the product, the offer exactly as given, the last day as given, how to get it", "11:00", "19:00"),
    "tutorial": _c("light positive", "success chime", "how to [task], [task] step by step, easy way to [task]", "task, tool, beginner", "the finished result, then: this is how",
                   "the result, what you need, step one, step two, the mistake to avoid and a reason to save it", "12:00", "19:30"),
    "before_after": _c("rising inspiring", "whoosh", "[thing] before and after, [service] result [place], [thing] makeover", "thing, service, before after", "the worst view of it, without a word of excuse",
                       "before, the first surprising step, the middle, the finished result from the same place, how to get it", "12:00", "19:00"),
    "behind_scenes": _c("light positive", "keyboard typing", "how [thing] is made, a day at [business], inside [place]", "work, team, city", "something that customers never see",
                        "the closed door, the early start, the problem of the day, the team, the finished work", "11:00", "18:00"),
    "customer_story": _c("warm hopeful", "door opening", "[service] review [place], [problem] solved, is [service] worth it", "service, problem, city", "the doubt of the customer, in plain words",
                         "the doubt, the first visit, the turn, life now, how to begin. Real names only when given", "11:30", "19:00"),
    "short_story": _c("cinematic emotional", "rain", "short story about [theme], [theme] short film, emotional story", "theme, short film, story", "a sentence that cannot be left alone",
                      "the strange beginning, the person, the trouble, the decision, the answer", "13:00", "20:30"),
    "motivation": _c("inspiring rising", "footsteps running", "motivation for [person], [theme] quotes, how to stay focused", "theme, who it is for, mindset", "a true and small daily fight, not a big word",
                     "the fight, the wrong thought, the better thought, one step for today, a line to save", "06:30", "20:00"),
    "news": _c("serious modern", "whoosh", "[topic] news today, [topic] latest update, [topic] explained", "topic, place, update", "the fact first, in one short sentence",
               "the fact, who it concerns, what changes, the date, where to read more", "08:00", "18:00"),
    "comedy": _c("funny quirky", "whoosh", "[situation] funny video, [profession] comedy, relatable [topic]", "situation, profession, comedy", "the situation that everybody has lived",
                 "the normal day, the small lie, it gets worse, the peak, the look at the end", "13:00", "20:30"),
    "photography": _c("stylish calm", "camera shutter", "photographer in [place], [occasion] photo shoot ideas, studio near me", "occasion, city + photographer, style", "the ordinary place where nobody expects a picture",
                      "the dull place, the odd position, the finished picture, a second frame, how to book", "12:00", "20:00"),
    "electronics": _c("modern upbeat", "success chime", "[device] price in [place], best [device] for [use], mobile shop near me", "device, use, city + mobile shop", "the usual mistake before buying",
                      "the old device, the one question to ask, the difference close, the first use, how to visit", "11:30", "19:30"),
    "grocery": _c("fresh happy", "cash register", "fresh [item] near me, supermarket in [place], monthly grocery offer", "item, season, area + supermarket", "how to see that a fruit is really fresh",
                  "the fresh item, how to choose it, a quick use at home, the shelf, opening hours if given", "08:30", "17:30"),
    "logistics": _c("driving electronic", "car engine", "packers and movers [place], courier [place] to [place], transport service [place]", "service, route, city + transport", "the thing that must not break",
                    "the precious thing, the careful packing, the road, the door that opens, how to book", "10:00", "17:30"),
    "printing": _c("rhythmic modern", "page turning paper", "[print product] printing in [place], visiting card design, flex banner near me", "print product, city + printing, design", "one night left before the big day",
                   "the screen, the first colour, the detail very close, the finished piece in the street or hand, how to order", "10:30", "17:30"),
    "gaming": _c("intense electronic", "keyboard typing", "[game kind] zone in [place], gaming cafe near me, [tournament] [place]", "game kind, city + gaming, tournament", "one life left",
                 "the face, the hands, the deciding second, the friends, how to play", "16:00", "21:00"),
}
GENERAL = _c("warm positive", "whoosh", "[subject] in [place], how to [subject], best [subject] for [person]", "subject, use, place", "the most surprising true thing about the subject",
             "the strongest picture, the problem or wish, the answer, one detail, the next step", "12:00", "18:30")

FORMS = {
    "reel": ("Reels travel to strangers when they are watched to the end, watched again and sent to a friend.",
             "Vertical, full screen. The peak or the open question is in the first two seconds. One idea, a new view every few seconds, few words on the screen, the last picture leads back into the first."),
    "short": ("Shorts are judged by how many people stay instead of swiping on, and by watching to the end.",
              "Vertical, straight into the action, one single promise that is kept in the last second. The title line says in plain search words what is seen."),
    "video": ("A longer video is found by search and kept alive by curiosity.",
              "Tell a small film: a question, two or three steps that change something, an answer. Say the subject in the first sentence, so that people and search know what it is."),
    "carousel": ("Carousels are saved and sent, because they can be read again, and every swipe is more time on the post.",
                 "Picture 1 is a cover that makes people swipe. Every picture has ONE idea and leads to the next one. The same person, place, light and colours in all of them. The last picture gives the next step."),
    "image": ("A single picture works when it is understood in one second and feels real.",
              "One clear subject in the middle of an action, a calm background, nothing important at the edges. The caption tells what the picture cannot show."),
    "post": ("Pictures and a video together reach people who scroll and people who watch.",
             "The video tells the story, the pictures show the three strongest moments of the same story with the same person, place and colours."),
}


def of(kind: str) -> dict:
    return CRAFT.get(kind or "", GENERAL)


def block(kind: str, post_format: str = "") -> str:
    """The part of the agent's orders about words, sound, search and hashtags for this type of business or content."""
    c, form = of(kind), FORMS.get(post_format or "")
    text = "\n\nWHY PEOPLE SHARE THIS KIND OF POST, AND HOW ITS WORDS AND SOUND ARE MADE:\n"
    if form:
        text += f"- This is a {post_format if post_format != 'post' else 'post with pictures and a video'}. {form[0]} {form[1]}\n"
    if post_format in ("carousel", "post"):
        text += f"- Order of the pictures: {c['slides']}. Fewer pictures: keep the first and the last idea.\n"
    return text + (
        f"- First line and first second: {c['hook']}.\n"
        f"- What people type to find it: {c['search']}. Fill [..] only with facts from the request; leave a pattern out when the fact is missing. Put the best one in the SEO title, "
        "in the first sentence of the description, in the YouTube caption and in the keywords, as a normal sentence.\n"
        f"- Hashtags: {c['tags']}. Exact ones that a real person would open. Never #viral, #trending, #fyp, #love or tags of another subject.\n"
        f"- Music (sound.music) unless the user asked for another: {c['music']}. "
        + (f"Sound effect (sound.effects): {c['effect']}, or the real sound of your main action when it fits better.\n" if c["effect"] else "No sound effect by habit, only the real sound of your main action.\n"))


def music_words(kind: str, said: str) -> str:
    """The agent's own music words, or the ones that belong to this type when it gave none."""
    return said.strip() or of(kind)["music"]


def next_times(kind: str, taken: list[datetime], now: datetime, count: int = 3) -> list[datetime]:
    """The next good free times for a post of this kind. taken = times that already have a post (at least 2 hours apart)."""
    out, day = [], now.replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(60):
        for h in of(kind)["hours"]:
            t = day + timedelta(days=d, hours=int(h[:2]), minutes=int(h[3:]))
            if t > now + timedelta(minutes=30) and all(abs((t - x).total_seconds()) >= 7200 for x in taken + out):
                out.append(t)
                if len(out) == count:
                    return out
    return out
