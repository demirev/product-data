"""Technology-wave term lists and the per-release matcher, shared by keywords.py and 08-need-map.

SERIES maps each wave series to its regex terms; PARENT names the broader series whose terms
contain a series' own. match() takes a release with `header` and `lede` (the body's first
1,001 characters) and returns it with its English flag and the matched terms per series.

EXTRA_SERIES and EXTRA_PARENT hold further series in the same form (ported from the
technology dictionary in fable/work/build/techdict.py and refined on this text). They are
matched only by match(d, extra=True). NON_TECH names the extra series that are
non-technology contrasts (COVID-19, ETFs, subscriptions, cannabis, plant-based).
"""
import re

MOBILE = [
	r"\b(mobile|iphone|ipad|android|ios|smartphone|tablet) apps?\b",
	r"\b(mobile|smartphone) applications?\b",
	r"\bapps? (for|on) (the )?(iphone|ipad|ios|android|smartphones?|apple watch)\b",
	r"\bapp ?store\b",
	r"\bgoogle play\b", r"\bplay store\b", r"\bandroid market\b",
]
# Lookarounds on saas skip the inContact ticker (NASDAQ: SAAS) and Saas-Fee
SAAS = [r"(?<!nasdaq: )(?<!nasdaq:)\bsaas\b(?!-fee)", r"\bsoftware[- ]as[- ]a[- ]service\b"]
CLOUD = [
	r"\bcloud[- ]computing\b", r"\bcloud[- ]based\b", r"\bcloud[- ]native\b",
	r"\bcloud-(first|enabled|delivered|hosted|managed|connected|driven|centric|ready|powered|optimized|agnostic|neutral|only)\b",
	*SAAS,
	r"(?-i:\b(PaaS|IaaS|UCaaS|CCaaS|CPaaS|DRaaS)\b)", r"\b(platform|infrastructure)[- ]as[- ]a[- ]service\b",
	r"\b(private|public|hybrid)[- ]clouds?\b", r"\bmulti-?clouds?\b",
	r"\b(in|to|into|from|onto|on) the cloud\b",
	r"\bcloud (services?|platforms?|solutions?|providers?|infrastructure|storage|security|applications?|apps?|software|hosting|offerings?|environments?|deployments?|workloads?|migrations?|adoption|technolog(y|ies)|data|backup|erp|communications|contact cent(er|re)|telephony|gaming)\b",
	r"\bkubernetes\b", r"\bserverless\b",
]
# Bare cloud skips places, weather and idioms, colours and a few product names
CLOUD_BROAD = CLOUD + [
	r"\bamazon web services\b", r"(?-i:\bAWS\b)(?! ?(spectrum|band|truepower|-[0-9]|licen))", r"\b(microsoft|windows) azure\b",
	r"(?<!st\. )(?<!st )(?<!saint[- ])(?<!point )(?<!word )(?<!vapor )(?<!vapour )(?<!mushroom )(?<!dark )(?<!storm )(?<!dust )(?<!smoke )(?<!ash )(?<!funnel )(?<!hologram )(?<!white )\bcloud\b(?! ?(9|nine)\b| of (uncertainty|smoke|dust|suspicion|doubt|gas|ash|debris|steam)| (cover|seeding|forests?|atlas|bread|pillows?|kitchens?|music|chamber|peak energy)\b)",
]
BIG_DATA = [
	r"\bbig[- ]data\b", r"\bhadoop\b", r"\bnosql\b", r"\bmapreduce\b", r"\bhbase\b",
	r"\bapache (spark|hive|kafka|flink|cassandra)\b", r"\bspark (sql|streaming)\b",
]
# Case-sensitive IoT also catches IIoT, AIoT, XIoT and IoMT; lowercase "iot" is the Samsara ticker
IOT = [
	r"internet[- ]of[- ](\w+ )?things", r"internet of everything",
	r"(?-i:\b(A|I|X)?IoM?T\b)", r"industrial internet\b",
]
IOT_BROAD = IOT + [
	r"\bm2m\b", r"machine[- ]to[- ]machine", r"\b(zigbee|z-wave|lorawan|lpwan|sigfox|nb-iot|lte-m)\b",
	r"\bsmart[- ]homes?\b", r"\bhome automation\b",
]
PRINTING_3D = [
	r"\b(3|three)[- ]?(d|dimensional)[- ]?print", r"\badditive(ly)?[- ]manufactur", r"bio-?print",
	r"stereolithograph", r"\b(direct metal|selective) laser (sintering|melting)\b|\bdmls\b", r"\bbinder[- ]?jet",
]
WEARABLES = [
	r"(?<!digital )(?<!virtual )(?<!nft )\bwearables\b",
	r"\bwearable[- ](devices?|tech|technolog(y|ies)|sensors?|biosensors?|computers?|computing|electronics?|cameras?|health|fitness|trackers?|monitors?|monitoring|patch(es)?|displays?|robots?|robotics|exoskeletons?|solutions?|systems?|products?|market|industry|brand|platforms?|apps?|data|ultrasound|injectors?|therapy|therapeutics?|smart\w*|ai|medical)\b",
	r"\b(smart|connected|intelligent|ai|iot|medical|health|fitness|consumer|biometric|bluetooth|wireless)[- ]wearable\b",
	r"smart ?watch(es)?\b", r"\b(fitness|activity|wearable) trackers?\b|\b(fitness|activity) bands?\b",
	r"\bapple watch", r"android wear\b|\bwear ?os\b", r"galaxy (gear|watch)", r"hearables?\b", r"smart ?rings?\b|\boura\b",
]
WEARABLES_BROAD = WEARABLES + [r"\bwearable\b(?![- ](art|blankets?|sculptures?|luxury|pieces|keepsakes?|plush)\b)"]
# Bare AR, VR and XR only in pairs ("AR/VR") or before a technology noun; "hologram augmented reality" is WiMi boilerplate
XR = [
	r"virtual[- ]realit(y|ies)", r"(?<!hologram )augmented[- ]realit(y|ies)", r"mixed[- ]realit(y|ies)", r"extended[- ]realit(y|ies)",
	r"spatial computing", r"head[- ]mounted displays?",
	r"(?-i:(?<![\w.&/-])(AR|VR|XR|MR) ?(/|and|&|or) ?(AR|VR|XR|MR)\b)",
	r"(?-i:(?<![\w.&/:-])(?<!: )(?<!, )(AR|VR|XR)\b)[- ](glasses|goggles|headsets?|hmds?|helmets?|apps?|applications?|experiences?|technolog(y|ies)|tech\b|content|platforms?|games?|gaming|filters?|lens(es)?|try-?ons?|solutions?|devices?|hardware|capabilit(y|ies)|powered|enabled|based|ready|displays?|wearables?|training|simulations?|simulators?|environments?|industry|market|space|developers?|development|studios?|software|arcades?|therapy|films?|videos?|cameras?|controllers?|worlds?|ecosystem|production|stage|optics)\b",
	r"\boculus (rift|go|quest|vr|touch|store|headsets?)\b|\b(facebook|instagram|whatsapp|messenger),? (and )?oculus\b",
	r"\bhtc vive\b|\bvive (pro|focus|cosmos|xr|flow|tracker|headset)", r"hololens", r"\bmagic leap\b",
	r"\bapple vision pro\b|\bvision pro headset", r"\b(meta|oculus) quest\b", r"\b(playstation|ps) ?vr2?\b|\bgear vr\b",
	r"google glass\b", r"google cardboard", r"smart ?glasses|\bai glasses\b|\bray-?ban meta\b|\bmeta ray-?ban\b",
]
METAVERSE = [r"metavers"]
CRYPTO = [
	r"bitcoin", r"blockchain", r"crypto-?currenc", r"\bcrypto[- ]?assets?\b",
	r"ethereum", r"stablecoin", r"\bnfts?\b", r"non-fungible",
	r"\bweb3\b", r"\bdefi\b", r"initial coin offering",
	r"\bsmart contracts?\b", r"distributed ledger", r"\bon-?chain\b",
]
CRYPTO_BROAD = CRYPTO + [
	r"\bcrypto\b", r"\bweb 3(\.0)?\b",
	r"\bdigital[- ]assets? (exchange|trading|trader|custod|treasur|wallet|broker|mining|miner|fund|investment|space|industry|ecosystem|market|firm|compan|bank|infrastructure|platform|secur|lend|regulat|holding|issuer|issuance)",
	r"\btokeni[sz](ed|ation|ing|e)( of)? (real[- ]world |physical |traditional |financial )?(assets?|securities|funds?|stocks?|equit|bonds?|treasur|deposits?|real estate|capital markets|gold|money market)",
	r"\breal[- ]world assets?\b", r"\bdecentrali[sz]ed (finance|exchange|apps?|autonomous)",
	r"\bxrp\b", r"\bsolana\b(?! beach)", r"\bdogecoin\b", r"\blitecoin\b", r"\baltcoins?\b", r"\bmeme ?coins?\b",
]
AGENTIC = [r"agentic", r"\bai agents?\b"]
# Lookarounds on llm skip the law degree ("JD, LLM", "LLM in Taxation")
GENAI = [
	r"generative a\.?i\b", r"generative artificial intelligence", r"\bgen[- ]?ai\b",
	r"large language model", r"(?<!jd, )(?<!j\.d\., )(?<!jd )\bllms?\b(?!\s?,\s?(cpa|cfa)|\s(in|law)\b)",
	r"foundation models?\b", r"\bgpt-?[0-9]", r"chatgpt", r"\bopenai\b", r"\banthropic\b", r"(?<!co-)\bcopilot\b",
	r"diffusion models?\b", r"stable diffusion", r"\bdall[-·]e\b", r"midjourney",
	r"text-to-(image|video|3d)", r"\bai[- ]generated\b",
	r"retrieval[- ]augmented", r"prompt engineering",
]
GENAI_EXTRA = [
	r"(?<!cash[- ])(?<!value-)\bgenerative\b(?! (design|art|growth|grammar|medicine|nfts?|chemistry))",
	r"\bai (assistants?|copilots?|companions?)\b", r"\bdeepfakes?\b", r"\bdeepseek\b", r"\bperplexity\b",
	r"\bmistral ai\b", r"hugging ?face",
	r"\bgoogle'?s? gemini\b|\bgemini (ai|app|assistant|models?|pro|ultra|nano|flash|live|[0-9])\b",
	r"image generation", r"voice cloning", r"vector (database|search)", r"\bai hallucinations?\b|\bhallucinations? in ai\b",
]
AI = GENAI + AGENTIC + [
	r"artificial intelligence", r"machine learning", r"deep learning", r"neural networks?\b",
	r"computer vision", r"natural language processing", r"conversational ai", r"chatbots?\b",
	r"(?<![\w-])ai-(powered|driven|enabled|based|native|first|ready|assisted|enhanced|led|focused|optimized|integrated|centric|fueled|augmented|guided|infused|empowered|supported|accelerated)\b",
]
# Bare AI: not preceded by a word character, ".", "&" or "-"; may be followed by "-"
AI_BROAD = AI + GENAI_EXTRA + [
	r"(?-i:(?<![\w.&-])AI(?!\w|\.\w))", r"(?-i:(?<![\w.])A\.I\.(?![A-Z]\.))",
	r"\bcognitive computing\b", r"\bnlp\b",
]
SERIES = {
	"mobile": MOBILE, "cloud_broad": CLOUD_BROAD, "cloud": CLOUD, "saas": SAAS, "big_data": BIG_DATA,
	"iot_broad": IOT_BROAD, "iot": IOT, "printing_3d": PRINTING_3D,
	"wearables_broad": WEARABLES_BROAD, "wearables": WEARABLES, "xr": XR, "metaverse": METAVERSE,
	"crypto_broad": CRYPTO_BROAD, "crypto": CRYPTO,
	"ai_broad": AI_BROAD, "ai": AI, "genai_broad": GENAI + GENAI_EXTRA, "genai": GENAI, "agentic": AGENTIC,
}
# Each series' terms are a subset of its parent's, so it is searched only when the parent matched
PARENT = {
	"cloud": "cloud_broad", "saas": "cloud", "iot": "iot_broad", "wearables": "wearables_broad",
	"crypto": "crypto_broad", "ai": "ai_broad", "genai_broad": "ai_broad", "genai": "genai_broad", "agentic": "ai"}
