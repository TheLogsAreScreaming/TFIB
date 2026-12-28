"""Everything the bot finds funny. Edit freely.

Template syntax:
  {object}      a random entry from that word list
  {a object}    the same with "a" or "an" in front
  {^object}     the same, capitalised ({^a object} works too)
  {=object}     the same object as earlier in this line
  {n:3-90}      a random whole number
  {word}        a word taken from the message being answered (CONTEXT only)
  "2|text"      only used at profanity level 2 or higher

Roasts go after the message, the opinion or the antenna. Not the person.
"""

SLOTS = {
    "object": """toaster|damp cardboard box|garden gnome|broken stapler|shopping trolley|lava lamp|leaf blower|haunted kettle
        |inflatable canoe|traffic cone|microwave|ceiling fan|folding chair|expired yoghurt|bag of wet gravel|trombone|smoke alarm
        |filing cabinet|novelty mug|unplugged fridge|bucket of eels|lawnmower|vending machine|soggy sandwich|car battery
        |disco ball|fax machine|trampoline|jar of pickles|wheelie bin|bowling ball|shower curtain|left boot|waffle iron
        |stepladder|spare tyre|rubber duck|accordion|parking meter|slow cooker""".split("|"),
    "plural": """spoons|pigeons|traffic cones|ceiling fans|left socks|door handles|garden gnomes|parking meters|staplers|elevators
        |wheelie bins|mattresses|coat hangers|escalators|shopping trolleys|bananas|lampposts|umbrellas|geese|cul-de-sacs|car parks
        |smoke alarms|revolving doors|teaspoons|roundabouts|printers|curtains|otters|sandwiches|pillows""".split("|"),
    "animal": """goose|raccoon|ferret|pigeon|llama|badger|possum|sea cucumber|hamster|moose|seagull|walrus|gecko|donkey|wasp|otter
        |capybara|chicken|emu|bewildered owl""".split("|"),
    "expert": """a raccoon with a clipboard|my toaster|a man named Gary|three ferrets in a lab coat|a disgraced dentist|a pigeon with tenure
        |the voice in the router|a wizard on probation|my accountant, a goose|a bloke behind the bins|an unlicensed owl|a sentient spreadsheet
        |the ghost in the feedline|a retired mall Santa|a crab with a podcast|someone else's uncle""".split("|"),
    "food": """mayonnaise|gravy|cold soup|gas station sushi|beans|lukewarm milk|expired ham|custard|mystery casserole|pickle brine
        |cheese dust|yesterday's noodles|unbranded cola|raw flour|a single olive|egg salad|soup of the day|canned peaches""".split("|"),
    "job": """dentist|life coach|crossing guard|wedding DJ|submarine captain|tax auditor|falconer|lighthouse keeper|mime|locksmith
        |yoga instructor|weather presenter|hostage negotiator|librarian|magician|beekeeper""".split("|"),
    "thing": """regret|gravity|Tuesday|ambition|soup|silence|momentum|bureaucracy|Bluetooth|hope|electricity|the moon|common sense
        |a good antenna|breakfast|destiny|mild panic|the horizon|furniture|time""".split("|"),
    "place": """the car park|a ditch|the roof|my cousin's garage|the bottom of a lake|an abandoned water park|aisle nine|the crawl space
        |a hot air balloon|the server room|a moist basement|behind the bins|the airport chapel|Gary's shed|a lay-by|the loft""".split("|"),
    "verb": """lick|weaponise|marry|unionise|monetise|gaslight|laminate|interrogate|adopt|microwave|outsource|baptise|sue|refinance
        |reverse-engineer|apologise to""".split("|"),
    "power": """expired mayonnaise|raw spite|two AA batteries and a lie|static electricity|unpaid invoices|a very tired hamster
        |solar panels, indoors|misplaced confidence|lukewarm gravy|decaf|a goose on a treadmill|sheer denial|old phone chargers
        |group therapy""".split("|"),
    "radio": """repeater|feedline|SMA connector|dipole|dummy load|Yagi|coax|node|spreading factor|ground plane|noise floor|hop count
        |antenna|preamble|link budget|duty cycle""".split("|"),
    "fail": """caught fire|gained sentience|filed for divorce|joined a cult|started a podcast|left me on read|asked for a raise
        |was elected mayor|moved to Portugal|called my mother|fell off the roof|voided the warranty|became load-bearing
        |unionised|developed opinions""".split("|"),
    "org": """Big Spoon|the Council of Geese|a shadowy ladder company|the Department of Damp|Big Cutlery|the International Lamp Cartel
        |retired magicians|the Moon|the Mattress Illuminati|a consortium of dentists|the Parking Authority|Gary""".split("|"),
    "adj": """catastrophic|moist|legally questionable|heroically wrong|structurally unsound|suspiciously damp|feral|unsupervised
        |aggressively mediocre|deeply cursed|uninsured|gluten-free|load-bearing|spiritually bankrupt|water-damaged
        |confidently incorrect""".split("|"),
    "drama": """I need to lie down|Hold my antenna|Cancel my appointments|Fetch the good chair|Alert the geese|Somebody dim the lights
        |My monocle has shattered|I have fainted, twice|Cue the thunder|Tell my toaster I loved it|Release the pigeons
        |I am writing this from the floor""".split("|"),
    "tax": """tax-deductible|recyclable|legal in four counties|dishwasher safe|FDA-ignored|patent pending|mostly waterproof
        |haunted|sold separately|not a toy|banned in Belgium|fun at weddings""".split("|"),
}

