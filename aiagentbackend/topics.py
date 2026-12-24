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
_NEW = {       # business type: (words that belong to it, clear words, types it is close to, example texts)
    "healthcare": ("hospital,clinic,doctor,doctors,nurse,nurses,patient,patients,treatment,surgery,check-up,checkup,health,health camp,dental,dentist,"
                   "teeth,eye,eyes,heart,sugar,diabetes,bp,blood test,scan,xray,lab,pharmacy,medicine,medicines,vaccine,vaccination,physiotherapy,"
                   "ayurveda,homeopathy,ambulance,pregnancy,vaidyam,aasupatri",
                   "hospital,clinic,dentist,dental,surgery,health camp,eye camp,pharmacy,vaccination,physiotherapy,doctor,diagnostic", {"fitness"},
                   ("Free eye check-up camp at our clinic this Sunday.", "World Health Day message from our hospital for all families.",
                    "We are hiring two staff nurses for our hospital.")),
    "beauty": ("beauty,salon,parlour,parlor,spa,makeup,make-up,hair,haircut,hairstyle,hair colour,skin,skincare,facial,massage,nails,manicure,pedicure,"
               "mehndi,bridal,threading,waxing,cosmetics,beautician,stylist,glow,keratin,smoothening",
               "salon,parlour,makeup,skincare,haircut,facial,manicure,pedicure,beautician,hair spa", {"fashion"},
               ("Bridal make-up and hair package at our salon for the wedding season.", "Sankranti glow package at our salon with facial and hair spa.",
                "We are hiring a beautician and a hair stylist for our salon.")),
    "jewellery": ("jewellery,jewelry,gold,silver,diamond,diamonds,necklace,earrings,bangles,ring,rings,chain,chains,pendant,temple jewellery,bridal set,"
                  "gemstone,ornaments,anklets,carat,hallmark,nagalu,bangaram", "jewellery,jewelry,necklace,gold ornaments,diamond ring,bangles,earrings",
                  {"fashion", "product"}, ("New temple jewellery collection for brides.", "Akshaya Tritiya offer on gold chains at our jewellery shop.",
                                           "We are hiring a sales executive for our jewellery showroom.")),
    "automotive": ("car,cars,bike,bikes,scooter,scooters,vehicle,vehicles,garage,mechanic,mechanics,service centre,service center,car wash,tyre,tyres,"
                   "engine,engine oil,battery,brake,brakes,mileage,driving,driving school,showroom,ev,electric bike,electric car,test drive,spare parts,auto,truck,tractor",
                   "car wash,garage,mechanic,tyres,engine oil,driving school,test drive,bike service,car service,used cars,spare parts", {"product"},
                   ("Free check-up for all bikes at our service centre this week.", "Dasara vehicle pooja at our showroom with special offers.",
                    "We are hiring two bike mechanics for our garage.")),
    "finance": ("finance,loan,loans,home loan,personal loan,gold loan,insurance,policy,premium,health insurance,life insurance,saving,savings,invest,"
                "investment,mutual fund,mutual funds,sip,tax,taxes,gst,income tax,itr,accountant,accounting,audit,bank,banking,credit card,chit fund,stock,stocks,money",
                "insurance,mutual fund,mutual funds,income tax,gst,personal loan,gold loan,chit fund,itr,credit card,accountant", {"real_estate"},
                ("Explain in simple words why a family needs health insurance.", "New Year message: start a small saving for your family.",
                 "We are hiring an accountant who knows GST filing.")),
    "home_decor": ("interior,interiors,interior design,interior designer,furniture,sofa,wardrobe,modular kitchen,curtain,curtains,wallpaper,lighting,lights,"
                   "paint,flooring,tiles,false ceiling,living room,bedroom,kitchen,decor,home decor,cushions,carpet,balcony,wood,plywood",
                   "interior design,interior designer,modular kitchen,home decor,furniture,false ceiling,wallpaper,curtains,wardrobe", {"real_estate", "product"},
                   ("We turn a small living room into a bright and cosy space.", "Diwali home makeover offer on lights and curtains.",
                    "We are hiring an interior designer for our studio.")),
    "home_services": ("repair,repairs,plumber,plumbing,electrician,electrical,cleaning,deep cleaning,ac service,ac repair,washing machine,fridge,geyser,"
                      "pest control,painter,painting,carpenter,laundry,dry cleaning,packers,movers,shifting,water tank,home service,technician,leak,service,doorstep",
                      "plumber,electrician,deep cleaning,ac service,ac repair,pest control,packers and movers,laundry,carpenter,home cleaning", {"product", "real_estate"},
                      ("AC service at your home before the summer starts.", "Deep cleaning package for your home before Diwali.",
                       "We are hiring an electrician and an AC technician.")),
    "agriculture": ("farm,farms,farmer,farmers,farming,agriculture,crop,crops,seeds,fertilizer,fertilizers,harvest,tractor,irrigation,drip,paddy,cotton,mango,"
                    "mangoes,vegetables,organic,dairy,milk,cow,cows,buffalo,poultry,greenhouse,nursery,plants,soil,rythu,raitu,vyavasayam,panta",
                    "farmers,agriculture,fertilizer,paddy,irrigation,harvest,poultry,rythu,vyavasayam,drip irrigation", {"food", "nature", "product"},
                    ("Our organic vegetables come straight from the farm to your home.", "Sankranti harvest festival wishes to all farmers from our farm.",
                     "We are hiring workers for the mango harvest at our farm.")),
    "manufacturing": ("factory,manufacturing,manufacturer,production,machine,machines,machinery,steel,pipes,plastic,packaging,textile,industrial,industry,"
                      "quality check,assembly,cnc,welding,fabrication,raw material,plant,export,wholesale,dealer,dealers,bulk order",
                      "factory,manufacturer,machinery,cnc,fabrication,industrial,bulk order,production line", {"product", "tech"},
                      ("Show how our steel pipes are made and checked.", "Ayudha Pooja celebration at our factory.", "We are hiring machine operators for our factory.")),
    "devotional": ("temple,temples,pooja,puja,aarti,abhishekam,homam,bhajan,bhajans,devotees,devotional,god,goddess,church,mass,prayer,prayers,mosque,"
                   "ramadan,spiritual,meditation,ashram,satsang,darshan,prasadam,annadanam,gudi,devalayam,bhakti,seva,festival,festivals",
                   "aarti,abhishekam,homam,bhajan,devotees,satsang,prasadam,annadanam,darshan", {"events", "travel"},
                   ("Share a peaceful morning thought with a view of our temple.", "Invite devotees to the evening aarti at our temple on Friday.",
                    "We need volunteers and a cook for the annadanam at our temple.")),
    "sports": ("sport,sports,cricket,football,badminton,tennis,kabaddi,volleyball,basketball,swimming,athletics,coach,coaching,academy,tournament,match,team,"
               "player,players,training,ground,stadium,bat,ball,summer camp,skating,chess,karate,practice,trophy",
               "cricket academy,tournament,badminton,football,kabaddi,swimming,karate,skating", {"fitness", "leisure", "education"},
               ("Admissions open for our cricket academy summer camp.", "Invite teams to our Sunday badminton tournament.", "We are hiring a football coach for our academy.")),
    "entertainment": ("music,dance,dancer,dancers,singer,singers,song,songs,band,dj,show,shows,stage,concert,drama,theatre,film,movie,short film,studio,recording,"
                      "guitar,piano,keyboard,classical dance,kuchipudi,bharatanatyam,comedy show,artist,artists,audition,performance,entertainment",
                      "dance class,music class,concert,singer,short film,kuchipudi,bharatanatyam,audition,recording studio", {"events", "leisure", "education"},
                      ("New batch of our keyboard and singing classes.", "Dance show by our academy students this Saturday evening.",
                       "Audition for singers and dancers for our stage show.")),
    "kids": ("kids,kid,children,child,baby,babies,play school,playschool,preschool,kindergarten,day care,daycare,toys,toy,nursery,story,stories,drawing,"
             "crayons,rhymes,summer camp,activity,activities,parents,mothers,little ones,pillalu",
             "play school,playschool,preschool,kindergarten,day care,daycare,toys,rhymes", {"education", "product"},
             ("Admissions open at our play school. Show learning through play.", "Children's Day fun fair at our play school.",
              "We are hiring a caring teacher for our play school.")),
    "pets": ("pet,pets,dog,dogs,puppy,puppies,cat,cats,kitten,kittens,bird,birds,fish,aquarium,grooming,pet food,vet,veterinary,kennel,leash,adoption,rabbit",
             "pet shop,puppies,puppy,pet food,veterinary,pet grooming,aquarium,kennel", {"nature", "product"},
             ("Grooming day for dogs at our pet shop.", "Pet adoption day at our shop this Sunday.", "We are hiring a pet groomer for our shop.")),
    "ngo": ("ngo,charity,volunteer,volunteers,donate,donation,donations,awareness,plantation,tree,trees,blood donation,orphanage,old age home,help,support,"
            "community,social,cause,clean,cleanliness,welfare,rights,women,education,environment,campaign,drive,foundation,trust",
            "ngo,charity,volunteers,donation,blood donation,orphanage,old age home,tree planting", {"events", "education", "healthcare", "nature"},
            ("Ask people to join our tree planting drive on Sunday.", "Invite everyone to our blood donation camp.", "We are looking for volunteers and a field worker for our trust.")),
    "hotel": ("hotel,hotels,room,rooms,homestay,home stay,resort,resorts,lodge,guest house,stay,staycation,check-in,check in,checkout,booking,bookings,suite,view,pool,breakfast,weekend,guests,guest,reception",
              "homestay,resort,guest house,hotel room,hotel rooms,staycation,lodge", {"travel", "food", "cafe_bakery", "events", "wedding", "nature", "real_estate"},
              ("Weekend at our homestay with coffee and a view of the hills.", "Christmas dinner and stay offer at our resort.", "We are hiring a front office manager for our hotel.")),
    "cafe_bakery": ("cafe,café,coffee,tea,bakery,baker,cake,cakes,pastry,pastries,bread,cookies,puffs,sweets,sweet,mithai,laddu,ice cream,chocolate,dessert,desserts,croissant,plum cake,eggless,oven,menu,snacks",
                    "bakery,birthday cake,plum cake,pastries,cookies,sweet shop,cafe,mithai", {"food", "street_food", "events", "hotel", "wedding"},
                    ("Fresh bread and cookies from our bakery every morning.", "Order your Christmas plum cake at our bakery.", "We are hiring a baker and a cashier for our bakery.")),
    "street_food": ("street food,dhaba,food truck,stall,tiffin,tiffins,chaat,pani puri,vada pav,bajji,samosa,naan,tandoor,kebab,biryani,dosa,noodles,momos,egg,roll,rolls,chai,menu,taste,spicy,food,snacks,parotta",
                    "street food,dhaba,food truck,pani puri,vada pav,chaat,momos", {"food", "cafe_bakery", "events"},
                    ("Butter naan straight from the tandoor at our dhaba.", "New Year night special menu at our dhaba.", "We are hiring a tandoor cook for our dhaba.")),
    "wedding": ("wedding,weddings,marriage,marriages,bride,groom,bridal,mandap,stage,decoration,decorations,flowers,mehndi,sangeet,haldi,reception,engagement,invitation,invitations,catering,guests,planner,muhurtham,pelli,garland,baraat",
                "wedding planner,wedding planning,mandap,sangeet,haldi,baraat,bride,groom,muhurtham", {"events", "fashion", "jewellery", "beauty", "photography", "food", "personal", "hotel", "devotional", "entertainment", "cafe_bakery"},
                ("We plan your wedding from the mandap to the last guest.", "Special packages for weddings in the Magha month.", "We are hiring a wedding coordinator and decorators.")),
    "photography": ("photo,photos,photography,photographer,photographers,video,videos,videography,camera,shoot,shoots,photoshoot,pre-wedding,prewedding,album,albums,studio,portrait,portraits,drone,editing,passport photo,candid,lens,newborn",
                    "photographer,photography,videography,photoshoot,pre-wedding shoot,drone shoot,photo studio", {"events", "wedding", "personal", "entertainment", "fashion", "product", "leisure", "travel"},
                    ("Pre-wedding shoots by our studio at sunrise.", "Family photo day at our studio for the New Year.", "We are hiring a photographer and a video editor.")),
    "exam_coaching": ("exam,exams,neet,jee,upsc,ssc,eamcet,gate,ielts,group 1,group 2,bank exam,coaching,batch,batches,mock test,mock tests,syllabus,rank,ranks,study,students,student,test,tests,marks,faculty,admission,admissions,classes,institute,preparation",
                      "neet,jee,upsc,ssc,eamcet,ielts,mock test,coaching centre,long term batch,exam preparation", {"education", "kids", "jobs"},
                      ("NEET long term batch starts next month at our centre.", "Free exam day guidance session for students and parents.", "We are hiring a physics faculty for our coaching centre.")),
    "grocery": ("grocery,groceries,supermarket,kirana,vegetables,vegetable,fruits,fruit,rice,dal,oil,milk,eggs,spices,atta,fresh,home delivery,store,mart,provision,provisions,basket,snacks,soap,offers,delivery",
                "supermarket,grocery,groceries,kirana,vegetables,provisions", {"food", "product", "agriculture", "home_services", "cafe_bakery"},
                ("Fresh vegetables every morning at our supermarket.", "Sankranti grocery combo with rice, jaggery and sesame.", "We are hiring billing staff for our supermarket.")),
    "electronics": ("mobile,mobiles,phone,phones,smartphone,laptop,laptops,tv,television,fridge,ac,washing machine,headphones,earbuds,charger,camera,electronics,gadget,gadgets,exchange,emi,warranty,repair,accessories,computer,tablet,speaker",
                    "smartphone,smartphones,earbuds,electronics,phone exchange,mobile shop,television", {"product", "tech", "home_services", "gaming"},
                    ("New phones arrived at our shop. Exchange your old one.", "New Year offer on televisions and washing machines.", "We are hiring a sales executive for our mobile shop.")),
    "handmade": ("handmade,craft,crafts,handicraft,handicrafts,clay,pottery,wood,wooden,weaving,handloom,loom,thread,embroidery,crochet,candle,candles,painting,paintings,art,artist,artisan,artisans,toys,basket,baskets,gift,gifts,lamp,lamps,kondapalli",
                 "handmade,handicrafts,pottery,handloom,artisans,embroidery,crochet", {"product", "fashion", "home_decor", "jewellery", "kids", "events", "devotional", "entertainment"},
                 ("Clay lamps made by hand in our village.", "Handmade gift boxes for the New Year.", "We are looking for two weavers for our workshop.")),
    "gardening": ("plant,plants,garden,gardening,nursery,pot,pots,soil,seeds,flowers,flower,rose,terrace,balcony,compost,water,leaves,tree,trees,lawn,landscaping,indoor plants,bonsai,fertilizer,saplings,sapling",
                  "gardening,indoor plants,terrace garden,plant nursery,bonsai,landscaping,saplings", {"agriculture", "home_decor", "nature", "environment", "ngo", "product"},
                  ("Grow tomatoes on a small balcony in 4 steps.", "Free saplings for every visitor on New Year's Day.", "We are hiring a gardener for our nursery.")),
    "law_tax": ("law,lawyer,lawyers,advocate,legal,court,case,agreement,agreements,registration,will,property papers,documents,document,notary,tax,taxes,gst,itr,income tax,audit,company registration,trademark,consultant,consulting,license,licence,compliance,rights,ca",
                "lawyer,advocate,legal advice,gst,income tax,itr,company registration,trademark,notary", {"finance", "real_estate", "jobs"},
                ("Three papers to check before you buy a flat.", "Last date reminder for the income tax return.", "We are hiring a junior accountant for our office.")),
    "logistics": ("transport,courier,cargo,parcel,parcels,delivery,truck,trucks,lorry,packers,movers,shifting,warehouse,shipping,shipment,freight,loading,driver,drivers,vehicle,vehicles,road,house shifting,pickup,logistics,container,tempo",
                  "packers and movers,courier,cargo,logistics,freight,house shifting,warehouse", {"home_services", "automotive", "product", "travel", "manufacturing"},
                  ("We move your house from one city to another with care.", "Festival parcels: send sweets to your family in time.", "We are hiring truck drivers and a loading team.")),
    "printing": ("print,printing,printer,banner,banners,flex,poster,posters,card,cards,visiting card,visiting cards,wedding cards,brochure,brochures,design,designer,logo,logos,signboard,sign board,advertising,advertisement,branding,stickers,sticker,t-shirt printing,mug,mugs,packaging",
                 "flex banner,flex printing,visiting cards,wedding cards,brochure printing,signboard,t-shirt printing", {"product", "events", "wedding", "tech", "manufacturing"},
                 ("Visiting cards and banners printed at our press.", "New Year calendars and diaries with your shop name.", "We are hiring a graphic designer for our printing press.")),
    "gaming": ("game,games,gaming,gamer,gamers,e-sports,esports,tournament,console,playstation,vr,controller,arcade,bowling,snooker,pool,team,players,player,level,play,fun zone,game zone,friends,challenge",
               "gaming,gaming zone,game zone,esports,e-sports,playstation,arcade", {"leisure", "sports", "entertainment", "kids", "tech", "electronics", "events"},
               ("Bring your friends to our gaming zone this weekend.", "New Year gaming night with a tournament.", "We are hiring a floor manager for our gaming zone.")),
    "environment": ("solar,solar panel,solar panels,water,rain water,rainwater,purifier,recycling,recycle,waste,plastic,compost,energy,electricity bill,clean energy,rooftop,environment,pollution,tree,trees,green,nature,borewell,filter,ro,battery,inverter",
                    "solar panel,solar panels,rainwater harvesting,water purifier,recycling,waste management,rooftop solar", {"ngo", "nature", "home_services", "agriculture", "gardening", "product", "manufacturing", "real_estate"},
                    ("Solar panels on your roof: how they help your family.", "Earth Day drive with our team at the lake.", "We are hiring a solar installation technician.")),
}
OWN = {k: (set(v.split()) | _w(_EXTRA.get(k, ""))) - _DROP.get(k, set()) for k, v in CATEGORY_WORDS.items() if k != "nature"}
OWN.update({k: _w(v[0]) for k, v in _NEW.items()})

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
FRIENDS = {"travel": {"nature"}, "product": {"fashion"}, "events": {"personal"}, "real_estate": {"home_decor", "home_services"}, "jobs": {"tech", "education"},
           "fashion": {"beauty", "jewellery"}, "fitness": {"healthcare", "sports", "beauty"}, "education": {"kids", "sports", "entertainment"}, "food": {"agriculture"},
           "tech": {"manufacturing"}, **{k: v[2] for k, v in _NEW.items()}}