COMBINED = {s: re.compile("|".join(terms), re.I) for s, terms in SERIES.items()}
TERMS = {s: [(t, re.compile(t, re.I)) for t in terms] for s, terms in SERIES.items()}

COVID = [
	r"\b(covid(-19)?|coronavirus|sars-cov-2)[- ](tests?|testing|diagnos\w*|detection|antigen|antibod\w*|pcr|assays?|vaccines?|vaccinat\w*|boosters?|shots?|treatments?|therap\w*|drugs?|antivirals?|screening|sanitiz\w*|disinfect\w*|ppe|masks?|kits?|clinical trials?)\b",
	r"\bsars-cov-2\b",
]
ENERGY_STORAGE = [r"\b(energy|battery) storage\b", r"(?-i:\bBESS\b)", r"\bsolid[- ]state batter(y|ies)\b", r"\bsodium[- ]ion\b", r"\bgrid[- ]scale batter"]
EXTRA_SERIES = {
	# software and data
	"ml": [r"machine[- ]learning", r"deep[- ]learning", r"\bneural net(work)?s?\b", r"reinforcement learning", r"\bmlops\b", r"(?-i:\bAI ?(/|and|&) ?ML\b)",
		r"(?-i:(?<![\w.-])ML)[- ](models?|algorithms?|powered|based|driven|platforms?|ops|pipelines?|workloads?|engineers?|engineering|training|inference)\b"],
	"chatbot": [r"\bchat ?bots?\b", r"conversational ai\b", r"\bvirtual (assistants?|agents?)\b", r"\bconversational (agents?|assistants?|interfaces?)\b"],
	"smart_home": [r"\bsmart[- ]homes?\b", r"\bconnected[- ]homes?\b", r"\bhome automation\b",
		r"\bsmart (locks?|thermostats?|plugs?|doorbells?|speakers?|lighting|light bulbs?|bulbs?|(light|wall) switch(es)?|appliances?|home devices?)\b", r"\bvideo doorbells?\b"],
	"nft": [r"\bnfts?\b", r"non-fungible"],
	"cloud_native": [r"\bkubernetes\b", r"\bk8s\b", r"\bcloud[- ]native\b", r"\bmicro-?services\b", r"\bserverless\b", r"\bopenshift\b", r"\bservice mesh\b",
		r"(?-i:\bDocker\b)", r"\bcontainer (orchestration|platforms?|security|images?|registr(y|ies)|runtime|workloads?|management)\b",
		r"\bcontaineri[sz](ed|ation|ing) (applications?|apps|workloads?|software|environments?|deployments?|services)\b"],
	# Lookbehinds skip "cutting-edge AI" and similar
	"edge": [r"(?<!cutting )(?<!cutting-)(?<!leading )(?<!leading-)(?<!bleeding )(?<!bleeding-)(?<!competitive )\bedge[- ](computing|ai|devices?|cloud|servers?|nodes?|inference|data cent(er|re)s?|analytics|gateways?|infrastructure|platforms?|deployments?|locations?|sites?|networks?|intelligence)\b",
		r"\bedge-to-cloud\b", r"\b(intelligent|network|far|enterprise|industrial) edge\b", r"\bmulti-access edge\b"],
	# Bare "no code" is mostly coupon text ("no code needed")
	"low_code": [r"\blow[- ]code\b", r"\bno-code\b", r"\bcitizen developers?\b"],
	# RPA only beside a software word; bare it is also a real-estate designation, firm initials and "remote parking assist"
	"rpa": [r"robotic process automation", r"(?-i:\bRPA\b)[- ](bots?|robots?|software|platforms?|solutions?|tools?|vendors?|technolog(y|ies)|implementations?|deployments?|developers?|products?|capabilit(y|ies)|market|services|providers?|programs?|adoption|projects?|workflows?|processes|automation)\b",
		r"(?-i:\b(AI|ML|OCR|BPM|IDP|NLP) ?(and|&|/|,) ?RPA\b|\bRPA ?(and|&|/) ?(AI|ML|OCR|BPM|IDP)\b)", r"\buipath\b", r"\bautomation anywhere\b", r"\bblue prism\b"],
	"digital_twin": [r"\bdigital[- ]twins?\b"],
	# API is also the active pharmaceutical ingredient and the American Petroleum Institute, so only software contexts count
	"api": [r"application programming interfaces?", r"\b(rest(ful)?|open|public|web|graphql) apis?\b", r"\bgraphql\b", r"\bwebhooks?\b",
		r"(?-i:\bAPIs?\b)[- ](integrations?|management|gateways?|platforms?|access|economy|security|first|calls?|keys?|endpoints?|documentation|developers?|based|driven|connect\w*|ecosystems?|marketplace|library|libraries|testing)\b",
		r"\b(via|through|using) (an |our |the |its |a )?(?-i:APIs?)\b", r"(?-i:\bAPIs?\b) ?(and|&|/) ?(?-i:SDKs?)\b|(?-i:\bSDKs?\b) ?(and|&|/) ?(?-i:APIs?)\b"],
	"zero_trust": [r"\bzero[- ]trust\b"],
	"ransomware": [r"ransomware"],
	# Identification only; biometric data from fitness trackers and workplace "biometric screenings" are health measurements
	"biometrics": [r"\b(behaviou?ral|voice|facial|face|fingerprint|finger[- ]vein|multi-?modal|iris|palm|physical) biometrics?\b",
		r"\bbiometric(ally)?[- ](authentication|identification|identity|identities|verification|security|access|log-?ins?|sign-?ins?|payments?|cards?|atms?|locks?|enrol?ments?|templates?|matching|recognition|scanners?|scanning|readers?|passports?|ids?|boarding|privacy|unlock\w*|protected|technolog(y|ies)|tech|solutions?|systems?|devices?|identifiers?|check-?ins?|time clocks?|entry|exit|surveillance|databases?|companies|company|industry|market|vendors?|software|sensors?|encryption|wallets?)\b",
		r"\bbiometrics (company|companies|industry|market|technology|provider|solutions?|platform)\b",
		r"\b(facial|face) recognition\b", r"\bface id\b", r"\btouch id\b",
		r"\bfingerprint (sensors?|readers?|scanners?|scanning|recognition|authentication|unlock\w*|identification|id)\b", r"\biris (scan\w*|recognition)\b", r"\bpalm[- ]vein\b", r"\bliveness detection\b"],
	# Alexa, Siri and Bixby only in product contexts; all three are also names
	"voice_assistant": [r"\bamazon alexa\b|\balexa[- ](enabled|skills?|built-in|devices?|app|compatible|integration|voice|powered)\b|\b(with|via|works with|ask|using|on) alexa\b",
		r"\bgoogle assistant\b", r"\bapple'?s? siri\b|\bhey siri\b|\bsiri (shortcuts|voice|integration)\b|\b(with|via|using|ask) siri\b",
		r"\bvoice[- ]assistants?\b", r"(?<!game consoles, )\bsmart speakers?\b", r"\bvoice[- ](activated|enabled|controlled)\b", r"\bvoice control\b",
		r"\bamazon echo\b|\becho (dot|show|studio|auto)\b", r"\bgoogle home\b|\bnest (hub|mini)\b", r"\bhomepod\b", r"\bcortana\b", r"\bsamsung bixby\b|\bbixby (voice|assistant|vision|routines)\b"],
	# Only the platforms and their business; "follow us on social media" and campaign boilerplate do not count
	"social_media": [r"\bsocial media (platforms?|apps?|networks?|companies|company|giants?|sites?|websites?|services?|management|analytics|monitoring|listening|intelligence|advertising|ads|influencers?|creators?|tools?|start-?ups?|features?|integration|data|algorithms?|users|addiction|usage|industry|ecosystem|marketing)\b",
		r"\bsocial network(ing)? (sites?|websites?|apps?|platforms?|services?|companies|company|giants?)\b", r"\bsocial networking\b(?! (events?|hours?|receptions?|opportunit\w+|sessions?|breaks?|luncheons?|mixers?|lunch|dinner|breakfast))"],
	# HTML5 skips URL parameters ("ver=html5")
	"html5": [r"(?<![=/])\bhtml ?5\b"],
	# Lookbehind skips Quantum Corporation's boilerplate ("About Quantum Quantum technology, software ..."); "Quantum software" is mostly a product name
	"quantum": [r"(?<!about quantum )\bquantum[- ](comput\w+|processors?|annealing|annealers?|cryptography|sensing|sensors?|networking|networks?|key distribution|chips?|hardware|algorithms?|advantage|supremacy|technolog(y|ies)|internet|error correction|bits?|machine learning|simulat\w+)\b",
		r"\bpost-quantum\b", r"\bquantum-(safe|resistant|secure|ready)\b", r"\bqubits?\b"],
	# connectivity and hardware
	# 5G and 4G skip gram weights ("5g of protein"); "5G WiFi" is the 5 GHz band
	"5g": [r"(?<![\d.,$])\b5g\b(?! (of|protein|sugars?|fat|fiber|fibre|carbs?|net carbs)\b| ?wi-?fi)", r"\bfifth[- ]generation (wireless|mobile|cellular|networks?)\b"],
	# LTE skips long-term extension studies in drug trials
	"4g_lte": [r"(?<![\d.,$])(?<!minus )\b4g\b(?! (of|protein|sugars?|fat|fiber|fibre|carbs?|net carbs)\b)", r"(?<!extension \()(?<!extensions \()(?<!extension study \()(?-i:\b(Vo)?LTE\b)", r"\blong[- ]term evolution\b"],
	"wifi6": [r"\bwi-?fi ?(6e?|7)\b(?! ?(months|days|hours|years|times|ghz))", r"\b802\.11(ax|be)\b"],
	"usb_c": [r"\busb[- ]c\b", r"\busb type-?c\b", r"\btype-c\b", r"\busb ?4\b"],
	"wireless_charging": [r"(?<!verizon )\bwireless(ly)?[- ]charg(ing|ers?|es|ed)\b", r"\b(inductive|qi) charg(ing|ers?)\b", r"(?-i:\bQi2?\b)[- ](wireless|certified|enabled|compatible|standard)\b", r"\bmagsafe\b", r"\bwireless power\b"],
	# 4K and 8K only with a video word; bare they are mostly thousands ("4K run", "raised $8K")
	"uhd_4k": [r"(?<![\d.,$])\b[48]k\b[- ]?(ultra|uhd|hdr|resolution|video|displays?|tvs?|televisions?|monitors?|cameras?|projectors?|projection|content|streaming|blu-ray|gaming|imaging|sensors?|oled|qled|lcd|led|screens?|panels?|camcorders?|channels?|broadcasts?|broadcasting|footage|recording|capture|playback|upscaling|60|120|hdmi|smart|cinema)\b",
		r"\bultra[- ]hd\b", r"\bultra[- ]high[- ]definition\b", r"(?<!density \()(?-i:\bUHD\b)", r"\b2160p\b", r"\bin (stunning |native )?[48]k\b"],
	# OLED skips Universal Display's ticker
	"oled": [r"(?<!nasdaq: )(?<!nasdaq:)\b(am|p|w)?oled\b", r"organic light[- ]emitting"],
	"led_lighting": [r"(?-i:\bLED\b)[- ](lighting|lamps?|bulbs?|light bulbs?|fixtures?|luminaires?|streetlights?|street ?lights?|grow lights?|downlights?|troffers?|retrofits?|high bays?|flood ?lights?|tubes?)\b",
		r"(?-i:\bLED\b) lights\b", r"\bsolid[- ]state lighting\b"],
	# Drones skip a repair-shop boilerplate list; bare UAS is also Inspire's upper airway stimulation, so only sUAS and counter-UAS count
	"drones": [r"(?<!smart speakers, )(?<!smart speakers, and )\bdrones?\b", r"\bunmanned aerial\b", r"\bunmanned aircraft\b", r"(?-i:\bs?UAVs?\b|\bsUAS\b|\bC-UAS\b)|\bcounter-uas\b", r"\bquadcopters?\b"],
	# Robotic process automation is software (rpa)
	"robotics": [r"\brobots?\b(?! & pencils| spirits)", r"\brobotics?\b(?! process automation)", r"\bcobots?\b", r"\bhumanoids?\b"],
	"lidar": [r"\blidar\b"],
	"gpu": [r"(?-i:\bGPUs?\b)", r"\bgraphics processing units?\b", r"\bgraphics cards?\b", r"\bgeforce\b", r"\bradeon\b"],
	# mobility and energy
	# EV skips EV SSL certificates, enterprise value ratios, EV Group, CDMA EV-DO, Eaton Vance's ticker and trial names ("FREEDOM-EV")
	"ev": [r"\belectric[- ]vehicles?\b", r"(?<!nyse: )(?-i:(?<![\w.&/-])EVs?\b)(?! ?(ssl|certificates?|group|/ ?ebitda|/ ?sales|/ ?revenue|/ ?ebit)\b|-do\b)", r"\bbattery[- ]electric\b", r"\bplug-in (hybrids?|electric)\b",
		r"\belectric (cars?|trucks?|suvs?|buses|bus|pickups?|motorcycles?|vans?|fleets?|mobility|powertrains?)\b", r"\bzero[- ]emissions? (vehicles?|trucks?|buses|cars?)\b"],
	# Charging stations for phones, electronics, Qi pads, drones and robot vacuums are not EV charging
	"ev_charging": [r"(?-i:\bEV\b) ?charg(ing|ers?|e points?)\b", r"\belectric vehicle charg(ing|ers?)\b", r"(?<!phone )(?<!mobile )(?<!device )(?<!usb )(?<!qi )(?<!drone )(?<!wireless )(?<!his )(?<!its )(?<!self-)(?<!electronics )(?<!desktop )\bcharging stations?\b",
		r"\bdc fast[- ]charg", r"\bfast[- ]charg(ing|er) (stations?|network|infrastructure|hubs?|sites?|plazas?|corridors?)\b", r"\bcharging (infrastructure|networks?)\b", r"\bchargepoint\b", r"\bcharge points?\b"],
	"micromobility": [r"\bmicro-?mobility\b", r"\be-?bikes?\b", r"\belectric (bikes?|bicycles?|scooters?|skateboards?)\b", r"\be-scooters?\b"],
	# H2O.ai's "Driverless AI" is a machine-learning product
	"autonomous_driving": [r"\bautonomous (vehicles?|driving|trucks?|trucking|cars?|shuttles?|buses|mobility)\b", r"\bself-driving\b", r"\bdriverless\b(?! ai)", r"\bdriver[- ]assist(ance)?\b",
		r"(?-i:\bADAS\b)", r"\brobo-?taxis?\b", r"\bautomated driving\b", r"\bwaymo\b"],
	# energy_storage_broad adds lithium-ion, which is mostly a battery spec in consumer products
	"energy_storage_broad": ENERGY_STORAGE + [r"\blithium[- ]ion\b", r"\bli-ion\b", r"\blifepo4\b"],
	"energy_storage": ENERGY_STORAGE,
	# Solar skips astronomy and Caterpillar's Solar Turbines
	"solar": [r"(?<!the )\bsolar\b(?! (system|eclipses?|flares?|winds?|storms?|cycle|radiation|turbines|orbiter|plexus|physics|year|activity|observator\w*|probe|mass))", r"\bphotovoltaics?\b"],
	# Hydrogen skips peroxide, chemistry, sulfide gas and drinking water
	"hydrogen": [r"(?<!power of )(?<!carbon and )\bhydrogen\b(?! (peroxide|sulfide|sulphide|cyanide|chloride|fluoride|bonds?|bonding|breath|water|atoms?|ions?|bomb))(?!-(rich|infused) water)", r"\bfuel[- ]cells?\b"],
	"heat_pump": [r"\bheat[- ]pumps?\b"],
	# health and bio
	# "Virtual Healthcare Conference" is an investor conference; Santa holds virtual visits too
	"telehealth": [r"\btele-?health\b", r"\btele-?medicine\b", r"\bvirtual (care|visits?|clinics?|doctors?|consultations?|primary care)\b(?! with santa)", r"\bvirtual health ?care\b(?! conference)", r"\bremote patient monitoring\b",
		r"\btele-?(psychiatry|therapy|pharmacy|stroke|dentistry|dermatology|rehabilitation|consultations?)\b"],
	# Case-sensitive mRNA skips Moderna's ticker
	"mrna": [r"(?-i:\bmRNA\b)"],
	"gene_cell_therapy": [r"\bcrispr\b", r"\bgene[- ]edit(ing|ed)\b", r"\bgene[- ]therap(y|ies)\b", r"\bcell[- ]therap(y|ies)\b", r"(?-i:\bCAR[- ](T|NK)\b)", r"\b(base|prime) editing\b"],
	"glp1": [r"\bglp-?1\b", r"\bsemaglutide\b", r"\btirzepatide\b", r"\bliraglutide\b", r"\bdulaglutide\b", r"\bozempic\b", r"\bwegovy\b", r"\bmounjaro\b", r"\bzepbound\b", r"\bsaxenda\b", r"\btrulicity\b", r"\bvictoza\b", r"\bretatrutide\b", r"\borforglipron\b"],
	# NGS skips the Natural Gas Services ticker and the Nasdaq Global Select tier ("NASDAQ NGS: PLUS")
	"ngs": [r"\bnext[- ]gen(eration)? sequencing\b", r"(?<!nyse: )(?<!nasdaq )(?-i:\bNGS\b)(?!:)", r"\bwhole[- ](genome|exome) sequencing\b", r"\b(genome|exome|genomic|dna|rna|single-cell|long-read|high-throughput) sequencing\b", r"\bliquid biops(y|ies)\b"],
	# Non-technology contrast: any mention of COVID-19 (covid_broad) and its tests, vaccines, treatments and protective products (covid)
	"covid_broad": COVID + [r"\bcovid(-19)?\b", r"\bcoronavirus\b"],
	"covid": COVID,
	# finance and commerce
	"bnpl": [r"\bbuy now,? pay later\b", r"(?-i:\bBNPL\b)", r"\bklarna\b", r"\bafterpay\b", r"\bsezzle\b", r"\bclearpay\b"],
	"mobile_payments": [r"\bmobile (payments?|wallets?|pay)\b", r"\bdigital wallets?\b", r"\bapple pay\b", r"\bgoogle (pay|wallet)\b", r"\bsamsung pay\b", r"\bandroid pay\b",
		r"\bcontactless payments?\b", r"\btap[- ]to[- ]pay\b", r"\bnfc payments?\b", r"\bvenmo\b", r"(?-i:\bCash App\b)"],
	# QR codes only as a technology; "scan the QR code" is mostly a link to more content. "Touchless invoice processing" is back-office automation
	"contactless": [r"\b(contactless|touch-?less)\b(?! (invoic\w*|processing|claims|accounts payable|automation))", r"\bqr[- ]codes?[- ](menus?|ordering|payments?|pay|scanning|scanners?|readers?|technology|tickets?|ticketing|check-?ins?|based|enabled|solutions?|generator|platform)\b"],
	# Non-technology contrast
	"etf": [r"(?-i:\bETFs?\b)", r"\bexchange[- ]traded funds?\b"],
	# Non-technology contrast; skips the financing sense (subscription receipts, agreements, rights offerings)
	"subscription": [r"(?<!share )(?<!rights )\bsubscriptions?\b(?! (receipts?|agreements?|rights?|price|proceeds|period|amount|offering|results?|forms?|privilege|process|and community|for (its |the )?(shares|units|private placement)))"],
	# consumer product trends
	# Non-technology contrast; CBD skips central business districts and THC the Tenet Healthcare ticker
	"cbd": [r"(?<!the )(?-i:\bCBD\b)", r"\bcannabidiol\b", r"\bhemp\b", r"\bcannabis\b", r"(?<!nyse: )(?-i:\bTHC\b)"],
	# Non-technology contrast
	"plant_based": [r"\bplant[- ]based\b", r"\bvegan\b"],
}
EXTRA_PARENT = {"energy_storage": "energy_storage_broad", "covid": "covid_broad"}
NON_TECH = {"covid_broad", "covid", "etf", "subscription", "cbd", "plant_based"}
EXTRA_COMBINED = {s: re.compile("|".join(terms), re.I) for s, terms in EXTRA_SERIES.items()}
EXTRA_TERMS = {s: [(t, re.compile(t, re.I)) for t in terms] for s, terms in EXTRA_SERIES.items()}