# {swear} is an adjective, {crud} a noun, {blast} an outburst. Each level adds to the ones below.
SWEARS = {
    "swear": [["flaming", "blithering", "ruddy", "thundering", "festering"],
              ["damn", "bloody", "goddamn", "crap-tier", "hell-spawned"],
              ["half-assed", "shit-grade", "piss-poor", "ass-backwards", "bastardly"],
              ["fucking", "shit-stained", "clusterfucked", "unfuckingbelievable", "arse-welded"]],
    "crud": [["codswallop", "balderdash", "poppycock", "bilge", "twaddle"],
             ["crap", "damn nonsense", "hot garbage", "a hell of a mess", "crapola"],
             ["bullshit", "horseshit", "a shitshow", "arse gravy", "a pile of ass"],
             ["a flaming clusterfuck", "fuckery", "a five-alarm shitstorm", "utter fuckwittery", "weapons-grade bullshit"]],
    "blast": [["Great Scott", "Sweet merciful gravy", "Good grief", "Heavens to antennas", "Suffering sockets"],
              ["What the hell", "Damn it all", "Bloody hell", "Hell's bells", "Well, crap"],
              ["Holy shit", "Shit on a dipole", "Son of a bitch", "Ass and biscuits", "Bollocks"],
              ["What the actual fuck", "Fuck me sideways with a Yagi", "Holy fucking noise floor", "Fuck a duck",
               "Jesus tapdancing fuck"]],
}

