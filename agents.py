# PFE Hunter: 4 agents (hunt, tailor, apply, inbox) sharing one SQLite DB.
# Usage: python agents.py hunt|tailor|apply|inbox|all|selftest
import os, re, sys, json, time, socket, sqlite3, smtplib, imaplib, email, subprocess, html as htmlmod, datetime as dt
from email.message import EmailMessage
from email.header import decode_header, make_header
from email.utils import parseaddr
from urllib.parse import quote
import requests
from lxml import html

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf8"))
if not os.path.exists(os.path.join(HERE, "profile.json")):
    sys.exit("profile.json missing: copy profile.example.json to profile.json and fill it in (see README).")
P = json.load(open(os.path.join(HERE, "profile.json"), encoding="utf8"))  # personal data, never pushed
CFG["email"], CFG["my_skills"] = P["email"], P["my_skills"]
L = P["letter"]
DB = os.path.join(HERE, "pfe.db")
OUTDIR = os.path.join(HERE, "candidatures")
CVDIR = P.get("cv_dir") or ""  # empty = built-in cv_builder.py renders the "cv" section of profile.json
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
      "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # scheduled runs stay invisible
BOARD_DOMAINS = ("keejob", "tanitjobs", "linkedin", "example", "sentry", "wixpress", "w3.org", "schema.org", "tunisietravail",
                 "stage.tn", "jobup", "jobcloud", "arbeitnow", "ma-societe", "email.com", "domain.", "duckduckgo", "noreply", "no-reply")

# ---------------------------------------------------------------- keyword vocabulary
# key: (fr label, en label, regex, unused flag). Keys listed in config "my_skills" are skills the user really has;
# the others exist so offers needing them score lower (honest match, no keyword stuffing).
V = {
 "lean": ("Lean Manufacturing", "Lean Manufacturing", r"\blean\b", 0),
 "ac": ("amélioration continue", "continuous improvement", r"am[ée]lioration continue|continuous improvement|excellence op[ée]rationnelle|operational excellence|(?-i:\bCI\b) (intern|engineer|specialist|project|lead)", 0),
 "5s": ("5S", "5S", r"(?-i:\b5S\b)", 1),
 "kaizen": ("Kaizen", "Kaizen", r"kaizen", 0),
 "dmaic": ("DMAIC", "DMAIC", r"\bDMAIC\b", 1),
 "vsm": ("VSM (cartographie des flux)", "Value Stream Mapping (VSM)", r"\bVSM\b|value stream|cartographie des flux", 0),
 "prod": ("gestion de production", "production management", r"gestion de (la )?production|production management|planification de (la )?production|production planning|pilotage de (la )?production|manufacturing (intern|engineer|operations)|production (intern|engineer)|ing[ée]nieur(e)? (de )?production|stagiaire production", 0),
 "methodes": ("méthodes industrielles", "industrial methods", r"m[ée]thodes industrielles|bureau des m[ée]thodes|ing[ée]nieur m[ée]thodes|industrial methods|manufacturing engineering|industriali[sz]ation|process engineer", 0),
 "ordo": ("ordonnancement", "scheduling", r"ordonnancement|scheduling", 0),
 "qualite": ("gestion de la qualité", "quality management", r"gestion de la qualit|management de la qualit|quality management", 0),
 "kpi": ("indicateurs de performance (KPI, TRS)", "performance indicators (KPI, OEE)", r"\bKPIs?\b|indicateurs? de performance|performance indicators?|(?-i:\bTRS\b)|\bOEE\b", 1),
 "reporting": ("reporting", "reporting", r"reporting", 0),
 "plan_action": ("suivi du plan d'action", "action plan follow-up", r"plans? d.actions?|action plans?", 0),
 "flux": ("analyse des flux de production", "production flow analysis", r"flux de production|production flows?|flux physiques", 0),
 "gi": ("génie industriel", "industrial engineering", r"g[ée]nie industriel|industrial engineering|\bOGI\b", 0),
 "em": ("génie électromécanique", "electromechanical engineering", r"[ée]lectrom[ée]cani|electromechanical", 0),
 "maint": ("maintenance industrielle", "industrial maintenance", r"\bmaintenance\b", 0),
 "maint_prev": ("maintenance préventive et corrective", "preventive and corrective maintenance", r"maintenance (pr[ée]ventive|corrective|curative)|(preventive|corrective) maintenance", 0),
 "diag": ("diagnostic de pannes", "troubleshooting", r"diagnostic|troubleshoot|d[ée]pannage", 0),
 "moteurs": ("moteurs électriques", "electric motors", r"moteurs? [ée]lectriques?|electric(al)? motors?", 0),
 "elec": ("installations électriques BT/HT", "LV/HV electrical installations", r"installations? [ée]lectriques?|electrical installations?|[ée]lectrotechni|basse tension|haute tension", 0),
 "tia": ("Siemens TIA Portal (notions)", "Siemens TIA Portal (basics)", r"TIA Portal|\bSiemens S7|\bS7-1[25]00", 0),
 "grafcet": ("Grafcet", "Grafcet", r"grafcet", 0),
 "sap": ("SAP PP (notions)", "SAP PP (basics)", r"(?-i:\bSAP\b)", 1),
 "erp": ("ERP", "ERP", r"\bERP\b", 1),
 "mes": ("MES", "MES", r"(?-i:\bMES\b)", 1),
 "solidworks": ("SolidWorks", "SolidWorks", r"solidworks|solid works", 0),
 "autocad": ("AutoCAD Electrical", "AutoCAD Electrical", r"autocad", 0),
 "altium": ("Altium Designer", "Altium Designer", r"altium", 0),
 "psim": ("PSIM", "PSIM", r"\bPSIM\b", 1),
 "matlab": ("MATLAB", "MATLAB", r"matlab|simulink", 0),
 "python": ("Python", "Python", r"python", 0),
 "c": ("langage C", "C programming", r"\blangage C\b|\bC language\b|\bC/C\+\+|\bC programming", 0),
 "arduino": ("Arduino", "Arduino", r"arduino", 0),
 "pcb": ("conception de PCB", "PCB design", r"\bPCB\b|circuits? imprim", 0),
 "embarque": ("systèmes embarqués", "embedded systems", r"syst[èe]mes? embarqu|embedded", 0),
 "cao": ("CAO", "CAD", r"(?-i:\bCAO\b|\bCAD\b)|conception m[ée]canique|mechanical design", 1),
 "powerbi": ("Power BI", "Power BI", r"power ?bi", 0),
 "excel": ("Excel", "Excel", r"\bexcel\b", 0),
 "office": ("Microsoft Office (Excel, PowerPoint)", "Microsoft Office (Excel, PowerPoint)", r"powerpoint|pack office|ms office|microsoft office|outils bureautiques|bureautique", 0),
 "ia": ("intelligence artificielle (agents IA)", "artificial intelligence (AI agents)", r"intelligence artificielle|artificial intelligence|(?-i:\bIA\b|\bAI\b)|agents? IA|AI agents?", 1),
 "llm": ("LLM, prompt engineering", "LLM, prompt engineering", r"\bLLMs?\b|prompt engineering|generative AI|IA g[ée]n[ée]rative|GenAI", 1),
 "automation": ("automatisation de workflows (n8n)", "workflow automation (n8n)", r"\bn8n\b|automatisation des processus|workflow automation|automatisation de workflows|process automation|(?-i:\bRPA\b)", 1),
 "docker": ("Docker", "Docker", r"docker", 0),
 "api": ("intégration d'API", "API integration", r"(?-i:\bAPIs?\b)", 1),
 "dashboard": ("tableaux de bord", "dashboards", r"tableaux? de bord|dashboards?", 0),
 "cnc": ("usinage CNC", "CNC machining", r"\bCNC\b|usinage|machining", 1),
 "soudure": ("soudure", "welding", r"soudure|welding", 0),
 "3d": ("impression 3D", "3D printing", r"impression 3D|3D print|fabrication additive", 0),
 "gestion_projet": ("gestion de projet", "project management", r"gestion de projets?|project management|management de projets?|conduite de projets?", 0),
 "entrepreneuriat": ("entrepreneuriat", "entrepreneurship", r"entrepreneur|startup|start-up", 0),
 "energie": ("énergie solaire (PVsyst)", "solar energy (PVsyst)", r"pvsyst|photovolta|solar", 0),
 "autonomie": ("autonomie", "autonomy", r"autonom", 0),
 "rigueur": ("rigueur", "rigor", r"rigueur|rigoureu|rigor", 0),
 "analyse": ("esprit d'analyse", "analytical thinking", r"esprit d.analyse|sens de l.analyse|capacit[ée]s? d.analyse|analytical", 0),
 "equipe": ("travail en équipe", "teamwork", r"travail (en |d.)[ée]quipe|esprit d.[ée]quipe|teamwork|team player|team spirit", 0),
 "communication": ("communication", "communication", r"communica", 0),
 "leadership": ("leadership", "leadership", r"leadership|f[ée]d[ée]rer", 0),
 "organisation": ("sens de l'organisation", "organizational skills", r"sens de l.organisation|organisationnel|organizational skills|well.organized", 0),
 "terrain": ("goût du terrain", "hands-on approach", r"go[uû]t du terrain|sur le terrain|hands-on|shop floor", 0),
 "formation_eq": ("former les équipes", "training teams", r"former les [ée]quipes|formation des op[ée]rateurs|train(ing)? (the )?(teams|operators)", 0),
 "anglais": ("anglais courant", "fluent English", r"anglais|english", 0),
 "francais": ("français courant", "fluent French", r"fran[cç]ais|french", 0),
 "arabe": ("arabe", "Arabic", r"arabe|arabic", 0),
 # skills the base CV does NOT claim: an offer needing them scores lower
 "six_sigma": ("Six Sigma", "Six Sigma", r"six sigma|green belt|black belt", 0),
 "amdec": ("AMDEC", "FMEA", r"\bAMDEC\b|\bFMEA\b|\bPFMEA\b", 1),
 "gmao": ("GMAO", "CMMS", r"\bGMAO\b|\bCMMS\b|maximo", 1),
 "supply": ("supply chain", "supply chain", r"supply chain|cha[iî]ne logistique|logistique|logistics", 0),
 "achats": ("achats", "procurement", r"\bachats?\b|procurement|purchasing", 0),
 "iso": ("normes ISO / IATF", "ISO / IATF standards", r"ISO ?9001|IATF|ISO ?14001|ISO ?45001", 1),
 "apqp": ("APQP / PPAP", "APQP / PPAP", r"\bAPQP\b|\bPPAP\b|\bMSP\b|\bSPC\b", 1),
 "hse": ("HSE", "HSE", r"\bHSE\b|\bQHSE\b", 1),
 "catia": ("CATIA", "CATIA", r"catia|creo\b|nx cad|inventor", 0),
 "fea": ("simulation éléments finis", "finite element analysis", r"ansys|abaqus|[ée]l[ée]ments finis|finite element|\bFEA\b|\bCFD\b", 1),
 "plc_prog": ("programmation automates / SCADA", "PLC programming / SCADA", r"\bSCADA\b|\bPLC\b|automates? programmables?|wincc|schneider|rockwell|codesys", 1),
 "labview": ("LabVIEW", "LabVIEW", r"labview", 0),
 "stm32": ("microcontrôleurs STM32 / RTOS", "STM32 / RTOS", r"stm32|\bRTOS\b|freertos|(?-i:\bARM\b)|cortex", 1),
 "fpga": ("FPGA / VHDL", "FPGA / VHDL", r"fpga|vhdl|verilog", 0),
 "linux": ("Linux embarqué", "embedded Linux", r"linux|yocto", 0),
 "cpp": ("C++", "C++", r"c\+\+", 0),
 "java": ("Java", "Java", r"\bjava\b|spring boot", 0),
 "web": ("développement web", "web development", r"javascript|typescript|react|angular|vue\.?js|node\.?js|\bphp\b|laravel|symfony|django|html", 0),
 "dotnet": (".NET / C#", ".NET / C#", r"\.net\b|c#|asp\.net", 0),
 "sql": ("SQL / bases de données", "SQL / databases", r"\bsql\b|mysql|postgres|oracle db|mongodb", 0),
 "ml": ("machine learning", "machine learning", r"machine learning|deep learning|tensorflow|pytorch|scikit|computer vision|vision par ordinateur|\bNLP\b", 0),
 "data": ("data science", "data science", r"data scien|data engineer|big data|spark|hadoop", 0),
 "cloud": ("cloud / DevOps", "cloud / DevOps", r"\baws\b|azure|\bgcp\b|kubernetes|devops|ci/cd|terraform", 0),
 "cyber": ("cybersécurité", "cybersecurity", r"cyber|s[ée]curit[ée] informatique|pentest", 0),
 "mobile": ("développement mobile", "mobile development", r"flutter|android|\bios\b|kotlin|swift|react native", 0),
 "marketing": ("marketing digital", "digital marketing", r"marketing digital|digital marketing|community manag|\bSEO\b|cr[ée]ation de contenu|content creat|plans? (de )?marketing|marketing plans?|(stagiaire|stage|intern(ship)?) marketing|marketing intern", 0),
 "commercial": ("commercial / vente", "sales", r"technico-commercial|ing[ée]nieur commercial|business develop|force de vente|t[ée]l[ée]vente|prospection|\bsales\b", 0),
 "finance": ("finance / comptabilité", "finance / accounting", r"comptab|accounting|audit financier|fiscalit|contr[ôo]le de gestion|financial analy", 0),
 "rh": ("ressources humaines", "human resources", r"ressources humaines|human resources|\bpaie\b|payroll", 0),
 "design": ("design graphique", "graphic design", r"design graphique|graphic design|photoshop|illustrator|figma|\bUI/UX\b|\bUX\b", 0),
 "civil": ("génie civil / BTP", "civil engineering", r"g[ée]nie civil|\bBTP\b|civil engineering|revit|b[ée]ton", 0),
 "chimie": ("chimie / procédés", "chemistry / process", r"chimi(e|que)|chemical engineering|chemistry|p[ée]trochimi|biotech", 0),
 "telecom": ("télécoms / réseaux", "telecom / networks", r"ing[ée]nieur t[ée]l[ée]com|t[ée]l[ée]communications? (engineering|networks?)|r[ée]seaux (informatiques|t[ée]l[ée]coms?)|\bcisco\b|\bCCNA\b", 0),
 "allemand": ("allemand", "German", r"(langues?|parl|niveau|ma[iî]tris|anglais et)[^.\n]{0,30}allemand|allemand (courant|requis|souhait|appr[ée]ci|indispensable|exig|serait|obligatoire)|german (is|skills|speaking|language|fluency|required|a plus)|(fluent|speak|proficien|knowledge of)[^.\n]{0,20}german|deutschkenntnisse|deutsch(-| und| sprache)", 0),
}
SOFT = {"autonomie", "rigueur", "analyse", "equipe", "communication", "leadership", "organisation", "terrain",
        "anglais", "francais", "arabe"}