FRIENDS["product"] |= {"jewellery", "home_decor", "kids", "pets", "automotive", "beauty", "agriculture", "manufacturing"}
FRIENDS["events"] |= {"devotional", "entertainment"}
FRIENDS["travel"] |= {"devotional", "automotive"}
for _k, _v in _NEW.items():                  # who is close to me is close from the other side too
    for _o in _v[2]:
        FRIENDS.setdefault(_o, set()).add(_k)
STRONG.update({k: _w(v[1]) for k, v in _NEW.items()})


def related(types: set[str]) -> set[str]:
    """Content types that a business of these types may also choose, for example Salon for a fashion business."""
    return set(types).union(*(FRIENDS.get(k, set()) for k in types)) if types else set()


def guess(text: str) -> str:
    """The content type that the words of a request point to, "" when they say nothing clear."""
    t = _norm(text)
    points = {k: 3 * _count(STRONG.get(k, set()), t) + _count(OWN.get(k, set()), t) for k in {*OWN, "nature"}}
    if points.get("jobs", 0) < 3:                   # "work" and "career" alone are not a job advert
        points["jobs"] = 0
    points["product"] = points.get("product", 0) * 0.5     # shop words are in most requests, so a clearer subject wins
    points["fashion"] = points.get("fashion", 0) * 0.9     # it also knows the words of beauty and jewellery, which are closer when both fit
    best = max(points, key=lambda k: (points[k], k))
    return best if points[best] >= 1 else ""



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


HINTS.update({k: v[3] for k, v in _NEW.items()})


def hint_for(types: list[str], content_type: str, default: str) -> str:
    """The example text for one content type, written for the user's own business."""
    h = next((HINTS[t] for t in types if t in HINTS), None)
    if not h:
        return default
    if content_type in ("events", "jobs"):
        return h[1] if content_type == "events" else h[2]
    return h[0] if content_type in ("auto", "realistic", "illustration") else default