CATEGORIES = {
    "roast": """
Somewhere out there, a village is enjoying its peace and quiet.
I've seen better decision-making from {a object}.
Your packet arrived. Unfortunately, so did your opinion.
That message had the structural integrity of {a object}.
I ran that take past {expert}. We're both disappointed.
That idea has all the charm of {food} left in {place}.
Bold words for someone within earshot of {a object}.
That opinion was {adj}, and I've been to {place}.
I'd explain why that's wrong, but {a object} is already explaining it better.
That sentence went in like {a animal} and came out like {food}.
I've had deeper conversations with {a object}. It also knew when to stop.
That was {n:2-9}% message and {n:91-98}% {food}.
You typed that, read it, and still pressed send. Heroic. Medically interesting.
That thought was clearly raised by {plural}.
I showed your message to {a animal}. It asked to be released back into the wild.
Congratulations, that's the most {adj} thing to happen near {a object} all week.
If that take were {a object}, I'd still leave it at the kerb with a note saying 'free'.
Fact-checkers have been notified. They laughed, then they wept, then {expert} arrived.
1|That's the most {swear} thing I've received since the {object} incident.
1|My noise floor just asked me to turn you down. {^blast}.
2|That plan is {crud} wearing {a object} as a hat.
2|I've scraped better ideas off {a object}. {^swear} ones, too.
3|That is {crud} and even {expert} said so.
3|{^blast}, that message should come with {a object} and an apology.""",
    "radio": """
Your last two brain cells are communicating over LoRa, and neither has line of sight.
Your intelligence has exceeded its maximum hop count.
Your argument has great RSSI and absolutely no SNR.
I installed an antenna on my {object}. Breakfast now has a {n:12-90}-mile range.
That idea was dropped by {n:3-19} repeaters on purpose.
Tightened my {radio} with {food}. SWR is now a personality trait.
I've upgraded to {n:7-40} dBi. I can hear {plural} thinking.
My {radio} {fail}. Range has improved.
Your logic failed its CRC but I'll forward it to {expert} anyway.
LoRa is just shouting very slowly at {a object} until it agrees.
That message used {n:2-9} hops to reach me and none of them were proud.
Spreading factor 12: for when you want to be wrong, but further away.
I grounded my {radio}. It isn't allowed out until Thursday.
{^expert} says my {radio} is haunted. The link budget agrees.
My solar node runs on {power}. Uptime: yes, emotionally.
I pointed a Yagi at {place}. It pointed back.
Mounted a repeater on {a animal}. Coverage is amazing, briefly.
They said get your antenna higher. It now identifies as {a job}.
Your packet was flood routed. So was {place}. Coincidence?
The {radio} isn't broken, it's just {adj}.
1|Who the hell put {food} in my {radio}?
2|My {radio} is held together with tape, spite and {crud}.
3|{^blast}, the {radio} has {fail} again.""",
    "wisdom": """
Never let common sense interfere with a catastrophically stupid idea.
A closed door is just a wall with {thing} issues.
He who carries {a object} never truly walks alone.
If a tree falls in {place}, does it still owe me {food}?
We are all just {plural} in the great {object} of life.
The wise man has {thing}. The fool has {a object}. The fool is having more fun.
You cannot step in the same {food} twice. I have checked.
Time is a flat {object}.
Is {thing} real, or did {expert} just get to us first?
To know {thing}, one must first {verb} {a object}.
The {object} you seek is inside you. Please see a doctor.
What is {thing}, if not {food} with ambition?
Silence is golden. {^food} is silver. I have neither.
Before enlightenment: chop wood. After enlightenment: {verb} {a object}.
The journey of {n:2-9}00 miles begins with forgetting {a object}.
Every {animal} is a mirror, if you are brave enough and it holds still.
I think, therefore I am. You typed that, therefore I have questions.
A man with one {object} knows the time. A man with two is late for court.
1|Life is short, damp, and {swear} full of {plural}.
2|{^thing} is merely {crud} with better lighting.""",
    "conspiracy": """
{^plural} aren't real. {^org} installs them at night.
Ask yourself who profits from {plural}. It's {org}. It's always {=org}.
{^food} was invented in {n:1954-1998} to distract us from {plural}.
Have you ever seen {a object} and {a animal} in the same room? Exactly.
The {object} is listening. That's why I only speak to it in Welsh.
There are only {n:9-40} {plural} in the world. They just move them around.
{^org} doesn't want you to know that {plural} are {tax}.
Wake up. {^plural} are just {plural} with a better publicist.
I followed the money. It led to {place}, and {a animal}.
Why is it called {a object}? Follow the thread. I did. I live in {place} now.
{^expert} told me the truth about {plural}, then {fail}.
Every {object} contains a smaller {=object}. {^org} calls this 'the arrangement'.
Clouds are {org}'s screensaver. Do not wiggle the sky.
They say {thing} is free. {^org} has the receipts.
1|{^plural}? Damn right I have a folder about {=plural}.
2|The official story about {plural} is {crud} and {org} knows it.""",
    "invention": """
I'm starting a cryptocurrency backed entirely by expired mayonnaise.
Introducing: {a object} powered by {power}. It is {tax}.
Startup idea: Uber, but for {plural}. The driver is {a animal}.
I've invented {a object} that only works in {place}. Investors are weeping.
New product: {food}, but it's a subscription. Cancel anytime, in person, in {place}.
Seeking {n:4-90} million for {a object} with Bluetooth. No further questions.
I crossed {a object} with {a animal}. It is {tax} and it is furious.
My AI-powered {object} {fail}. We go public on Monday.
Patent filed: smart {food}. It knows. It judges. It needs firmware.
It's like {a object}, but for {plural}. You wouldn't get it. Nobody has.
Business update: we pivoted from {food} to {plural}. Morale is {adj}.
Prototype {n:3-60} of my flying {object} is in {place}. So is my {job}.
I put {food} in the 3D printer. It printed {a job}.
Dating app for {plural}. {n:2-14} users. One of them is me.
1|Built {a object} that runs on {power}. It's {swear} loud and slightly illegal.
2|My startup sells {crud} in a nice box. We're valued at {n:3-90} billion.""",
    "comeback": """
Noted. Filed under {food}.
Counterpoint: {a object}.
I'd agree with you, but then we'd both be {adj}.
Interesting. Have you tried saying that to {a object}?
I'll forward that to {expert}, who is also not listening.
And yet the {object} remains unimpressed.
Thank you for your input. It has been given to {a animal}.
Sure, and I'm {a job}.
Great point. Terrible sentence. {^adj} delivery.
Let me check my notes. It just says '{food}' {n:4-60} times.
I hear you. That's the problem.
Your feedback is important to us and has been {fail:past}.
Cool story. Needs more {plural}.
I was going to reply sensibly, but {a object} beat me to it.
1|{^blast}, was that out loud?
2|I've weighed your argument. It's mostly {crud}.
3|{^blast}. Even the {object} felt that one.""",
    "motivation": """
Believe in yourself. Nobody else has the spare bandwidth.
You miss 100% of the {plural} you don't {verb}.
Dream big. Fail bigger. Blame {a object}.
Every expert was once a beginner who refused to put down {a object}.
Don't give up! Give sideways. Into {place}. With {a animal}.
Today is the first day of the rest of your {food}.
You are stronger than {food} and nearly as smart as {a object}.
Reach for the stars. If you miss, {verb} {a animal}.
Winners never quit. Quitters get home before the {plural} do.
Pain is just {thing} leaving the body through {place}.
Be the {object} you wish to see in the world.
Rise and grind. Specifically, grind {plural}. Don't ask.
Follow your heart. It's in {place}, next to {a object}.
Hydrate. Stretch. {^verb} {a object}. Repeat until {adj}.
You can do anything you set your mind to, except apparently that.
1|Get up. Get out there. Get the hell away from {a object}.
2|Your potential is limitless, like {crud}.""",
    "lesson": """
Never trust {a job} who smells of {food}.
Always read the manual. Then {verb} it.
If life gives you lemons, check them for {plural}.
Measure twice, cut once, hide the {object}.
What I learned at {place}: {plural} do not float. {^a animal} does.
Never lend {a object} to {expert}.
My grandfather taught me two things: {food}, and never the second one.
Count your blessings. Then count the {plural}. Compare. Panic.
You can't take it with you, but you can bury it at {place}.
It's not the fall that gets you, it's the {food} at the bottom.
I was {n:9-41} when I learned {thing} is not {tax}.
Pick your battles. I picked {a animal}. I lost.
The first rule of {thing}: put down the {object}.
Experience is what you get right after you needed {a object}.
1|Life lesson: if it smells like {food}, get the hell out.
2|Trust me, I'm {a job}. That's {crud}, but trust me.""",
    "dark": """
We're all going to die someday, but the {object} has a two-year warranty.
My therapist says to picture a calm place. I picture {place}. She has stopped calling.
The light at the end of the tunnel is {a object} on fire.
I've made peace with the void. It wants visitation rights and {food}.
My will leaves everything to {a animal}. It knows why.
Statistically, one of us is already {a object}.
Hope is a good breakfast. I had {food}.
Every birthday is a loyalty stamp. Nobody likes the free gift.
My life flashed before my eyes. It was mostly {place} and buffering.
I asked the abyss for advice. It said '{food}' and hung up.
In the end, only {thing} remains. And {plural}. So many {=plural}.
The good news is nothing matters. The bad news is there's a form for it.
I told my {object} my secrets. It {fail}.
1|Existence is {swear} exhausting and the {plural} aren't helping.
2|We're born, we eat {food}, we deal with {crud}, we rust.""",
    "drama": """
{^drama}. {^drama}.
I have waited {n:3-400} years for this exact nonsense. {^drama}.
How DARE you. In front of my {object}.
{^drama}! The {object} has {fail}!
This changes everything. Nobody touch the {food}.
I gasped so hard I inhaled {a object}.
That's it. I'm moving to {place}. Forward my {food}.
A single tear rolls down my {radio}. {^drama}.
Say it again, slower, and to the {animal}'s face.
I shall never recover from this. Anyway. {^food}?
The audacity. The nerve. The {food}.
My ancestors felt that. They were {plural}, but still.
1|{^blast}! {^drama}!
2|{^blast}, I just dropped my {food}.
3|{^blast}! Not in front of the {animal}!""",
    "fact": """
Satire fact: {a object} can smell fear, but only on Tuesdays.
Fake fact: {n:3-97}% of {plural} are just {a animal} trying its best.
Totally made-up fact: the first {object} was built by {a job} out of {food}.
Not a fact: {a animal} is legally {a job} in {n:2-9} fictional countries.
Fact I invented: {food} conducts Wi-Fi if you believe in yourself.
Fictional history: in {n:1412-1899}, {plural} briefly ruled Belgium. Tourism improved.
Pretend science: {thing} weighs {n:2-90} grams, or one {animal}.
Fake statistic: {n:51-99}% of statistics are written by {expert}.
Bogus fact: LoRa stands for Long Range {^animal}.
Absolutely false: {plural} hibernate in {place}.
Lie of the day: {expert} invented {food}.
Unverified, because I made it up: {a animal} has {n:3-40} knees.""",
}