MARKET_REPORT_HEADER = r"market (size|share|report|research|analysis|forecast|outlook|trends|growth|to (reach|grow|witness|surpass|hit|be worth))|\bcagr\b|\bforecast (period|to 20)|market (is|will) (expected|projected|anticipated|estimated)"
ANALYST_FIRMS = re.compile(r"^/news/(frost-%26(amp%3b)?-sullivan|idtechex|dell%27oro-group|abi-research|parks-associates|strategy-analytics|omdia|qks-group|forrester|lux-research|mintel|counterpoint|gartner|juniper-research|smartech-(analysis|markets-publishing))")

def match(d, extra=False):
	"""English flag and matched terms per series for one release; runs in the worker pool.

	With extra, the hits also cover EXTRA_SERIES.
	"""
	lede = d.pop("lede")
	lede = re.sub(r"\S*$", "", lede) if len(lede) > 1000 else lede
	text = re.sub(r"\s+", " ", (d.get("header") or "") + " " + lede).strip()
	english = len(re.findall(r" (the|and|of|to) ", text.lower())) >= 4
	combined, terms, parent = (COMBINED | EXTRA_COMBINED, TERMS | EXTRA_TERMS, PARENT | EXTRA_PARENT) if extra else (COMBINED, TERMS, PARENT)
	hits = {}
	for s, rx in combined.items():
		if english and (s not in parent or parent[s] in hits) and rx.search(text):
			hits[s] = [t for t, r in terms[s] if r.search(text)]
	return d, english, hits
