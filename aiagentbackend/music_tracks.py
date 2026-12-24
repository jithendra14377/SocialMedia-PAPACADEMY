"""The music library: every track in audio/music with its name, the words that point to it and the content types it suits.

  file name | name on screen | words | content types

To add a track: put the mp3 into audio/music, copy one line, change it, restart the backend.
Where the tracks come from is written in audio/README.txt.
"""

_ROWS = """
upbeat-corporate | Upbeat corporate | upbeat corporate business motivational optimistic inspiring company office success hiring job jobs career professional marketing launch offer property estate apartment | real_estate education product jobs finance manufacturing home_services offers news
calm-guitar | Calm guitar | calm acoustic guitar soft gentle warm family home nature morning village organic countryside | nature healthcare home_decor agriculture realistic pets
festive-indian | Festive Indian | festive festival indian traditional sitar shehnai tabla dhol wedding celebration diwali deepavali sankranti sankranthi ugadi dasara dussehra holi navratri ethnic bollywood classical telugu saree | events offers devotional fashion jewellery food
peaceful-flute | Peaceful flute | peaceful flute devotional temple spiritual meditation prayer yoga bhakti serene healing wellness spa bansuri ambient clinic hospital | devotional healthcare beauty fitness nature
cinematic | Cinematic | cinematic epic dramatic orchestral powerful trailer tense intense hunt hunting chase wildlife safari adventure heroic grand | nature motivation sports realistic news automotive
happy-playful | Happy and playful | happy playful fun kids children cheerful cute funny ukulele whistle school birthday cartoon toys bright | kids illustration comedy pets product
soft-piano | Soft piano | piano emotional romantic elegant luxury love sad tender graceful beautiful jewellery villa premium bridal touching | jewellery beauty real_estate events ngo realistic
energetic | Energetic | energetic energy electronic dance edm gym workout fitness sports party fast rock beat pumping club hype | fitness sports automotive entertainment
chill-lofi | Chill lo-fi | chill lofi hop relaxed mellow cool stylish fashion lifestyle urban smooth trendy beauty salon groovy study | fashion beauty realistic tech tutorial education
cafe-jazz | Cafe jazz | jazz cafe coffee restaurant food dining bakery kitchen cooking tea breakfast lunch dinner swing bistro dish recipe | food home_decor
tropical-travel | Tropical travel | tropical travel summer beach holiday vacation trip tour island resort sunny hills marimba reggae ocean | travel food offers
modern-tech | Modern tech | modern technology tech digital innovation futuristic software app startup minimal synth coding course python ai data science electronics gadget | tech education manufacturing news finance
kuthu-street-beat | Kuthu street beat | kuthu mass teenmaar dappu drums telugu tamil dance | events entertainment offers sports comedy
kuthu-brass-party | Kuthu brass party | kuthu brass mass party drums | events entertainment offers automotive
bhangra-dhol | Bhangra dhol | bhangra dhol punjabi dance | events entertainment fitness offers
shehnai-wedding | Shehnai wedding | shehnai wedding marriage pelli | events jewellery fashion
mangala-nadaswaram | Mangala nadaswaram | nadaswaram temple wedding auspicious mangala | devotional events jewellery
sitar-morning | Sitar morning | sitar morning indian calm | food home_decor jewellery fashion travel
santoor-breeze | Santoor breeze | santoor kashmir calm indian | travel beauty nature home_decor
veena-classical | Veena classical | veena carnatic classical indian | devotional jewellery entertainment education
bansuri-romance | Bansuri romance | bansuri flute romantic indian | events jewellery fashion nature
temple-bells | Temple bells | temple bells prayer devotional | devotional
harmonium-bhajan | Harmonium bhajan | harmonium bhajan prayer devotional | devotional ngo
navratri-garba | Navratri garba | garba navratri dandiya dance | events entertainment devotional fashion
village-folk | Village folk | village folk flute janapada | agriculture food travel events
harvest-festival | Harvest festival | harvest sankranti pongal onam festival | agriculture events food offers devotional
bright-advert | Bright promotion | promotion advert bright launch | offers product education home_services jobs
confident-business | Confident business | business confident company | jobs finance real_estate manufacturing news
soft-trust | Soft and trusting | trust soft care family | healthcare finance ngo real_estate
clean-clinic | Clean and fresh | clean fresh light care | healthcare beauty home_services product
kids-xylophone | Kids xylophone | kids xylophone toys happy | kids education illustration pets
kids-recorder | Play school | play school kids rhymes | kids education illustration
gold-luxury | Gold and luxury | gold luxury premium elegant | jewellery real_estate fashion beauty home_decor
runway-house | Runway house | runway house fashion club | fashion beauty fitness automotive
trap-street | Street trap | trap street urban hard | fashion automotive sports fitness
stadium-march | Stadium march | stadium march sport team | sports education motivation news
farm-morning | Farm morning | farm morning acoustic fresh | agriculture food nature pets
reggae-sun | Reggae sun | reggae sun summer | travel food realistic
news-pulse | News pulse | news pulse headline announcement | news finance tech manufacturing
courage-strings | Courage | courage strings hope strong | motivation ngo sports realistic
garage-rock | Garage rock | rock guitar garage | automotive sports entertainment
engine-drive | Engine drive | engine drive rock fast | automotive manufacturing fitness
quiet-hope | Quiet hope | quiet hope piano violin | ngo healthcare realistic motivation devotional
craft-guitar | Handmade | handmade craft guitar home | home_decor home_services product tutorial agriculture
code-flow | Code flow | code flow programming focus | tech education tutorial finance
lofi-evening | Lo-fi evening | lofi evening relax study | realistic fashion home_decor tutorial
3-am-west-end | Late night jazz | jazz night smooth lounge | food entertainment realistic fashion
a-good-bass-for-gambling | Cool bass groove | bass groove cool swagger | automotive fashion entertainment
adding-the-sun | Warm morning | warm morning sunny hopeful | agriculture healthcare home_decor ngo tutorial
adventure | Big adventure | adventure epic journey | travel sports nature motivation
advertime | Bright advert | advert bright happy commercial | offers product home_services food education
ambient-bongos | Soft bongos | bongos percussion jungle | nature travel devotional
apex | Fast and powerful | powerful fast drive | automotive sports fitness
aquarium | Under water | water calm magical fish | pets nature kids
arpent | Pulsing synth | synth pulse modern | tech manufacturing automotive news
backbeat | Easy backbeat | drums easy light | tutorial tech home_services education
barnville | Country walk | country banjo farm village | agriculture pets comedy
be-chillin | Chill groove | chill groove relaxed | fashion beauty tutorial realistic home_decor
be-jammin | Friendly jam | friendly happy groove | food home_services pets offers
beat-one | Steady beat | beat modern steady | fitness tech fashion sports
beat-thee | Modern beat | beat modern hip hop | fashion automotive education entertainment
bleu | French evening | french romantic soft | food beauty jewellery travel
blippy-trance | Digital trance | trance electronic digital | tech fitness education entertainment
bollywood-groove | Bollywood groove | bollywood indian dance party | events entertainment offers fashion
breaking-bollywood | Bollywood beat | bollywood indian beat dance | events entertainment fitness fashion
busybody | Busy day | busy playful quick | home_services comedy tutorial manufacturing
celebration | Celebration | celebration party happy | events offers sports entertainment
champ-de-tournesol | Sunflower field | sunny guitar soft field | agriculture nature travel home_decor
circuit | Circuit | electronic drive energy | tech automotive fitness manufacturing
city-run | City run | run city energy sport | fitness sports automotive news
city-sunshine | City sunshine | sunny city happy | real_estate travel fashion offers jobs
compy-jazz | Light jazz | jazz light piano | food home_decor tutorial finance
cornfield-chase | Fiddle chase | fiddle country fast | agriculture comedy pets
coy-koi | Asian garden | asian garden calm plucked | beauty nature pets
dancing-at-the-inn | Folk dance | folk dance medieval lively | events entertainment
deck-the-halls | Deck the halls | christmas xmas festival winter | events offers devotional kids
downtown-boogie | Downtown boogie | boogie funk city | automotive entertainment offers
driving-concern | News drive | news serious drive | news finance manufacturing
elevate-inspirate | Rising inspiration | inspiring rising uplifting | motivation education real_estate jobs ngo
emotional-blockbuster-2 | Emotional film | emotional film strings | motivation ngo realistic
energizing | Light energy | energy light positive | healthcare education fitness tutorial
epic-blockbuster-2 | Epic film | epic film trailer | sports motivation real_estate realistic
fanfare-x | Fanfare | fanfare trumpet award opening | news events sports jobs
fancy-family | Happy family | family happy light | kids healthcare finance real_estate home_decor
favorite | Favourite song | warm pop soft | education fashion beauty product
fireworks | Fireworks | fireworks festival celebration diwali | events offers motivation
flutey-jazz | Flute jazz | flute jazz smooth | food beauty home_decor
foam-rubber | Bouncy | bouncy funny light | kids comedy pets illustration
forest-frolic-loop | Forest play | forest playful fairy | kids nature illustration pets
from-page-to-practice | Learning by doing | learning study growth course | education tutorial tech jobs
funkeriffic | Funk party | funk party groove | entertainment offers automotive food
funky-energy-loop | Funky energy | funk energy | fitness offers product entertainment
funshine | Sunny fun | sunny fun happy | kids travel offers food illustration
going-bananas | Going bananas | funny crazy fast | comedy kids illustration
gotta-keep-on-movin | Keep moving | moving energy positive | fitness jobs home_services sports
groovin | Groovin | groove cool guitar | automotive fashion food product
happy-whistling-ukulele | Whistling ukulele | happy ukulele whistle | kids pets food product tutorial agriculture
heroic-adventure | Heroic | heroic brave orchestral | sports motivation illustration
hillbilly-swing | Country swing | country swing funny | comedy agriculture entertainment
hippety-hop | Hippety hop | playful hip hop bouncy | kids comedy illustration pets
hold-me-love-me | Love song | love romantic warm | events jewellery beauty
holiday-weasel | Sneaky fun | sneaky funny holiday | comedy illustration
honor-bound | Honour | honour brave strong | motivation sports jobs
hopeful | Hopeful | hopeful positive warm | ngo education healthcare finance motivation jobs
improved-ice-cream-truck | Ice cream truck | ice cream music box sweet | kids comedy food
infinite-wonder | Wonder | wonder dreamy space | education nature tech realistic
inspiration | Inspiration | inspiration corporate piano | education motivation real_estate finance jobs
inventing-flight | Inventing flight | discovery invention orchestral | education manufacturing motivation tech
jethro-on-the-run | Banjo run | banjo country chase | comedy agriculture
journey-of-hope | Journey of hope | hope journey emotional | ngo healthcare motivation travel devotional
jungle-mission | Jungle mission | jungle drums safari | nature travel sports
kalimba-relaxation-music | Kalimba calm | kalimba calm relax meditation | beauty healthcare devotional nature
kings-trailer | Royal trailer | royal trailer grand | real_estate jewellery events
le-baguette | Paris cafe | paris cafe accordion | food travel comedy
limit-70 | Easy road | road easy drive | automotive travel
llama-in-pajama | Llama in pyjamas | funny kids silly | kids comedy pets illustration
lovely-piano-song | Lovely piano | piano lovely gentle | jewellery healthcare events ngo home_decor
lucky-break | Lucky break | happy pop rock | product offers jobs automotive
magic-in-the-garden | Garden magic | magic garden soft | kids home_decor nature illustration
managing-mischief | Mischief | mischief sneaky funny | comedy illustration kids
maple-leaf-rag | Ragtime piano | ragtime piano old funny | comedy food entertainment
martini-sunset | Sunset lounge | lounge sunset elegant | fashion food jewellery beauty travel
meditating-beat | Meditation beat | meditation yoga calm | fitness devotional beauty healthcare
motions | Smooth motion | smooth motion electronic | tech manufacturing product real_estate
my-giant-bunny-friend | Giant bunny | cute funny bunny | kids pets illustration
nostalgic-piano | Nostalgic piano | piano memory emotional | realistic ngo motivation
one-step-closer | One step closer | progress rising modern | motivation finance jobs education manufacturing
overture | Grand overture | grand orchestral opening | real_estate events news jewellery
painting-room | Painting room | calm art piano | home_decor realistic tutorial
pickled-pink | Pickled pink | cheerful retro | food product offers beauty
pina-colada | Beach lounge | beach lounge summer | travel food realistic
pond | Quiet pond | quiet water calm | nature pets agriculture
pump-up-your-graduation | Graduation day | graduation school college march | education events
relaxing-ballad | Relaxing ballad | relaxing guitar calm | healthcare finance realistic beauty
river-meditation | River meditation | river meditation spiritual | devotional nature fitness healthcare
romantic-inspiration | Romantic | romantic love wedding | events jewellery fashion
royal-coupling | Royal wedding | royal wedding elegant | events jewellery real_estate
rush | Rush | rush fast electronic | sports automotive news fitness
sciencenet-theme | Science | science technology discovery | education tech healthcare news
screen-saver | Calm screen | calm electronic soft | tech tutorial finance
shenzhen-nightlife | Night city | night city electronic asian | tech fashion entertainment
shining-stars | Shining stars | stars soft night baby | kids jewellery illustration
silly-boy | Silly boy | silly funny playful | comedy kids illustration
slice-of-life | Slice of life | everyday warm life | real_estate realistic home_services product
spring-chicken | Spring chicken | chicken funny farm | comedy agriculture pets kids
stereotype-news | News desk | news breaking headline | news finance
still-pickin | Banjo picking | banjo country happy | agriculture home_services food
strength-of-the-titans | Strength | strength epic hard | fitness sports motivation manufacturing
study-and-relax | Study and relax | study relax lofi | education tutorial realistic tech
sunday-dub | Sunday dub | dub reggae slow | travel fashion food
sunny-rasta | Sunny reggae | reggae sunny beach | travel food offers
take-the-ride | Take the ride | ride road rock | automotive travel sports
the-celebrated-minuet | Classic minuet | classical elegant old | jewellery events education
the-entertainer | The entertainer | ragtime piano funny classic | entertainment comedy food
the-lagoon | The lagoon | lagoon island calm | travel beauty nature
the-story | The story | story emotional rising | ngo realistic motivation illustration
travelers-notebook | Traveller's notebook | travel acoustic journey | travel realistic agriculture
ukulele-song | Ukulele song | ukulele happy simple | kids product tutorial pets home_services
village-tarantella | Village tarantella | village dance italian | food events entertainment
vintage-party | Vintage party | vintage party swing | events entertainment food
wakka-wakka | Wakka wakka | funky silly arcade | comedy illustration offers
we-wish-you-a-merry-christmas | Merry christmas | christmas xmas festival | events offers devotional kids
winter | Winter | winter calm piano | realistic nature
wisdom-in-the-sun | Wisdom | wisdom calm slow | devotional healthcare finance
film-mass-entry | Film: mass hero entry | film mass hero entry power brass drums telugu tamil | automotive sports fitness entertainment gaming
film-hero-walk | Film: slow motion walk | film hero slow motion walk rock style | automotive fashion fitness sports
film-village-hero | Film: village hero | film village hero flute drums | agriculture street_food sports events
film-love-first-look | Film: first look of love | film love romantic first look flute | wedding jewellery fashion photography
film-rain-romance | Film: rain and romance | film rain love piano soft | wedding cafe_bakery hotel photography
film-mother-song | Film: mother and home | film mother family emotional flute | food customer_story healthcare handmade
film-farewell | Film: farewell | film sad farewell piano violin | short_story ngo realistic
film-final-fight | Film: the final fight | film fight fast climax brass | sports gaming fitness automotive
film-suspense | Film: suspense | film suspense mystery thriller tense | short_story science history nature
film-comedy-scene | Film: comedy scene | film comedy funny playful | comedy home_services pets kids
film-family-celebration | Film: family celebration | film family celebration indian happy | events food wedding offers
film-title-grand | Film: grand titles | film title grand opening orchestral | real_estate news history education
film-winning-moment | Film: the winning moment | film win victory proud march | sports exam_coaching education jobs motivation
film-royal-court | Film: royal court | film royal palace king indian shehnai | jewellery history wedding hotel
film-bgm-sad-violin | Film: sad violin | film sad violin emotional | ngo short_story customer_story
film-street-dance | Film: street dance | film street dance mass party drums | entertainment events music_reel street_food offers
action-strike | Film: action strike | film action fight fast drums | sports gaming automotive fitness
battle-ready | Film: battle ready | film battle epic drums hero | sports gaming motivation fitness
behind-the-sword | Film: behind the sword | film sword history epic | history sports gaming
brothers-unite | Film: brothers unite | film brothers brave strong | sports motivation ngo history
desert-conflict | Film: desert chase | film desert chase tense | travel automotive history nature
final-step | Film: the last step | film last step tense rising | motivation sports exam_coaching
find-them | Film: the search | film search mystery tense | short_story gaming news science
hidden-truth | Film: hidden truth | film secret truth mystery | short_story history news law_tax
horizon-flare | Film: horizon | film horizon wide wonder | travel science nature environment
land-of-pirates | Film: adventure at sea | film sea pirates adventure | travel kids gaming short_story
lonely-mountain | Film: lonely mountain | film mountain lonely wide | travel nature motivation history
mysterious-lights | Film: mysterious lights | film mystery lights night | science short_story nature
new-hero-in-town | Film: new hero | film hero entry funny brave | comedy sports automotive kids
night-vigil | Film: night watch | film night quiet tense | short_story photography news
nomadic-sunset | Film: desert sunset | film sunset desert journey | travel photography nature hotel
novus-initium | Film: new beginning | film beginning rising hope | motivation education real_estate environment
one-destination-two-journeys | Film: two journeys | film journey story warm | travel customer_story logistics wedding
patron-saint-of-heists | Film: the clever plan | film plan clever heist cool | comedy app_demo automotive short_story
rulers-of-our-lands | Film: rulers | film king rule epic | history real_estate jewellery sports
spec-ops | Film: mission | film mission tense modern | gaming tech logistics news
the-crown | Film: the crown | film crown royal grand | jewellery history wedding real_estate
the-desert | Film: the desert | film desert wide east | travel nature history
the-drama | Film: the drama | film drama emotional strings | short_story ngo customer_story
finally-see-the-light | Film: seeing the light | film light hope emotional rising | customer_story healthcare motivation devotional
uberpunch | Film: power punch | film power punch fast | fitness gaming sports
video-game-blockbuster | Film: game blockbuster | film game blockbuster epic | gaming sports entertainment
ice-and-snow | Film: ice and snow | film cold snow wonder | travel nature science
opener-comedy | Film: comedy opening | film comedy opening funny | comedy behind_scenes kids
"""