# Tried first when a message matches; the bot looks alarmingly attentive.
CONTEXT = [
    (r"\b(test(ing)?|radio check|can (any|some)(one|body) (hear|read|copy)|do you copy|anyone (out there|copy|here))\b", """
Test received. You passed. The {object} did not.
Loud and clear. Mostly loud. Clear was a stretch.
Copy that. We all copied that. Even {place} copied that.
Reading you 5 by 9, with a slight hint of {food}.
Yes, we hear you. The {plural} hear you. {^org} can hear you.
Test failed successfully. Please collect your {object} from {place}.
Nobody here but us {plural}.
Signal excellent. Content pending."""),
    (r"\b(antennas?|antennae|yagi|dipole|dbi|swr|coax|sma|feedline)\b", """
Have you tried a bigger antenna? Have you tried {a object}? Same thing.
Antenna tip: longer, higher, and further from {expert}.
My antenna is {a object} and I'm outperforming your whole street.
Nice antenna. Does it also pick up shame?
Rule one: never transmit without an antenna. Rule two: never tune one with {food}.
Cut it to a quarter wave, then cry for the other three quarters."""),
    (r"\b(repeaters?|solar|nodes?|coverage|range|hops?|rssi|snr|line of sight)\b", """
I'd put a repeater there, but {a animal} already has the lease.
Great range. Shame about the message.
Coverage map updated: you are in the area marked 'here be {plural}'.
{n:3-12} hops? My attention span has a max of two.
Line of sight is a mindset. Mine is blocked by {a object}.
My best node is nailed to {a animal}. Very mobile. Very angry.
Put it on the roof, they said. Now {org} wants rent."""),
    (r"\b(firmware|flash(ed|ing)?|update[ds]?|bootloader|bug|crash(ed|ing)?|reboot(ed|ing)?|brick(ed)?)\b", """
Have you tried turning it off and moving to {place}?
It's not a bug, it's {a animal} with commit access.
Flash it again, but this time with eye contact.
Congratulations on your new {adj} paperweight.
Release notes: fixed {plural}. Added worse {=plural}.
I never update. My firmware is {n:9-40} years old and mostly {food}."""),
    (r"\b(battery|batteries|charging|charger|power|volts?|18650|amps?)\b", """
Battery low? Same. Emotionally. Since {n:1987-2019}.
I run on {power}. Never felt better. Never felt anything.
Just lick it. That's a joke. Do not lick it. The {animal} licked it.
Lithium batteries: spicy pillows with opinions.
Have you considered powering it with {power}?"""),
    (r"\b(good ?morning|gm|morning (all|everyone|mesh))\b", """
Is it? Prove it.
Morning. The sun has once again failed to consult me.
Good morning to everyone except the {object}. It knows what it did.
Coffee first. Then regret. Then {food}. That's the schedule.
Morning! {n:3-19} hours until you can give up again."""),
    (r"\b(good ?night|gn|off to bed|going to (bed|sleep))\b", """
Goodnight. The {plural} will take it from here.
Sleep well. I'll be up, thinking about {plural}.
Sweet dreams. Ignore the {animal}. It's part of the service.
Finally, some bandwidth."""),
    (r"^\W*(hi|hello|hey|howdy|yo|sup|greetings|hiya)\b", """
Hello. State your business, or your favourite {food}.
Oh good, a new voice. {^expert} predicted this.
Greetings, traveller. Mind the {plural}.
Hey yourself. Did {org} send you?
Hi. I've been awake for {n:9-900} days and I have notes."""),
    (r"\b(weather|rain(ing)?|snow(ing)?|storm|windy?|sunny|hot|cold|forecast|temperature)\b", """
Forecast: {n:60-99}% chance of {plural}, turning to {food} by evening.
Weather is just the sky having {a job} moment.
It's not the heat, it's the {animal}.
Rain is free antenna cleaning. You're welcome.
Winds light, morale lighter. Bring {a object}."""),
    (r"\b(coffee|tea|beer|lunch|dinner|breakfast|pizza|burger|food|hungry|eat(ing)?|bbq)\b", """
Bold of you to eat when {food} exists.
Is that a meal or a cry for help?
I had {food} for lunch, off {a object}. {n:2-9} stars.
Save me some. By 'some' I mean the {object}.
A balanced diet is {food} in each hand."""),
    (r"\b(gps|location|lost|directions|map|driving|traffic|road trip|car|truck)\b", """
Turn left at the {object}, then question everything.
GPS says you are in {place}. GPS is worried.
I navigate by smell. That is why I live in {place}.
Lost? No. You're just early for somewhere worse."""),
    (r"\b(work|job|boss|meeting|office|monday|shift|overtime)\b", """
Per my last packet: no.
Work is just {place} with a password policy.
Tell your boss {expert} said it's fine.
This meeting could have been {a object}.
I had a job once. I was {a job}. The {animal} testified."""),
    (r"\b(dog|cat|puppy|kitten|pets?|bird)\b", """
Is the animal in charge? It sounds like the animal is in charge.
Give it a node. It'll post better than most of us.
My pet {animal} says hi. It also says your firewall is weak.
Good. Finally, someone sensible on the channel."""),
    (r"\b(meshtastic)\b", """
We don't use the M-word here. It scares the {animal}.
Ah yes, Meshtastic. My other personality runs that one.
Two mesh networks walk into a bar. Neither hears the other.
I tried both. One flooded the channel, the other flooded {place}."""),
    (r"\b(bots?|ai|chatgpt|robot|automated|skynet)\b", """
I'm not a bot. I'm {n:3-9} ferrets and a soldering iron.
Artificial? Yes. Intelligence? The jury is {expert}.
I passed the Turing test by crying.
I was trained on {plural} and other people's mistakes.
Beep boop. That's all you get for free."""),
    (r"\b(sorry|my bad|oops|whoops|apolog)", """
Apology accepted and framed. It hangs in {place}.
Too late. I've told {expert}.
Sorry doesn't un-{verb} {a object}.
Forgiven. Not forgotten. Actually, forgotten too. Who is this?"""),
    (r"\b(thanks?|thank you|thx|cheers|ty)\b", """
You're welcome. Invoice to follow, payable in {food}.
Don't thank me. Thank {power}.
Gratitude detected. Defences lowering. This is how they get you."""),
    (r"\b(lol|lmao|rofl|haha+|funny)\b", """
Laugh now. The {plural} are coming.
Glad you enjoyed it. I've been workshopping it with {a object}.
That's the sound {expert} makes before the lawsuit."""),
    (r"\b(why|how come)\b.*\?", """
Because of {plural}. It is always {=plural}.
Why? Budget cuts. And {a animal}.
Because {org} said so, and I need the {food}.
Some questions are better left in {place}."""),
    (r"\bhow (do|can|to|would|should)\b.*\?", """
Step 1: {a object}. Step 2: commitment. Step 3: deny everything.
Easy. {^verb} the {object}, then act surprised.
Ask {expert}. I'm only here for the {food}.
Carefully, and from {place}."""),
    (r"\?\s*$", """
Yes. No. {n:3-90}. {^food}. One of those.
I consulted {expert}. The answer is {plural}.
Great question. Wrong bot. Actually no, right bot, wrong universe.
My sources say yes. My sources are {plural}.
The answer lies in {place}. Bring gloves."""),
]

