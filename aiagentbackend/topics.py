"""Part A word lists: which words belong to which business type.

business.py asks the AI first. These lists are the second check, so a request that is clearly for something else is
stopped even when the AI is busy or too kind. To teach it a new word, add it to the right line and restart the backend.
  OWN    - any of these words means the request does talk about that business (wide lists)
  STRONG - words that point clearly to one subject (short lists, no everyday words)
  HINTS  - the example text on the Content page, made for the user's own business
"""
from brands import CATEGORY_WORDS, _norm


def _w(s: str) -> set[str]:
    return {x.strip() for x in s.split(",") if x.strip()}


_EXTRA = {
    "real_estate": "realtor,broker,brochure,floor plan,square feet,acre,acres,gated,township,interior,interiors,site visit,home loan,"
                   "sales executive,property advisor,civil engineer,architect,tower,towers,commercial space",
    "food": "restaurants,mutton,chicken,fish,prawns,paneer,mandi,curry,curries,pulihora,pongal,ariselu,vada,puri,chutney,pickle,"
            "pickles,noodles,sandwich,ice cream,milkshake,tiffin,tiffins,rice,bread,egg,eggs,cook,cooks,waiter,waiters,barista,"
            "baker,kitchen helper,delivery boy,delivery boys,dine,dining,dine-in,table booking,buffets,mess,canteen,vantakalu,"
            "bhojanam,ruchi,eat,eating,flavour,flavours,spices,masala,ghee,sweet,combo,combos,tasting",
    "education": "schools,colleges,lecturer,lecturers,tutor,tutors,faculty,python,java,neet,jee,eamcet,ssc,maths,science,english,"
                 "lesson,lessons,scholarships,campus,degree,diploma,kids,children,books,skills,internship,placement,placements,upsc",
    "fashion": "beauty,salon,parlour,parlor,makeup,spa,skincare,skin,hair,haircut,hairstyle,cosmetics,lehenga,lehengas,blouse,"
               "tailor,tailoring,cotton,silk,bridal,ethnic,necklace,earrings,bangles,shorts,suit,suits,stylist,beautician,mehndi,nails",
    "fitness": "gyms,exercises,stretch,stretches,stretching,protein,trainers,coach,pilates,running,marathon,crossfit,hospital,clinic,"
               "doctor,doctors,nurse,dental,dentist,physiotherapy,healthy,nutrition,nutritionist,steps,body,membership,medicine",
    "tech": "web,web developer,web developers,developers,website design,programmer,engineer,engineers,programming,code,data,server,"
            "hosting,cyber security,cybersecurity,computer,computers,laptops,mobiles,automation,chatbot,erp,crm,digital marketing,"
            "seo,ui,ux,tester,testing,devops,automate,online",
    "travel": "trips,traveller,travellers,tourist,tourists,tourism,visit,places,place,hotels,flight,flights,bus,cab,cabs,taxi,train,"
              "honeymoon,pilgrimage,temple,temples,hill station,hills,valley,waterfall,waterfalls,island,beaches,camping,trekking,"
              "safari,wildlife,resorts,itinerary,visa,passport,sightseeing,houseboat,cruise,tour guide,driver,drivers,araku,goa,"
              "kerala,ooty,manali,kashmir,tirupati,tirumala,srisailam,munnar,yatra,vacations,holidays,getaway,adventure,explore",
    "product": "shops,showroom,supermarket,mart,grocery,groceries,stock,brand,item,items,gift,gifts,customers,delivery,discounts,"
               "offers,bottle,furniture,electronics,appliances,toys,handmade,organic,salesman,cashier",
    "events": "weddings,marriage,marriages,engagement,reception,stage,decor,decorations,decorator,decorators,banquet,function hall,"
              "sangeet,haldi,birthday,birthdays,dj,anchor,venue,festivals,celebrations,exhibition,photographer,photography,planner",
    "jobs": "recruiter,recruiters,recruiting,openings,opening,freshers,fresher,staffing,placement,placements,consultancy,resumes,"
            "salary,work from home,walk in,walk-ins,interviews,candidates,candidate,employer,employers,hire,udyogam,udyogalu,cv",
}
_DROP = {"tech": {"it", "digital"}, "travel": {"package", "packages"}}    # too common to prove anything
OWN = {k: (set(v.split()) | _w(_EXTRA.get(k, ""))) - _DROP.get(k, set()) for k, v in CATEGORY_WORDS.items() if k != "nature"}