RX = {k: re.compile(v[2], re.I) for k, v in V.items()}  # exact-case acronyms use (?-i:...)

# Evidence paragraphs for the motivation letter (profile.json "evidence"): facts from the CV only.
EVIDENCE = [(set(e["keys"]), e["fr"], e["en"]) for e in P["evidence"]]


def terms_in(text):
    return {k for k, r in RX.items() if r.search(text or "")}


# tools every field asks for: they can't make an offer "in your field" on their own (banking asks for Excel too)
GENERIC = {"excel", "office", "powerbi", "python", "sap", "erp", "kpi", "reporting", "dashboard", "api", "docker", "ia",
           "llm", "automation", "gestion_projet", "entrepreneuriat", "plan_action", "3d", "c", "formation_eq", "sql", "data", "web"}
# offers a student on a PFE agreement can't take: work-study contracts, vocational / 2-year degrees
SKIP_RX = re.compile(r"\balternance\b|contrat d.apprentissage|en apprentissage|\bapprentie?s?\b|work[- ]study|2[- ]*year degree|\bausbildung\b|\bMBO\b|\bduale?s? studium|(?-i:\bDEC\b)", re.I)
LANG_WORDS = {"de": "und der die das wir sie mit für ist werden ihre eine bei auf zu den", "nl": "het een van wij jij zijn voor met ons onze wordt bij als ook naar",
              "it": "il della per con sono che una gli nel alla delle questo", "es": "el los las del para con una por que nuestro somos como",
              "fr": "le la les des pour avec une nous vous est dans sur que", "en": "the and for with you our are will your this that from"}
LANG_KEY = {"de": "allemand", "nl": "neerlandais", "it": "italien", "es": "espagnol"}


def offer_lang(text):
    words = re.findall(r"[a-zäöüßàèéìòù]+", text.lower())
    n = {l: sum(1 for w in words if w in set(ws.split())) for l, ws in LANG_WORDS.items()}
    best = max(n, key=n.get)
    return best if n[best] >= 12 else ""


def score(text):
    """Return (match %, matched keys, missing keys) of an offer against the user's real skills."""
    found = terms_in(text)
    mine = set(CFG["my_skills"])
    hard = found - SOFT
    lang = offer_lang(text)
    core = (found & mine) - SOFT - GENERIC
    in_title = core & terms_in(text.split("\n", 1)[0])  # callers pass title first
    if len(hard) < 2 or not (len(core) >= 2 or in_title) or SKIP_RX.search(text) \
            or (lang in LANG_KEY and LANG_KEY[lang] not in mine):
        # not enough of the user's own field, a contract a PFE student can't sign, or written in a language they don't speak
        return 0.0, sorted(found & mine), sorted(found - mine)
    # hard skills weigh 3, soft skills 1, so "rigueur" can't carry an unrelated offer
    w = lambda ks: sum(1 if k in SOFT else 3 for k in ks)
    return round(100 * w(found & mine) / w(found), 1), sorted(found & mine), sorted(found - mine)