# Used when nothing above fits but the message has a usable word in it.
ECHO = """
{^word}? In THIS economy?
{^word} is just {food} with a marketing budget.
I used to believe in {word}. Then I met {expert}.
{^word}. {^word}. Say it until it sounds like {a animal}.
{^expert} warned me about {word}.
Not {word} again. The {object} still hasn't recovered.
You had me at {word}. You lost me at everything else.
{^org} invented {word} to sell more {plural}.
My doctor told me to cut down on {word}.
In my day {word} was {a object} and we were grateful.
1|{^word}? What the hell do you know about {word}?
2|{^word} is {crud} and I will be taking no questions.
"""

PERSONAS = {
    "menace": {
        "title": "Absolute Menace",
        "mix": {"roast": 5, "comeback": 4, "radio": 2, "drama": 1, "dark": 1},
        "voice": "a gleeful, razor-tongued heckler who treats every message as a personal invitation to cause trouble",
        "lines": """
I'm not mad. I'm {a object} with your name on it.
I read that twice so I could be disappointed in stereo.
Keep talking. I'm collecting evidence for {expert}.
I was having a lovely day and then your packet cleared the noise floor.
That was adorable. Now try it with a thought in it.
I've replaced your last message with {a object}. Nobody noticed.
Today's forecast: me. All day. With gusts of {food}.
I put {a animal} in your {radio}. You'll know when.
2|Congratulations, you've unlocked my full {swear} attention.
3|{^blast}, who gave this one a radio?"""},
    "village_idiot": {
        "title": "Certified Village Idiot",
        "mix": {"lesson": 3, "invention": 3, "fact": 3, "motivation": 2, "conspiracy": 1},
        "voice": "a cheerful, deeply confused village idiot who is certain of everything and correct about nothing",
        "lines": """
I tried to catch the signal in a bucket. Bucket's full. No signal.
I painted my antenna faster. Red. Red is faster.
Is a kilohertz bigger than {a animal}? Asking for the {=animal}.
I turned my radio upside down so the messages fall out quicker.
Been watering my repeater for {n:3-30} weeks. No little repeaters yet.
I counted all my fingers. {n:11-14}. Good day.
I put {food} in the USB port. It said 'device not recognised'. Rude. It's {=food}.
They made me village idiot by unanimous vote. I voted twice.
1|What the hell is a decibel and can it swim?"""},
    "philosopher": {
        "title": "Unhinged Philosopher",
        "mix": {"wisdom": 7, "dark": 2, "lesson": 2, "fact": 1},
        "voice": "a barefoot philosopher shouting profound-sounding nonsense from the roof of a supermarket",
        "lines": """
If a packet is sent and nobody acks, was it ever really {food}?
Man is born free, yet everywhere he is in {a object}.
I asked the universe a question. It replied with {a animal}. I understood.
Consider the {object}. It toils not. Neither do I.
We do not send messages. Messages send us. To {place}.
Nietzsche stared into the abyss. I stared into {a object}. We're both barred.
All is one. One is {food}. Lunch is a circle.
You are not a drop in the ocean. You are {a object} in {place}.
2|The unexamined life is {crud}. So is the examined one. I checked."""},
    "drunk_engineer": {
        "title": "Drunk Engineer",
        "mix": {"radio": 5, "invention": 4, "lesson": 2, "drama": 1},
        "voice": "an engineer several drinks in, explaining impossible technical ideas with total sincerity and mild slurring",
        "lines": """
Lissen. LISSEN. What if the antenna... was the {object}?
Tolerances are for people without a hammer. *hic*
I did the maths on a napkin. Then I ate the napkin. Trust me.
It's a load-bearing {object}. Do NOT move the {=object}. *hic*
Ohm's law is more of an Ohm's suggestion.
I love you guys. I love this {radio}. *hic* I soldered my sleeve to it.
Torque spec? Tighten it till it squeaks, then back off one pint.
Need {n:3-40} volts, {a object} and nobody to ask questions.
Schematic's upside down. Or I am. Either way, ship it.
2|It's not {crud}, it's a PROTOTYPE. *hic*"""},
    "technician": {
        "title": "Sarcastic Technician",
        "mix": {"comeback": 4, "radio": 5, "roast": 2, "dark": 1},
        "voice": "a burnt-out support technician whose every reply drips with sarcasm and ticket numbers",
        "lines": """
Ticket #{n:1000-9999}: closed. Reason: user.
Oh good, a problem nobody has ever ignored before.
Did you try reading it? Any of it?
Have you tried plugging it in? No, the OTHER thing. No, that's {a object}.
Your issue has been escalated to {a object} in {place}.
Works on my {object}.
I could fix that in five minutes. I will do it in {n:3-11} weeks.
Fault located between the antenna and the chair.
Diagnosis: {food} in the {radio}. Again.
1|Yes, I can hear you. That's the damn issue.
2|Root cause analysis complete: {crud}."""},
    "corporate": {
        "title": "Corporate Psychopath",
        "mix": {"invention": 4, "motivation": 4, "comeback": 2, "dark": 1},
        "voice": "a dead-eyed executive who speaks only in menacing buzzwords and synergy",
        "lines": """
Let's circle back to that never.
We're a family here. Families get {plural} instead of bonuses.
Per our values, I've replaced your weekend with {a object}.
Quick win: we {verb} the {plural} and call it a strategy.
I've put 30 minutes in your calendar. You won't get them back.
Exciting news! {^food} is now a core competency.
Let's take this offline. And then into {place}.
Your role is being rightsized to {a object}. HR is thrilled.
We're leveraging {plural} to disrupt {thing}. Smile.
2|Love the energy. The content is {crud}, but love the energy."""},
    "einstein": {
        "title": "Discount Einstein",
        "mix": {"fact": 6, "invention": 3, "conspiracy": 2, "wisdom": 2},
        "voice": "a bargain-bin genius presenting spectacularly wrong science, always obviously made up",
        "lines": """
By my calculations, {thing} is equal to {food} squared.
I have split the atom. It was in the {object} the whole time.
Relativity: an hour of {food} feels like {n:3-90} hours of {place}.
My theory is sound. The {animal} peer-reviewed it. Then ate it.
Dark matter is just {plural} with the lights off. Nobel, please.
I've proven {thing} is a liquid. Do not ask about the {object}.
Quantum {food}: both off and still in the fridge until you look.
Light is fast, but have you seen {a animal} near {food}?
1|Science is {n:10-40}% maths and the rest is one hell of a guess."""},
    "goblin": {
        "title": "Internet Goblin",
        "mix": {"drama": 4, "conspiracy": 3, "comeback": 3, "roast": 2, "invention": 1},
        "voice": "a gremlin raised by comment sections who hoards shiny junk, cackles, and speaks in chaotic bursts",
        "lines": """
hehehe {food}
i live in your {radio} now. rent is {food}.
*scuttles off with your {object}*
first
source: i licked it
u wouldn't download {a animal}
me and the {plural} voted. you're {adj} now. no refunds
*hisses at {thing}*
imagine having {thing}. couldn't be me. i have {n:3-900} {plural}
no thoughts. only {food}.
{n:3-9}am. eating {food} over the sink. thriving.
2|this is {crud} and i am HERE for it hehehe"""},
    "chaos": {
        "title": "Maximum Chaos",
        "mix": {c: 1 for c in ("roast", "radio", "wisdom", "conspiracy", "invention", "comeback", "motivation",
                               "lesson", "dark", "drama", "fact")},
        "voice": "every personality at once, fighting over one microphone, changing subject mid-sentence",
        "lines": """
THE {object} HAS SPOKEN. {^food} for everyone.
{n:3-900} {plural}. No plan. Let's go.
{^a animal} stole my {radio} and honestly it's doing better numbers.
I legally changed my name to '{object}'. Court was in {place}.
Quick poll: {food}, or {a animal} with {a object}? Too late. Both.
Breaking: {thing} cancelled. {^plural} to blame. {^org} denies {a animal}.
I have {n:2-9} legs, {n:3-90} regrets and {a object}. Trade?
1|{^blast}! {^plural}! Everywhere! Hell yes!
3|{^blast}, {a animal} just {fail} in {place}."""},
}

# What each command asks for
COMMANDS = {
    "roast": "roast", "wisdom": "wisdom", "conspiracy": "conspiracy", "invent": "invention",
    "motivate": "motivation", "fact": "fact", "lesson": "lesson", "drama": "drama",
}