STRONG = {
    "real_estate": _w("real estate,realty,bhk,1bhk,2bhk,3bhk,4bhk,2 bhk,3 bhk,4 bhk,villa,villas,flats,apartment,apartments,open plots,"
                      "plots,rera,duplex,penthouse,gated community,sqft,house for sale,flat for sale,flat for rent,house for rent"),
    "food": _w("restaurant,restaurants,biryani,dosa,idli,pizza,burger,thali,menu,chef,recipe,cafe,bakery,dishes,catering,"
               "breakfast,lunch,dinner,food,tiffin,curry"),
    "education": _w("admissions,coaching,syllabus,school,college,institute,neet,jee,eamcet,tuition,students,exam,exams,"
                    "online course,python course,bootcamp"),
    "fashion": _w("saree,sarees,kurta,lehenga,boutique,jewellery,jewelry,salon,parlour,makeup,skincare,haircut,fashion,dresses"),
    "fitness": _w("gym,workout,yoga,zumba,fitness,weight loss,cardio,hospital,clinic,dentist,dental"),
    "tech": _w("web developer,web developers,software,software developer,app development,mobile app,website,saas,coding,programmer,"
               "programming,developer,developers,web design,cloud,cyber security,full stack,front end,back end,frontend,backend,"
               "data analyst,data scientist,devops"),
    "travel": _w("tour package,tour packages,holiday package,trip,tourism,resort,trekking,houseboat,honeymoon package,flight tickets,"
                 "weekend trip,sightseeing"),
    "events": _w("festival,festivals,sankranti,sankranthi,sankranthri,pongal festival,diwali,deepavali,dussehra,dasara,ugadi,holi,"
                 "christmas,ramzan,ramadan,eid,bakrid,vinayaka chavithi,ganesh chaturthi,bathukamma,bonalu,navratri,raksha bandhan,"
                 "rakhi,new year,panduga,wedding,marriage,engagement,reception,birthday,housewarming,gruhapravesam,concert,"
                 "celebration,celebrations,party,kite flying,invite,invitation,inviting,pelli"),
    "jobs": _w("hiring,vacancy,vacancies,recruitment,recruiting,freshers,fresher,job opening,job openings,walk in,walk-in,interview,"
               "interviews,we need staff,apply now,resume,resumes,job,jobs,udyogam"),
    "nature": _w("cheetah,tiger,lion,elephant,leopard,deer,wildlife,jungle,savanna,wild animals,snake"),
    "leisure": _w("cricket,ipl,football,movie,movies,cinema,film,hero,heroine,actor,actress,trailer,politics,election,elections,"
                  "minister,political party,video game,video games,pubg,horoscope,astrology,memes,meme,match score"),
    "personal": _w("our home,my home,our house,my house,our family,my family,my friends,our friends,my friend,my birthday,my wedding,"
                   "my son,my daughter,my wife,my husband,my brother,my sister,my mother,my father,maa intiki,maa inti,maa illu,"
                   "our native place,my village,our village,family function,family photo,family photos,my photo,my photos"),
}
# subjects that may be part of the user's own trade, so they never count against it
FRIENDS = {"travel": {"nature"}, "product": {"fashion"}, "events": {"personal"}, "real_estate": set(), "jobs": {"tech", "education"}}


def _count(words: set[str], t: str) -> int:
    hit = [w for w in words if f" {w} " in t]
    return sum(1 for w in hit if not any(w != o and f" {w} " in f" {o} " for o in hit))   # 'web developer' counts once


def judge(text: str, types: set[str], content_type: str = "auto") -> dict:
    """own = words about the user's business, other = {subject: words about something else}."""
    t = _norm(text)
    skip = set(types).union(*(FRIENDS.get(k, set()) for k in types)) if types else set()
    other = {k: _count(v, t) for k, v in STRONG.items() if k not in skip}
    if content_type in ("events", "jobs", "nature") and content_type in other:     # chosen on screen
        other[content_type] += 1
    for p in STRONG["personal"] if "personal" in other else ():        # "our home" is not a property for sale
        t = t.replace(f" {p} ", "  ")
    return {"own": sum(_count(OWN.get(k, set()), t) for k in types), "other": {k: n for k, n in other.items() if n}}


HINTS = {   # business type: (any post, an event or festival, hiring)
    "real_estate": ("New 3 BHK apartments with a park view and a gym. Visit this weekend.",
                    "Sankranti offer on our villa plots. Invite families for a site visit this weekend.",
                    "We are hiring a property sales executive for our villa project."),
    "food": ("Promote our new masala dosa and filter coffee breakfast combo.",
             "Sankranti special lunch at our restaurant with pulihora, ariselu and pongal.",
             "We are hiring a chef and two waiters for our restaurant."),
    "education": ("Announce our 3 month Python course for beginners. Starts next month.",
                  "Invite parents and students to our school's annual day.",
                  "We are hiring a maths teacher for our school."),
    "fashion": ("Festive collection of cotton sarees in rich pastel colours.",
                "Sankranti offer on our new silk saree collection.",
                "We are hiring a tailor and a stylist for our boutique."),
    "fitness": ("5 simple morning stretches for people who sit at a desk all day.",
                "Invite everyone to a free yoga morning at our gym.",
                "We are hiring a fitness trainer for our gym."),
    "tech": ("Explain how our new mobile app helps small shops track daily sales.",
             "Invite developers to our free workshop about AI apps.",
             "We are hiring a junior web developer in Hyderabad. Freshers welcome."),
    "travel": ("Promote a weekend trip to Araku Valley. Show the hills, coffee and sunrise.",
               "Sankranti holiday tour package to Kerala for families.",
               "We are hiring a tour guide and a driver for our travel company."),
    "product": ("Launch post for our steel water bottle. Highlight 24 hour cold and a leak-proof lid.",
                "Sankranti sale at our shop with offers on all products.",
                "We are hiring a salesperson for our shop."),
    "events": ("Show our wedding stage decoration with flowers and lights.",
               "Invite everyone to our Sankranti celebration with kite flying and sweets.",
               "We are hiring an event planner and decorators for the wedding season."),
    "jobs": ("Tell job seekers how to prepare for their first interview.",
             "Invite job seekers to our career fair this Saturday.",
             "We are hiring a junior web developer in Hyderabad. Freshers welcome."),
}


def hint_for(types: list[str], content_type: str, default: str) -> str:
    """The example text for one content type, written for the user's own business."""
    h = next((HINTS[t] for t in types if t in HINTS), None)
    if not h:
        return default
    if content_type in ("events", "jobs"):
        return h[1] if content_type == "events" else h[2]
    return h[0] if content_type in ("auto", "realistic", "illustration") else default