# The newer content types share the tracks of the type they sound like
LIKE = {"street_food": "food", "cafe_bakery": "food", "exam_coaching": "education", "app_demo": "tech", "science": "education", "history": "travel", "wedding": "events",
        "hotel": "travel", "before_after": "home_decor", "behind_scenes": "tutorial", "customer_story": "realistic", "short_story": "motivation", "photography": "realistic",
        "music_reel": "entertainment", "gaming": "entertainment", "handmade": "home_decor", "gardening": "nature", "law_tax": "finance", "environment": "ngo",
        "electronics": "tech", "grocery": "product", "logistics": "automotive", "printing": "product"}
# The styles in the music list: the first one whose words fit a track
STYLES = [("film", "Film style", {"film", "cinematic", "trailer"}), ("indian", "Indian", {"indian", "bollywood", "kuthu", "bhangra", "shehnai", "sitar", "santoor", "veena", "bansuri", "garba", "bhajan", "nadaswaram", "temple", "folk"}),
          ("happy", "Happy and funny", {"happy", "funny", "playful", "cheerful", "cute", "silly", "party", "celebration", "bouncy"}),
          ("power", "Strong and fast", {"energy", "energetic", "epic", "powerful", "rock", "fast", "sport", "drive", "strong", "heroic"}),
          ("calm", "Calm and soft", {"calm", "soft", "peaceful", "relax", "relaxed", "relaxing", "gentle", "quiet", "slow", "meditation", "emotional", "romantic"}),
          ("modern", "Modern beats", {"electronic", "beat", "lofi", "hip", "synth", "modern", "trance", "groove", "urban", "funk", "house"}), ("other", "More", set())]

TRACKS = {}
for _row in _ROWS.strip().splitlines():
    _name, _label, _words, _types = (x.strip() for x in _row.split("|"))
    TRACKS[_name] = {"label": _label, "words": _words, "types": _types.split()}
    TRACKS[_name]["types"] += [new for new, old in LIKE.items() if old in TRACKS[_name]["types"] and new not in TRACKS[_name]["types"]]
    TRACKS[_name]["style"] = next(k for k, _, words in STYLES if k == "other" or words & set(_words.split()))