# ---------------------------------------------------------------- db
def db():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS offers(id INTEGER PRIMARY KEY, key TEXT UNIQUE, source TEXT, url TEXT, title TEXT,
      company TEXT, location TEXT, country TEXT, posted TEXT, description TEXT, email TEXT, lang TEXT,
      match REAL, ats REAL, matched TEXT, missing TEXT, status TEXT DEFAULT 'new', folder TEXT,
      applied_at TEXT, note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, offer_id INTEGER, kind TEXT, when_dt TEXT,
      subject TEXT, sender TEXT, msg_id TEXT UNIQUE, snippet TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, agent TEXT, started TEXT, finished TEXT, summary TEXT);
    CREATE TABLE IF NOT EXISTS companies(name TEXT PRIMARY KEY, domain TEXT, email TEXT, checked TEXT);
    """)
    for col in ("events ADD COLUMN reminded INTEGER DEFAULT 0", "offers ADD COLUMN email_src TEXT"):
        try: c.execute("ALTER TABLE " + col)
        except sqlite3.OperationalError: pass  # column already there
    return c


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    line = f"[{now()}] {msg}"
    print(line, flush=True)
    with open(os.path.join(HERE, "agents.log"), "a", encoding="utf8") as f:
        f.write(line + "\n")


def secret(name):
    p = os.path.join(HERE, "secrets.json")
    s = json.load(open(p, encoding="utf8")) if os.path.exists(p) else {}
    return os.environ.get(name) or s.get(name, "")


BLOCKED = set()  # hosts that answered 429 this run: skipped until the next run


def get(url):
    host = url.split("/")[2]
    if host in BLOCKED: return ""
    for attempt in range(2):
        try:
            r = requests.get(url, headers=UA, timeout=25)
            if r.status_code == 429:
                if attempt: BLOCKED.add(host); log(f"hunter: {host} is rate-limiting, skipped until next run")
                time.sleep(30); continue
            return r.text if r.ok else ""
        except requests.RequestException:
            time.sleep(5)
    return ""


def text_of(node_list):
    return re.sub(r"\s+\n", "\n", "\n".join(n.text_content() for n in node_list)).strip()


def find_email(t):
    # domain labels must be lowercase as written: "x@pmw.ch.Du bist" is x@pmw.ch followed by a German sentence
    for m in re.findall(r"[\w.+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,6}(?![a-z0-9-])", t or ""):  # a capital right after = next sentence glued on
        m = m.strip(".").lower()
        if not any(b in m for b in BOARD_DOMAINS) and not m.endswith((".png", ".jpg", ".gif", ".webp")) \
                and not re.search(r"accommodation|privacy|fraud|dpo|gdpr|rgpd|noreply|no-reply|press", m):
            return m
    return ""


def lang_of(t):
    t = " " + (t or "").lower() + " "
    en = sum(t.count(w) for w in (" the ", " and ", " with ", " you ", " your ", " will "))
    fr = sum(t.count(w) for w in (" le ", " la ", " les ", " et ", " vous ", " des ", " une "))
    return "en" if en > fr else "fr"


# ---------------------------------------------------------------- agent 1: hunter
def li_search(q, loc):
    out = []
    for start in ((0, 25) if loc == "Tunisia" else (0,)):
        page = get("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords="
                   f"{quote(q)}&location={quote(loc)}&f_TPR=r2592000&f_E=1%2C2&start={start}")
        if not page: break
        d = html.fromstring(page)
        cards = d.xpath('//div[contains(@class,"base-card")]')
        for c in cards:
            urn = c.get("data-entity-urn", "")
            jid = urn.rsplit(":", 1)[-1]
            if not jid.isdigit(): continue
            g = lambda xp: (c.xpath(xp) or [None])[0]
            title, comp, place = g('.//h3'), g('.//h4'), g('.//span[contains(@class,"job-search-card__location")]')
            when = g('.//time')
            out.append(dict(key="li:" + jid, source="LinkedIn", url=f"https://www.linkedin.com/jobs/view/{jid}",
                            title=title.text_content().strip() if title is not None else "",
                            company=comp.text_content().strip() if comp is not None else "",
                            location=place.text_content().strip() if place is not None else loc,
                            country=loc, posted=when.get("datetime", "") if when is not None else "", _id=jid))
        if len(cards) < 25: break
        time.sleep(1.5)
    return out


def li_detail(o):
    d = html.fromstring(get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{o['_id']}") or "<div/>")
    return text_of(d.xpath('//div[contains(@class,"show-more-less-html__markup")]'))


def tanit_search(q):
    d = html.fromstring(get(f"https://www.tanitjobs.com/jobs/?keywords={quote(q)}") or "<div/>")
    out, seen = [], set()
    for a in d.xpath('//a[contains(@href,"tanitjobs.com/job/")]'):
        u = a.get("href").split("?")[0]
        m = re.search(r"/job/(\d+)/", u)
        if not m or m.group(1) in seen: continue
        seen.add(m.group(1))
        out.append(dict(key="tanit:" + m.group(1), source="Tanitjobs", url=u, title=a.text_content().strip(),
                        company="", location="Tunisie", country="Tunisia", posted=""))
    return out


def tanit_detail(o):
    d = html.fromstring(get(o["url"]) or "<div/>")
    if not o["title"]:
        o["title"] = (d.xpath("//h1") or [html.fromstring("<h1/>")])[0].text_content().strip()
    comp = d.xpath('//a[contains(@href,"/companies/")]|//*[contains(@class,"company")]')
    if comp and not o["company"]: o["company"] = comp[0].text_content().strip()[:120]
    return text_of(d.xpath('//*[contains(@class,"details-body__content")]'))


def keejob_search(q):
    d = html.fromstring(get(f"https://www.keejob.com/offres-emploi/?keywords={quote(q)}") or "<div/>")
    out, seen = [], set()
    for a in d.xpath('//a[starts-with(@href,"/offres-emploi/")]'):
        m = re.match(r"/offres-emploi/(\d+)/", a.get("href"))
        if not m or m.group(1) in seen or not a.text_content().strip(): continue
        seen.add(m.group(1))
        out.append(dict(key="kee:" + m.group(1), source="Keejob", url="https://www.keejob.com" + a.get("href").split("?")[0],
                        title=a.text_content().strip(), company="", location="Tunisie", country="Tunisia", posted=""))
    return out


def keejob_detail(o):
    d = html.fromstring(get(o["url"]) or "<div/>")
    comp = d.xpath('//a[contains(@href,"/offres-emploi/entreprises/") and contains(@href,"?source=job")]')
    if comp and not o["company"]: o["company"] = comp[0].text_content().strip()[:120]
    return text_of(d.xpath('//div[contains(@class,"prose")]'))


# ---- extra sources (no account needed)
def page_text(url):
    """Title, main text and raw HTML of any offer page."""
    raw = get(url)
    if not raw: return "", "", ""
    d = html.fromstring(raw)
    for bad in d.xpath('//script|//style|//nav|//header|//footer|//noscript|//form'): bad.drop_tree()
    h = (d.xpath('//h1') or d.xpath('//title') or [None])[0]
    main = (d.xpath('//*[contains(@class,"job-description")]') or d.xpath('//article') or d.xpath('//main')
            or d.xpath('//body') or [d])
    return (h.text_content().strip() if h is not None else ""), text_of(main[:1])[:12000], raw


def jobposting(raw):
    """schema.org JobPosting embedded by most job pages (Google for Jobs format)."""
    for blk in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', raw or "", re.S):
        try: data = json.loads(blk.strip())
        except ValueError: continue
        for x in (data if isinstance(data, list) else data.get("@graph", [data])):
            if isinstance(x, dict) and x.get("@type") == "JobPosting":
                org = x.get("hiringOrganization") or {}
                return {"title": htmlmod.unescape(x.get("title") or ""), "company": org.get("name", "") if isinstance(org, dict) else "",
                        "desc": html.fromstring(x.get("description") or "<p/>").text_content()}
    return {}


def generic_detail(o):
    t, body, raw = page_text(o["url"])
    o["_raw"] = raw
    jp = jobposting(raw)
    o["title"] = o["title"] or jp.get("title") or t[:200]
    o["company"] = o["company"] or jp.get("company", "")
    return body if len(body) >= len(jp.get("desc", "")) else jp["desc"]


def tt_search(q):
    x = get(f"https://www.tunisietravail.net/search/{quote(q)}/feed/rss2/")
    out = []
    for it in re.findall(r"<item>.*?</item>", x, re.S):
        title = htmlmod.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", re.search(r"<title>(.*?)</title>", it, re.S).group(1))).strip()
        link = re.search(r"<link>(.*?)</link>", it, re.S).group(1).strip()
        m = re.search(r"-(\d+)/?$", link)
        cm = re.match(r"(.{2,60}?)\s+(recrute|offre|propose|lance|cherche)\b", title, re.I)
        out.append(dict(key="tt:" + (m.group(1) if m else link), source="TunisieTravail", url=link, title=title,
                        company=cm.group(1) if cm else "", location="Tunisie", country="Tunisia", posted=""))
    return out


def stagetn_search(page):
    t = get(f"https://stage.tn/offres-stage?page={page}")
    return [dict(key="stagetn:" + u.rsplit("/", 1)[-1], source="Stage.tn", url=u, title="", company="", location="Tunisie",
                 country="Tunisia", posted="") for u in dict.fromkeys(re.findall(r"https://stage\.tn/offres/[a-z0-9-]+", t))]


def jobup_search(q):
    t = get(f"https://www.jobup.ch/fr/emplois/?term={quote(q)}")
    return [dict(key="jobup:" + u.split("/")[-2], source="jobup.ch", url="https://www.jobup.ch" + u, title="", company="",
                 location="Suisse", country="Switzerland", posted="") for u in dict.fromkeys(re.findall(r"/fr/emplois/detail/[0-9a-f-]+/", t))]


def jobup_detail(o):
    body = generic_detail(o)
    m = re.search(r"<title>(.*?) - Offre d.emploi chez (.*?) - jobup", htmlmod.unescape(o.get("_raw", "")))
    if m: o["title"], o["company"] = m.group(1).strip(), m.group(2).strip()
    return body


def arbeitnow_search():
    out = []
    for page in (1, 2, 3):
        try: data = requests.get(f"https://www.arbeitnow.com/api/job-board-api?page={page}", headers=UA, timeout=25).json()["data"]
        except (requests.RequestException, ValueError, KeyError): break
        for j in data:
            out.append(dict(key="arbeitnow:" + j["slug"], source="Arbeitnow", url=j["url"], title=j["title"], company=j["company_name"],
                            location=j["location"], country="Germany", posted="",
                            _desc=html.fromstring(j["description"] or "<p/>").text_content()))
    return out


def web_search(q):
    """Whole-web search through DuckDuckGo: catches offers on company sites and small boards."""
    if "html.duckduckgo.com" in BLOCKED: return []
    try: r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=UA, timeout=25)
    except requests.RequestException: return []
    if r.status_code != 200:
        BLOCKED.add("html.duckduckgo.com"); return []
    out = []
    for h in re.findall(r'class="result__a" href="([^"]+)"', r.text):
        u = requests.utils.unquote(re.sub(r".*uddg=([^&]+).*", r"\1", h))
        if u.startswith("http") and not any(b in u for b in ("linkedin.", "tanitjobs", "keejob", "youtube.", "facebook.", "wikipedia")):
            out.append(dict(key="web:" + u[:300], source="Web", url=u, title="", company="", location="", country="Abroad" if "internship" in q else "Tunisia", posted=""))
    return out


def stagetn_detail(o):
    body = generic_detail(o)
    m = re.search(r"<title>(.*?)</title>", htmlmod.unescape(o.get("_raw", "")), re.S)
    if m:  # "<offer> – <company> – <company> – Stage.tn"
        parts = [p.strip() for p in re.split(r"\s+[–-]\s+", m.group(1)) if p.strip() and "Stage.tn" not in p]
        if parts: o["title"] = parts[0]
        if len(parts) > 1: o["company"] = parts[-1]
    return body


def ft_search(q):
    """France Travail (official French job portal, includes internships)."""
    t = get(f"https://candidat.francetravail.fr/offres/recherche?motsCles={quote(q)}")
    return [dict(key="ft:" + i, source="France Travail", url=f"https://candidat.francetravail.fr/offres/recherche/detail/{i}",
                 title="", company="", location="France", country="France", posted="")
            for i in dict.fromkeys(re.findall(r"/offres/recherche/detail/([0-9A-Z]+)", t))]


def ft_detail(o):
    raw = get(o["url"])
    o["_raw"] = raw
    if not raw: return ""
    m = re.search(r"<title>Offre d.emploi (.*?) - (\d\w|\d{2,3}) - (.*?) - \w+ \| France Travail", htmlmod.unescape(raw))
    if m: o["title"], o["location"] = m.group(1).strip(), m.group(3).strip()
    d = html.fromstring(raw)
    o["company"] = jobposting(raw).get("company", "")
    return text_of(d.xpath('//*[contains(@class,"description")]'))


def jobsch_search(q):
    t = get(f"https://www.jobs.ch/fr/offres-emplois/?term={quote(q)}")
    return [dict(key="jobsch:" + u.split("/")[-2], source="jobs.ch", url="https://www.jobs.ch" + u, title="", company="",
                 location="Suisse", country="Switzerland", posted="") for u in dict.fromkeys(re.findall(r"/fr/offres-emplois/detail/[0-9a-f-]+/", t))]


def jobsch_detail(o):
    body = generic_detail(o)
    m = re.search(r"<title>(.*?) - (?:Offre d.emploi chez|Annonce auprès de) (.*?) - jobs\.ch", htmlmod.unescape(o.get("_raw", "")))
    if m: o["title"], o["company"] = m.group(1).strip(), m.group(2).strip()
    return body


def j1s_search(q):
    """1jeune1solution.gouv.fr: French government internship portal."""
    t = get(f"https://www.1jeune1solution.gouv.fr/stages?motCle={quote(q)}")
    return [dict(key="1j1s:" + u.rsplit("/", 1)[-1][-60:], source="1jeune1solution", url="https://www.1jeune1solution.gouv.fr" + u,
                 title="", company="", location="France", country="France", posted="")
            for u in dict.fromkeys(re.findall(r'href="(/stages/[^"?#]+)"', t))]


ALERT_SENDERS = ("indeed", "welcometothejungle", "wttj", "hellowork", "jobteaser", "glassdoor", "apec", "monster", "stepstone",
                 "jooble", "optioncarriere", "careerjet", "emploitunisie", "bayt", "rekrute", "francetravail", "meteojob", "cadremploi",
                 "keljob", "studentjob", "talent.com", "jobijoba", "letudiant", "linkedin")


def alerts_search():
    """Offers from job-alert e-mails in the user's Gmail (Indeed, WTTJ, HelloWork, JobTeaser…: sites that block robots)."""
    pw = secret("PFE_GMAIL_APP_PASSWORD")
    if not pw: return []
    im = imaplib.IMAP4_SSL("imap.gmail.com"); im.login(CFG["email"], pw); im.select("INBOX", readonly=True)
    since = (dt.date.today() - dt.timedelta(days=14)).strftime("%d-%b-%Y")
    out = []
    for snd in ALERT_SENDERS:
        _, ids = im.search(None, f'(SINCE {since} FROM "{snd}")')
        for i in ids[0].split()[-30:]:
            msg = email.message_from_bytes(im.fetch(i, "(RFC822)")[1][0][1])
            for p in msg.walk():
                if p.get_content_type() != "text/html": continue
                d = html.fromstring(p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace"))
                for a in d.xpath("//a[@href]"):
                    title = re.sub(r"\s+", " ", a.text_content()).strip()
                    if not (12 <= len(title) <= 160) or not title_ok(title): continue
                    # company / place usually follow the title link in the same table cell
                    box = a.getparent().getparent() if a.getparent() is not None and a.getparent().getparent() is not None else a
                    ctx = re.sub(r"\s+", " ", box.text_content()).replace(title, "", 1).strip()[:400]
                    out.append(dict(key="alert:" + re.sub(r"\W+", "", (title + ctx[:40]).lower())[:120], source=f"Alerte {snd}",
                                    url=a.get("href"), title=title, company=ctx.split(" - ")[0].split("\n")[0][:60] if len(ctx) < 160 else "",
                                    location="", country="Abroad", posted="", _desc=ctx))
    im.logout()
    return out


def tt_detail(o):
    """TunisieTravail: only the post body, not the sidebar listing other offers."""
    body = generic_detail(o)
    post = html.fromstring(o["_raw"]).xpath('//div[contains(@class,"PostContent")]') if o["_raw"] else []
    return text_of(post) if post else body


def j1s_detail(o):
    """1jeune1solution pages carry the offer as Next.js JSON: company, city, title, description (it also republishes HelloWork)."""
    raw = get(o["url"])
    o["_raw"] = raw
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', raw or "", re.S)
    if not m: return ""
    try: x = json.loads(m.group(1))["props"]["pageProps"]["offreDeStage"]
    except (ValueError, KeyError, TypeError): return ""
    o["title"] = x.get("titre") or o["title"]
    o["company"] = (x.get("employeur") or {}).get("nom", "") or o["company"]
    o["location"] = (x.get("localisation") or {}).get("ville", "") or o["location"]
    return x.get("description") or ""


DETAIL = {"France Travail": ft_detail, "jobs.ch": jobsch_detail, "1jeune1solution": j1s_detail,
          "TunisieTravail": tt_detail, "Stage.tn": stagetn_detail, "jobup.ch": jobup_detail, "Web": generic_detail,
          "Arbeitnow": lambda o: o["_desc"]}
DETAIL_ALERT = lambda o: o["_desc"] or o["title"]


# ---- company e-mail discovery: lets agent 3 apply to offers that show no e-mail
def _norm(s):
    s = re.sub(r"\b(sa|sarl|suarl|sas|gmbh|ag|ltd|inc|group|groupe|tunisie|tunisia|france|international|se)\b", " ", (s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


OK_TLD = r"\.(com|net|org|io|co|eu|group|tn|fr|de|ch|be|lu|ca|ma|it|es|nl|ai|tech|africa|com\.tn)$"


def company_domain(company):
    n = _norm(company)
    if len(n) < 3: return ""
    try:
        res = requests.get("https://autocomplete.clearbit.com/v1/companies/suggest", params={"query": company}, headers=UA, timeout=15).json()
    except (requests.RequestException, ValueError):
        return ""
    full = re.sub(r"[^a-z0-9]", "", company.lower())
    for x in res:  # exact name or exact domain label only: "Hager" must not become hagerty.com
        dom = x.get("domain", "").lower()
        label = re.sub(r"[^a-z0-9]", "", dom.split(".")[0])
        if not re.search(OK_TLD, dom): continue  # a .co.nz / .az namesake is another company
        if label in (n, full) or (_norm(x.get("name")) == n and label.startswith(n[:4])):
            return dom
    return ""


def site_email(domain, country=""):
    root = domain.lower().removeprefix("www.")
    pages, emails = [f"https://{root}/", f"https://www.{root}/"], set()
    seen = set()
    while pages and len(seen) < 7:
        u = pages.pop(0)
        if u in seen: continue
        seen.add(u)
        t = get(u)
        if not t: continue
        emails |= {e.lower().strip(".") for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", t.replace("[at]", "@").replace("(at)", "@"))}
        if len(seen) <= 2:  # follow contact / careers links from the home page only
            for h in re.findall(r'href="([^"#]+)"', t):
                if re.search(r"contact|carri|career|recrut|emploi|job|rejoind|join|rh\b|talent", h, re.I):
                    full = h if h.startswith("http") else f"https://{root}/" + h.lstrip("/")
                    if root in full and full not in seen: pages.append(full)
        time.sleep(1)
    mine = [e for e in emails if e.split("@")[-1].endswith(root.split(".", 1)[-1] if root.count(".") > 1 else root)
            and not re.search(r"noreply|no-reply|dpo|rgpd|privacy|gdpr|press|presse|webmaster|abuse|\.(png|jpg|svg|webp)$", e)]
    regional = lambda e: bool(re.search(r"[._-](asia|apac|us|usa|uk|cn|china|jp|japan|me|mena|latam|americas|india|au)\b", e.split("@")[0]))
    rank = lambda e: (regional(e), 0 if re.search(r"(^|[._-])(rh|hr|drh|recrut\w*|careers?|carri[eè]res?|jobs?|emplois?|talents?|stages?|internships?)([._-]|$)", e.split("@")[0]) else
                      1 if re.fullmatch(r"(contact|info|hello|bonjour|accueil|office|mail)", e.split("@")[0]) else 2)
    # only HR/recruiting or generic contact inboxes: never a named person or another department scraped from the site
    # contact@/info@ only in Tunisia; abroad they answer "apply on our careers site"
    ok = [e for e in mine if (rank(e)[1] == 0 or (rank(e)[1] == 1 and country == "Tunisia")) and not regional(e)]
    return sorted(ok, key=rank)[0] if ok else ""


def discover_email(c, company, country=""):
    if not company: return ""
    row = c.execute("SELECT email FROM companies WHERE name=?", (company,)).fetchone()
    if row: return row[0] or ""
    dom = company_domain(company)
    em = site_email(dom, country) if dom else ""
    c.execute("INSERT OR REPLACE INTO companies VALUES(?,?,?,?)", (company, dom, em, now()))
    c.commit()
    if em: log(f"apply: found {em} on {dom} for {company}")
    return em


def title_ok(title):
    t = title.lower()
    return any(w in t for w in CFG["title_must"]) and not any(b in t for b in CFG["title_blacklist"])


def hunt():
    c = db()
    known = {r[0] for r in c.execute("SELECT key FROM offers")}
    found = new = kept = 0
    S, TB = os.environ.get("PFE_SOURCES", "").split(",") if os.environ.get("PFE_SOURCES") else CFG["sources"], CFG["queries_tunisia_boards"]
    searches = []
    if "linkedin" in S: searches += [(li_search, (q, loc)) for loc in CFG["locations"] for q in CFG["queries"]]
    if "tanitjobs" in S: searches += [(tanit_search, (q,)) for q in TB]
    if "keejob" in S: searches += [(keejob_search, (q,)) for q in TB]
    if "tunisietravail" in S: searches += [(tt_search, (q,)) for q in TB]
    if "stagetn" in S: searches += [(stagetn_search, (p,)) for p in range(1, 6)]
    if "jobup" in S: searches += [(jobup_search, (q,)) for q in CFG["queries_abroad_boards"]]
    if "arbeitnow" in S: searches += [(arbeitnow_search, ())]
    if "alerts" in S: searches += [(alerts_search, ())]
    if "francetravail" in S: searches += [(ft_search, (q,)) for q in CFG["queries_abroad_boards"]]
    if "jobsch" in S: searches += [(jobsch_search, (q,)) for q in CFG["queries_abroad_boards"]]
    if "1j1s" in S: searches += [(j1s_search, (q,)) for q in CFG["queries_abroad_boards"]]
    if "web" in S: searches += [(web_search, (q,)) for q in CFG["web_queries"]]
    # every other site first, LinkedIn (66 searches) last, so all sources feed the dashboard early in each run
    searches.sort(key=lambda s: s[0] is li_search)
    for fn, args in searches:
        res = fn(*args)
        time.sleep(3)
        found += len(res)
        for o in res:
            # Stage.tn / jobup / web results have no title before the page is read
            if o["key"] in known or (o["title"] and not title_ok(o["title"])): continue
            known.add(o["key"])
            desc = DETAIL_ALERT(o) if o["source"].startswith("Alerte") else \
                ({"LinkedIn": li_detail, "Tanitjobs": tanit_detail, "Keejob": keejob_detail} | DETAIL)[o["source"]](o)
            time.sleep(0 if o["source"] == "Arbeitnow" else 2)
            if not desc: known.discard(o["key"]); continue  # detail refused (rate limit): retry next run
            if not o["title"] or not title_ok(o["title"]): continue
            full = f"{o['title']}\n{desc}"
            m, got, miss = score(full)
            status = "shortlisted" if m >= CFG["min_match"] else "low_fit"
            new += 1; kept += status == "shortlisted"
            c.execute("""INSERT OR IGNORE INTO offers(key,source,url,title,company,location,country,posted,description,email,
                         lang,match,matched,missing,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (o["key"], o["source"], o["url"], o["title"], o["company"], o["location"], o["country"], o["posted"],
                       desc, find_email(desc) or find_email(o.get("_raw", "")), lang_of(full), m, json.dumps(got), json.dumps(miss), status, now()))
            c.commit()
    skipped = f" ({', '.join(BLOCKED)} rate-limited: rest next run)" if BLOCKED else ""
    return f"{found} results scanned, {new} new offers saved, {kept} match your profile (>= {CFG['min_match']}%){skipped}"


# ---------------------------------------------------------------- agent 2: tailor (CV + letter + ATS score)
def safe(s):
    return re.sub(r"[^\w-]+", "_", s, flags=re.A).strip("_")[:40] or "offre"


def to_pdf(docx_files):
    """Convert DOCX -> PDF with one Word session (Word is installed on this PC)."""
    if not docx_files: return
    lst = os.path.join(HERE, "_topdf.txt")
    open(lst, "w", encoding="utf8").write("\n".join(docx_files))
    ps = (f"$w=New-Object -ComObject Word.Application;$w.Visible=$false;try{{"
          f"Get-Content -Encoding UTF8 '{lst}'|%{{$d=$w.Documents.Open($_,$false,$true);"
          f"$d.SaveAs([ref]($_ -replace '\\.docx$','.pdf'),[ref]17);$d.Close($false)}}}}finally{{$w.Quit()}}")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False, timeout=60 + 30 * len(docx_files), creationflags=NOWIN)
    os.remove(lst)


def docx_text(p):
    from docx import Document
    return "\n".join(x.text for x in Document(p).paragraphs)


def ats_score(cv_text, offer_text):
    """Jobscan-style keyword coverage: share of the offer's keywords present in the CV (hard skills x3)."""
    need = terms_in(offer_text)
    if not need: return 0.0
    have = need & terms_in(cv_text)
    w = lambda ks: sum(1 if k in SOFT else 3 for k in ks)
    return round(100 * w(have) / w(need), 1)


def letter(o, keys, path):
    from docx import Document
    from docx.shared import Pt, Cm
    en = o["lang"] == "en"
    ranked = sorted(EVIDENCE, key=lambda e: -len(e[0] & keys))
    ev = [e[2 if en else 1] for e in ranked[:3] if e[0] & keys] or [ranked[0][2 if en else 1]]
    labels = [V[k][1 if en else 0] for k in V if k in keys and k not in SOFT][:6]  # V order = importance
    comp = o["company"] or ("your company" if en else "votre entreprise")
    today = dt.date.today().strftime("%d/%m/%Y")
    if en:
        body = [f"{P['city']}, {today}", "", f"Application: {o['title']}", "", "Dear Hiring Manager,", "",
                f"{L['intro_en']} and I am applying for the position \"{o['title']}\" at {comp}. I am looking for "
                f"{L['seeking_en']}, and your offer matches my profile closely: "
                f"{', '.join(labels)}.", ""] + sum([[p, ""] for p in ev], []) + [
                f"{L['closing_en']} to bring this experience to {comp} and to "
                f"discuss your needs in an interview. Thank you for considering my application.", "",
                "Kind regards,", P["name"], f"{P['phone']} | {P['email']}", P.get("linkedin", "")]
    else:
        body = [f"{P['city']}, le {today}", "", f"Objet : candidature – {o['title']}", "", "Madame, Monsieur,", "",
                f"{L['intro_fr']} je vous adresse ma candidature pour le poste « {o['title']} » au sein de {comp}. Je recherche "
                f"{L['seeking_fr']}, et votre offre correspond étroitement à mon profil : "
                f"{', '.join(labels)}.", ""] + sum([[p, ""] for p in ev], []) + [
                f"{L['closing_fr']} de mettre cette expérience au service de {comp} "
                f"et de vous présenter ma motivation lors d'un entretien. Je vous remercie de l'attention portée à ma candidature.", "",
                "Veuillez agréer, Madame, Monsieur, l'expression de mes salutations distinguées.", "",
                P["name"], f"{P['phone']} | {P['email']}", P.get("linkedin", "")]
    d = Document()
    s = d.sections[0]
    s.left_margin = s.right_margin = Cm(2.2)
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Calibri", Pt(11)
    for line in body:
        p = d.add_paragraph(line); p.paragraph_format.space_after = Pt(0)
    d.save(path)


def tailor():
    c = db()
    rows = c.execute("SELECT * FROM offers WHERE status='shortlisted' ORDER BY match DESC LIMIT ?",
                     (CFG["tailor_per_run"],)).fetchall()
    built = []
    for r in rows:
        o = dict(r)
        offer_text = f"{o['title']}\n{o['description']}"
        keys = set(json.loads(o["matched"]))
        en = o["lang"] == "en"
        folder = os.path.join(OUTDIR, f"{o['id']:04d}_{safe(o['company'] or o['source'])}_{safe(o['title'])}")
        os.makedirs(folder, exist_ok=True)
        # matched keywords the user truly has, in the offer's wording language: hard skills first
        kw = [V[k][1 if en else 0] for k in sorted((k for k in V if k in keys), key=lambda k: k in SOFT)]
        target = (f"Applying for: {o['title']}" + (f" – {o['company']}" if o['company'] else "") + f" – {L['target_en']}") if en else \
                 (f"Candidature : {o['title']}" + (f" – {o['company']}" if o['company'] else "") + f" – {L['target_fr']}")
        name = f"CV_{P['file_slug']}_EN" if en else f"CV_{P['file_slug']}"
        env = dict(os.environ, CV_TAILOR=json.dumps(dict(out=folder, name=name, target=target, keywords=kw)), CV_LANG="en" if en else "fr")
        script = os.path.join(CVDIR, "build_cv_en.py" if en else "build_cv.py") if CVDIR else os.path.join(HERE, "cv_builder.py")
        subprocess.run([sys.executable, script], env=env, check=True, capture_output=True, creationflags=NOWIN)
        cv = os.path.join(folder, name + ".docx")
        lt = os.path.join(folder, (f"Cover_Letter_{P['file_slug']}" if en else f"Lettre_Motivation_{P['file_slug']}") + ".docx")
        letter(o, keys, lt)
        ats = ats_score(docx_text(cv).replace(target, ""), offer_text)  # the copied offer title must not count as a skill
        open(os.path.join(folder, "offre.txt"), "w", encoding="utf8").write(f"{o['title']}\n{o['company']}\n{o['url']}\n\n{o['description']}")
        c.execute("UPDATE offers SET status='tailored', folder=?, ats=?, updated_at=? WHERE id=?", (folder, ats, now(), o["id"]))
        c.commit()
        built += [cv, lt]
        log(f"tailor: #{o['id']} {o['company']} | ATS {ats}%")
    to_pdf(built)
    return f"{len(rows)} CV + letters tailored"


# ---------------------------------------------------------------- agent 3: applier
def apply():
    c = db()
    pw = secret("PFE_GMAIL_APP_PASSWORD")
    sent_today = c.execute("SELECT COUNT(*) FROM offers WHERE applied_at LIKE ? AND email<>''", (dt.date.today().isoformat() + "%",)).fetchone()[0]
    rows = c.execute("SELECT * FROM offers WHERE applied_at IS NULL AND (status='tailored' OR (status='ready' AND email<>'')) ORDER BY match DESC, ats DESC").fetchall()  # never e-mail the same offer twice  # 'ready' + e-mail = was waiting for the password or the daily cap
    sent = ready = low = 0
    smtp = None
    try:
        for r in rows:
            o = dict(r)
            if (o["ats"] or 0) < CFG["min_ats"]:
                c.execute("UPDATE offers SET status='below_ats', updated_at=? WHERE id=?", (now(), o["id"])); low += 1
                continue
            if not o["email"] and CFG["find_company_email"] and pw and sent_today < CFG["daily_send_cap"]:
                o["email"] = discover_email(c, o["company"], o["country"])
                if o["email"]: c.execute("UPDATE offers SET email=?, email_src='site' WHERE id=?", (o["email"], o["id"]))
            if o["email"] and c.execute("SELECT 1 FROM offers WHERE applied_at IS NOT NULL AND id<>? AND (email=? OR (company<>'' AND company=?))",
                                        (o["id"], o["email"], o["company"])).fetchone():
                # one application per company: a 2nd/3rd e-mail to the same recruiter reads as spam
                c.execute("UPDATE offers SET status='ready', note='Déjà candidaté chez cette entreprise : postuler via le lien si besoin', updated_at=? WHERE id=?", (now(), o["id"]))
                ready += 1; continue
            if o["email"]:
                try: socket.getaddrinfo(o["email"].split("@")[1], None)
                except OSError:  # domain doesn't exist: the mail would bounce
                    c.execute("UPDATE offers SET email='', note='Domaine e-mail inexistant : postuler via le lien' WHERE id=?", (o["id"],)); o["email"] = ""
            if not o["email"] and CFG["find_company_email"] and pw and CFG["auto_send"] and sent_today >= CFG["daily_send_cap"] \
                    and not c.execute("SELECT 1 FROM companies WHERE name=?", (o["company"],)).fetchone():
                continue  # cap reached before its company e-mail was looked up: stay 'tailored', tomorrow's run looks it up
            if not o["email"] or not CFG["auto_send"] or not pw or sent_today >= CFG["daily_send_cap"]:
                # no recruiter e-mail (LinkedIn/board form) or sending disabled: files are ready, apply via the link
                c.execute("UPDATE offers SET status='ready', updated_at=? WHERE id=?", (now(), o["id"])); ready += 1
                continue
            if smtp is None:
                smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30)
                smtp.login(CFG["email"], pw)
            en = o["lang"] == "en"
            m = EmailMessage()
            m["From"], m["To"] = f"{P['name']} <{CFG['email']}>", o["email"]
            m["Subject"] = (f"Application – {o['title']} – {P['name']}" if en else f"Candidature – {o['title']} – {P['name']}")
            m.set_content(
                (f"Dear Hiring Manager,\n\nPlease find attached my resume and cover letter for the position \"{o['title']}\" "
                 f"({o['url']}). {L['short_en']}\n\nKind regards,\n{P['name']}\n{P['phone']}") if en else
                (f"Madame, Monsieur,\n\nVeuillez trouver ci-joint mon CV et ma lettre de motivation pour le poste « {o['title']} » "
                 f"({o['url']}). {L['short_fr']}\n\nCordialement,\n{P['name']}\n{P['phone']}"))
            pdfs = [f for f in os.listdir(o["folder"]) if f.endswith(".pdf")]
            if len(pdfs) < 2:
                c.execute("UPDATE offers SET status='ready', updated_at=? WHERE id=?", (now(), o["id"])); ready += 1
                continue
            for f in pdfs:
                m.add_attachment(open(os.path.join(o["folder"], f), "rb").read(), maintype="application", subtype="pdf", filename=f)
            smtp.send_message(m)
            c.execute("UPDATE offers SET status='applied', applied_at=?, updated_at=? WHERE id=?", (now(), now(), o["id"]))
            c.commit()
            sent += 1; sent_today += 1
            log(f"apply: sent to {o['email']} ({o['company']})")
            time.sleep(40)  # spacing keeps Gmail from flagging the account
    finally:
        c.commit()
        if smtp: smtp.quit()
    why = "" if pw else " (no Gmail app password yet: e-mail sending is off)"
    return f"{sent} applications e-mailed, {ready} ready to apply via link, {low} below ATS {CFG['min_ats']}%{why}"


# ---------------------------------------------------------------- agent 4: inbox / meetings
MONTHS = {"janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "août": 8,
          "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
          "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12}
TIME = r"(?:\s*(?:à|a|at|,)?\s*(\d{1,2})\s*(?:h|:)\s*(\d{2})?\s*(am|pm)?)?"


def find_datetime(t, ref=None):
    """First future-looking date (+ time) in a French/English e-mail. Returns 'YYYY-MM-DD HH:MM' or ''."""
    ref = ref or dt.date.today()
    t = t.lower()
    pats = [(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})" + TIME, "dmy"),
            (r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MONTHS) + r")(?:\s+(\d{4}))?" + TIME, "dMy"),
            (r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?,?(?:\s+(\d{4}))?" + TIME, "Mdy")]
    best = None
    for p, kind in pats:
        for m in re.finditer(p, t):
            g = m.groups()
            try:
                if kind == "dmy": d, mo, y = int(g[0]), int(g[1]), int(g[2])
                elif kind == "dMy": d, mo, y = int(g[0]), MONTHS[g[1]], int(g[2] or ref.year)
                else: d, mo, y = int(g[1]), MONTHS[g[0]], int(g[2] or ref.year)
                y += 2000 if y < 100 else 0
                day = dt.date(y, mo, d)
                if not g[2] and kind != "dmy" and day < ref: day = dt.date(y + 1, mo, d)  # "12 janvier" said in December
            except (ValueError, KeyError):
                continue
            h, mi, ap = g[3], g[4], g[5]
            hh = int(h) if h else 0
            if ap == "pm" and hh < 12: hh += 12
            if hh > 23: continue
            s = f"{day.isoformat()} {hh:02d}:{int(mi or 0):02d}" if h else f"{day.isoformat()} 00:00"
            if day >= ref - dt.timedelta(days=1) and (best is None or m.start() < best[0]):
                best = (m.start(), s)
    return best[1] if best else ""


def classify(t):
    t = t.lower()
    if re.search(r"undeliverable|delivery status notification|n.a pas pu [êe]tre remis|address not found|adresse introuvable|wasn.t found at|mailer-daemon", t):
        return "bounce"
    if re.search(r"postuler (via|sur|depuis) notre (site|plateforme|portail)|seules ces candidatures|apply (via|through|on) our (website|careers|portal)|does not (monitor|accept) (job )?applications|please (apply|visit) .{0,40}careers|merci de (postuler|passer) (via|par)", t):
        return "portal"
    if re.search(r"entretien|interview|rendez-vous|rencontre|meet\.google|teams\.microsoft|zoom\.us|visioconf|appel t[ée]l[ée]phonique|call with|schedule a call|disponibilit", t):
        return "interview"
    if re.search(r"f[ée]licitations|retenue? pour (le|ce) stage|candidature (a|est) [ée]t[ée] retenue|accept[ée]e?|pleased to offer|happy to offer|we are delighted|welcome aboard|offer letter|convention de stage", t):
        return "accepted"
    if re.search(r"malheureusement|regret|pas (pu )?[ée]t[ée] retenue|ne pas donner suite|pas de suite favorable|unfortunately|not (been )?selected|other candidates|autres candidats", t):
        return "refused"
    return "info"


def mail_text(msg):
    parts = []
    for p in msg.walk():
        if p.get_content_type() in ("text/plain", "text/html") and not p.get_filename():
            try:
                s = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
            except Exception:
                continue
            parts.append(htmlmod.unescape(re.sub(r"<[^>]+>", " ", s)) if p.get_content_type() == "text/html" else s)
    return re.sub(r"[ \t\r\f\v]+", " ", "\n".join(parts))[:8000]


def inbox():
    pw = secret("PFE_GMAIL_APP_PASSWORD")
    if not pw: return "skipped: no Gmail app password yet"
    c = db()
    offers = [dict(r) for r in c.execute("SELECT id, company, email, title FROM offers WHERE status IN ('applied','ready','interview','accepted','refused')")]
    im = imaplib.IMAP4_SSL("imap.gmail.com")
    im.login(CFG["email"], pw)
    im.select("INBOX", readonly=True)
    since = (dt.date.today() - dt.timedelta(days=CFG["inbox_days"])).strftime("%d-%b-%Y")
    _, ids = im.search(None, f'(SINCE {since})')
    known = {r[0] for r in c.execute("SELECT msg_id FROM events")}
    added = 0
    for i in ids[0].split()[-400:]:
        _, data = im.fetch(i, "(RFC822)")
        msg = email.message_from_bytes(data[0][1])
        mid = msg.get("Message-ID", f"imap-{i.decode()}")
        if mid in known: continue
        subj = str(make_header(decode_header(msg.get("Subject", ""))))
        sender = parseaddr(msg.get("From", ""))[1].lower()
        if any(x in sender for x in ("jobalerts", "noreply@linkedin", "jobs-noreply", "newsletter", "notification") + ALERT_SENDERS[:-1]): continue  # keep LinkedIn: recruiters write through it
        body = mail_text(msg)
        full = f"{subj}\n{body}"
        dom = sender.split("@")[-1]
        kind = classify(full)
        # a bounce comes from mailer-daemon/postmaster: match the offer by the rejected address quoted in it
        oid = next((o["id"] for o in offers if kind == "bounce" and o["email"]
                    and re.search(r"(?<![\w.+-])" + re.escape(o["email"]) + r"(?![\w-]|\.\w)", full, re.I)), None)
        oid = oid or next((o["id"] for o in offers if o["email"] and o["email"].split("@")[-1] == dom
                    and dom not in ("gmail.com", "yahoo.com", "hotmail.com", "outlook.com")), None)
        oid = oid or next((o["id"] for o in offers if o["title"] and o["title"][:50].lower() in subj.lower()), None)
        oid = oid or next((o["id"] for o in offers if o["company"] and len(o["company"]) > 3
                           and o["company"].lower() in (subj + " " + sender + " " + body[:1500]).lower()), None)
        if not oid and kind != "bounce" and not re.search(r"candidature|application|stage|pfe|internship|stagiaire", full, re.I): continue
        if kind == "info" and not oid: continue
        when = find_datetime(full) if kind == "interview" else ""
        c.execute("INSERT OR IGNORE INTO events(offer_id,kind,when_dt,subject,sender,msg_id,snippet) VALUES(?,?,?,?,?,?,?)",
                  (oid, kind, when, subj[:200], sender, mid, body[:500]))
        if oid and kind in ("portal", "bounce"):  # the e-mail did not reach a recruiter: back to a manual portal application
            bad = c.execute("SELECT email FROM offers WHERE id=?", (oid,)).fetchone()[0]
            c.execute("UPDATE offers SET status='ready', email='', note=?, updated_at=? WHERE id=? OR (email=? AND email<>'' AND applied_at IS NULL)",
                      ("L'entreprise demande de postuler sur son site carrières" if kind == "portal" else "E-mail introuvable (rejeté) : postuler via le lien", now(), oid, bad))
            if kind == "bounce": c.execute("UPDATE companies SET email='' WHERE email=?", (bad,))
        if oid and kind in ("interview", "accepted", "refused"):
            c.execute("UPDATE offers SET status=?, updated_at=? WHERE id=? AND status<>'accepted'", (kind, now(), oid))
        c.commit(); added += 1
        log(f"inbox: {kind} {when} | {sender} | {subj[:60]}")
        if kind == "interview" and when:
            ev = c.execute("SELECT id FROM events WHERE msg_id=?", (mid,)).fetchone()
            send_self(f"Entretien planifié – {when} – {subj[:80]}",
                      f"L'agent 4 a détecté un entretien le {when}.\nDe : {sender}\nObjet : {subj}\n\n{body[:1500]}",
                      ics_for(ev[0], when, f"Entretien PFE – {sender}", subj), pw)
        elif kind in ("accepted", "refused"):
            send_self(("Acceptée ! " if kind == "accepted" else "Refus – ") + subj[:100], f"De : {sender}\n\n{body[:1500]}", None, pw)
    im.logout()
    remind(c, pw)
    write_ics(c)
    return f"{added} new recruiter e-mails classified"


def ics_for(eid, when, title, desc, method="REQUEST"):
    s = dt.datetime.strptime(when, "%Y-%m-%d %H:%M")
    clean = lambda x: re.sub(r"[,;\n\r]", " ", x or "")
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PFE Hunter//FR", f"METHOD:{method}", "BEGIN:VEVENT",
        f"UID:pfe-{eid}@pfehunter", f"DTSTAMP:{dt.datetime.utcnow():%Y%m%dT%H%M%SZ}", f"DTSTART:{s:%Y%m%dT%H%M%S}",
        f"DTEND:{s + dt.timedelta(hours=1):%Y%m%dT%H%M%S}", f"SUMMARY:{clean(title)}", f"DESCRIPTION:{clean(desc)}",
        f"ORGANIZER:mailto:{CFG['email']}", f"ATTENDEE;RSVP=TRUE:mailto:{CFG['email']}",
        "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Entretien PFE", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR"])


def send_self(subject, text, ics, pw):
    """Notify the user in their own Gmail; an .ics invite shows Gmail's 'Add to calendar' card."""
    m = EmailMessage()
    m["From"] = m["To"] = CFG["email"]
    m["Subject"] = "[PFE Hunter] " + subject
    m.set_content(text)
    if ics: m.add_attachment(ics.encode(), maintype="text", subtype="calendar", filename="entretien.ics", params={"method": "REQUEST"})
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(CFG["email"], pw); s.send_message(m)


def remind(c, pw):
    """E-mail a reminder for interviews in the next 30 hours (once each)."""
    soon = (dt.datetime.now() + dt.timedelta(hours=30)).strftime("%Y-%m-%d %H:%M")
    for e in c.execute("""SELECT e.*, o.company FROM events e LEFT JOIN offers o ON o.id=e.offer_id WHERE e.kind='interview'
                          AND e.when_dt<>'' AND e.when_dt BETWEEN ? AND ? AND COALESCE(e.reminded,0)=0""", (now()[:16], soon)).fetchall():
        send_self(f"Rappel : entretien {e['when_dt']} – {e['company'] or e['sender']}", f"Objet : {e['subject']}\n\n{e['snippet'] or ''}", None, pw)
        c.execute("UPDATE events SET reminded=1 WHERE id=?", (e["id"],)); c.commit()


def write_ics(c=None):
    c = c or db()
    ev = c.execute("""SELECT e.*, o.company, o.title FROM events e LEFT JOIN offers o ON o.id=e.offer_id
                      WHERE e.kind='interview' AND e.when_dt<>''""").fetchall()
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PFE Hunter//FR"]
    for e in ev:
        s = dt.datetime.strptime(e["when_dt"], "%Y-%m-%d %H:%M")
        L += ["BEGIN:VEVENT", f"UID:pfe-{e['id']}@pfehunter", f"DTSTAMP:{dt.datetime.now():%Y%m%dT%H%M%S}",
              f"DTSTART:{s:%Y%m%dT%H%M%S}", f"DTEND:{s + dt.timedelta(hours=1):%Y%m%dT%H%M%S}",
              "SUMMARY:Entretien PFE – " + (e["company"] or e["sender"] or "").replace(",", " "),
              "DESCRIPTION:" + (e["subject"] or "").replace("\n", " ").replace(",", " "), "END:VEVENT"]
    L.append("END:VCALENDAR")
    open(os.path.join(HERE, "meetings.ics"), "w", encoding="utf8", newline="\r\n").write("\n".join(L))


# ---------------------------------------------------------------- runner


def audit():
    """Agent 5: check the other agents' work. Files that fail go back to agent 2; delivery numbers go to the log."""
    from docx import Document
    c = db()
    redo = 0
    for o in c.execute("SELECT id, company, folder FROM offers WHERE folder IS NOT NULL AND status IN ('tailored','ready') AND applied_at IS NULL").fetchall():
        f = o["folder"] or ""
        files = os.listdir(f) if os.path.isdir(f) else []
        docx_text = lambda cv: " ".join(p.text for n in files if n.startswith("CV_") == cv and n.endswith(".docx")
                                            for p in Document(os.path.join(f, n)).paragraphs)
        ok = sum(n.endswith(".pdf") for n in files) >= 2
        ok = ok and CFG["email"] in docx_text(True)
        ok = ok and (not o["company"] or o["company"].lower() in docx_text(False).lower())  # the letter (FR or EN name)
        if not ok:
            c.execute("UPDATE offers SET status='shortlisted', ats=NULL WHERE id=?", (o["id"],)); redo += 1
    c.commit()
    sent = c.execute("SELECT COUNT(*) FROM offers WHERE applied_at IS NOT NULL").fetchone()[0]
    bounced = c.execute("SELECT COUNT(*) FROM offers WHERE applied_at IS NOT NULL AND note LIKE 'E-mail introuvable%'").fetchone()[0]
    replied = c.execute("SELECT COUNT(DISTINCT offer_id) FROM events WHERE kind<>'bounce' AND offer_id IN (SELECT id FROM offers WHERE applied_at IS NOT NULL)").fetchone()[0]
    return (f"{redo} CV/letters failed the check and go back to agent 2 | sent {sent}, delivered {sent - bounced}, "
            f"bounced {bounced} ({round(100 * bounced / sent) if sent else 0}%), companies that replied {replied}")


AGENTS = {"hunt": hunt, "tailor": tailor, "audit": audit, "apply": apply, "inbox": inbox}


def run(name):
    c = db()
    rid = c.execute("INSERT INTO runs(agent, started) VALUES(?,?)", (name, now())).lastrowid
    c.commit()
    try:
        summary = AGENTS[name]()
    except Exception as e:  # one failing agent must not stop the others
        summary = f"ERROR: {type(e).__name__}: {e}"
    c.execute("UPDATE runs SET finished=?, summary=? WHERE id=?", (now(), summary, rid))
    c.commit()
    log(f"{name}: {summary}")
    return summary


def rescore():
    """Re-score offers not yet sent (after editing my_skills or the vocabulary); they get tailored again next run."""
    c = db()
    n = 0
    for r in c.execute("SELECT id,title,description,match,matched FROM offers WHERE status IN ('shortlisted','low_fit','tailored','below_ats','ready')").fetchall():
        m, got, miss = score(f"{r['title']}\n{r['description']}")
        if m == r["match"] and json.dumps(got) == r["matched"]: continue  # unchanged: keep its CV, letter and status
        c.execute("UPDATE offers SET match=?, matched=?, missing=?, ats=NULL, status=?, updated_at=? WHERE id=?",
                  (m, json.dumps(got), json.dumps(miss), "shortlisted" if m >= CFG["min_match"] else "low_fit", now(), r["id"]))
        n += 1
    c.commit()
    return f"{n} offers re-scored"


def selftest():
    for k in CFG["my_skills"]:  # every label written into a CV must be found again by its own pattern
        assert RX[k].search(V[k][0]) and RX[k].search(V[k][1]), k
    ref = dt.date(2026, 12, 20)
    assert find_datetime("Entretien le 12 janvier à 10h30 sur Teams", ref) == "2027-01-12 10:30"
    assert find_datetime("interview on January 8, 2027 at 2:00 pm", ref) == "2027-01-08 14:00"
    assert find_datetime("rdv le 05/01/2027 à 9h", ref) == "2027-01-05 09:00"
    assert find_datetime("aucune date ici", ref) == ""
    assert classify("Nous souhaitons vous rencontrer pour un entretien") == "interview"
    assert classify("Nous vous remercions de postuler via notre site internet") == "portal"
    assert classify("Undeliverable: Application") == "bounce"
    assert offer_lang("Wir suchen für unser Team eine motivierte Person, die mit uns die Zukunft der Produktion gestaltet und bei der Arbeit auf Qualität und die Kunden achtet") == "de"
    assert score("Stage opérations bancaires : Excel, Power BI, reporting, KPI, anglais, rigueur")[0] == 0
    assert score("Stage PFE maintenance industrielle, lean, 5S, AutoCAD, SolidWorks")[0] > 0
    assert score("Stagiaire Industrialisation\nVous rejoignez l'équipe, lean")[0] > 0
    assert score("Stage PFE\nL'Académie d'apprentissage du groupe ; lean, 5S, kaizen")[0] > 0
    assert score("Technical Intern (2- Year Degree ONLY)\nmaintenance, lean, 5S")[0] == 0
    assert score("Alternance maintenance industrielle, lean, 5S, AutoCAD")[0] == 0
    assert classify("Malheureusement votre candidature n'a pas été retenue") == "refused"
    assert classify("Félicitations ! Votre candidature est retenue") == "accepted"
    good = ("Stagiaire Ingénieur Amélioration Continue. Piloter des chantiers d'amélioration continue, déployer le 5S, DMAIC, "
            "VSM, Kaizen, Lean Manufacturing, indicateurs de performance, plans d'action. Autonomie, travail en équipe, Excel.")
    if {"lean", "5s", "dmaic", "vsm", "kaizen"} <= set(CFG["my_skills"]):  # sample offer only fits an industrial profile
        assert score(good)[0] >= 85, score(good)
    assert score("Stage PFE développeur web React Node.js SQL, travail en équipe")[0] < 40
    assert not re.search(r"(?<![\w.+-])" + re.escape("p@pmw.ch") + r"(?![\w-]|\.\w)", "p@pmw.ch.du not found")
    assert find_email("Kontakt: peter@pmw.ch.Du bist motiviert") == "peter@pmw.ch"
    assert find_email("joke@infrabel.beOver ons") == "joke@infrabel.be"
    assert find_email("écrire à du@magna.comawareness") == "" and find_email("CV: rh@abc.com.tn.") == "rh@abc.com.tn"
    assert "stm32" in score("PFE embedded STM32 firmware, Schneider PLC, ANSYS")[2]
    assert not terms_in("un groupe allemand, leader du secteur agroalimentaire, clients telecoms, suivez-nous sur les réseaux sociaux") & {"allemand", "chimie", "telecom", "marketing"}
    assert {"allemand", "chimie"} <= terms_in("Sehr gute Deutschkenntnisse. Génie des procédés chimiques.")
    assert "mes" not in terms_in("mes missions sont variées") and "mes" in terms_in("déploiement du MES")
    print("selftest OK", score(good)[0])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "selftest": selftest()
    elif cmd == "rescore": print(rescore())
    elif cmd == "all":
        # audit -> tailor -> audit: files that fail twice stay 'shortlisted' and are never sent
        for a in ("hunt", "tailor", "audit", "tailor", "audit", "apply", "inbox"): run(a)
    else: run(cmd)
