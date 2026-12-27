"""Finds skills in text using a fixed vocabulary and the user's own skill names."""

import re
from collections.abc import Iterable
from functools import lru_cache

# One skill per entry: the shown name, then other spellings. "=" marks a spelling that must match
# upper and lower case, because it is also an everyday word.
_VOCABULARY = """
Python; Java; JavaScript, JS; TypeScript; C#, C sharp; C++; PHP; Ruby; Rust; Kotlin; =Swift; Scala
Go, Golang; R; C; =Dart; Perl; MATLAB; VBA; Bash, shell scripting; PowerShell; SQL; T-SQL; PL/SQL
HTML, HTML5; CSS, CSS3; Sass, SCSS; Tailwind CSS, Tailwind; Bootstrap; jQuery
=React, React.js, ReactJS; React Native; Angular, AngularJS; Vue.js, Vue, VueJS; Next.js, NextJS
Svelte; Redux; Node.js, NodeJS, Node JS; Express.js, ExpressJS; NestJS, Nest.js
Django; Flask; FastAPI; Spring Boot, SpringBoot; =Spring, Spring Framework; Hibernate
.NET, dotnet, .NET Core, ASP.NET; Laravel; Symfony; Ruby on Rails, =Rails; Flutter
Android development, Android; iOS development, iOS; WordPress; Shopify; Magento; Webflow
REST APIs, REST API, RESTful, =REST; GraphQL; gRPC; Microservices; WebSockets
JSON; XML; Kafka; RabbitMQ; Elasticsearch; Redis
MySQL; PostgreSQL, Postgres; SQL Server, MSSQL, MS SQL; Oracle Database, Oracle DB; MongoDB
SQLite; DynamoDB; Cassandra; Snowflake; BigQuery; Redshift; Databricks; Firebase; Supabase
AWS, Amazon Web Services; Azure, Microsoft Azure; Google Cloud, GCP, Google Cloud Platform
Docker; Kubernetes, K8s; Terraform; Ansible; Jenkins; GitHub Actions; GitLab CI
CI/CD; DevOps; Infrastructure as code, =IaC; Linux; Windows Server; =Helm; Prometheus; Grafana
Datadog; Splunk; Nginx; VMware; Hyper-V; Active Directory; Microsoft Entra ID, Entra ID, Azure AD
Microsoft Intune, Intune; Microsoft Defender; Exchange Online; SharePoint; Microsoft 365, M365, Office 365
Azure Virtual Desktop; Azure DevOps; Azure Functions; Microsoft Copilot; Google Workspace, G Suite
Networking, network administration; TCP/IP; DNS; DHCP; VPN, VPNs; VLAN, VLANs; LAN; Firewalls, firewall
Cisco; CCNA; Fortinet, FortiGate; Meraki; SonicWall; Wi-Fi; MikroTik
SIEM; SOC operations, security operations center; Penetration testing, pentesting; OWASP; Burp Suite
Vulnerability assessment, vulnerability management; Ethical hacking; ISO 27001; NIST; Essential Eight
SAST; DAST; Application security, AppSec; IAM, identity and access management; Incident response
ITIL; ServiceNow; Zendesk; Freshdesk; ConnectWise; Autotask; Datto RMM; IT Glue; HaloPSA; Remote monitoring, RMM
Troubleshooting; Hardware repair, hardware troubleshooting; Technical support, IT support; Printer repair
Git; GitHub; GitLab; Bitbucket; Jira; Confluence; Trello; Asana; ClickUp; Notion; Monday.com
Agile; =Scrum; Kanban; Project management; Stakeholder management; Risk management; PMP; PRINCE2
Requirements gathering, requirements analysis; Business analysis; Process improvement; UAT, user acceptance testing
Test automation, automated testing; Manual testing; Unit testing; API testing; Regression testing; Performance testing
Selenium; Cypress; Playwright; Postman; JMeter; Appium; JUnit; pytest
Machine learning; Deep learning; TensorFlow; PyTorch; scikit-learn; pandas; NumPy; NLP, natural language processing
LLMs, LLM, large language models; Generative AI, GenAI; AI agents, agentic AI; RAG, retrieval-augmented generation
Prompt engineering; LangChain; OpenAI API; Computer vision; MCP, Model Context Protocol; ChatGPT
Data analysis, data analytics; Data engineering; Data visualisation, data visualization; ETL; Apache Spark, PySpark
Airflow; dbt; Tableau; Power BI, PowerBI; Looker Studio, Looker; Statistics; Data modelling, data modeling; Data warehousing
Microsoft Excel, MS Excel, =Excel; Microsoft Word, MS Word; PowerPoint; Google Sheets; Microsoft Office, MS Office
Power Automate; Power Apps; Zapier; n8n; Make.com
Figma; Adobe XD; =Sketch; Photoshop; Illustrator; InDesign; After Effects; Premiere Pro; DaVinci Resolve; CapCut; Canva
UI design; UX design, user experience design; UX research, user research; Wireframing; Prototyping; Graphic design; Video editing
Animation; Photography; Branding; Copywriting; Content writing; Content creation; Blender; AutoCAD; SolidWorks; Revit
Digital marketing; SEO, search engine optimisation, search engine optimization; SEM; PPC; Google Ads, AdWords; Meta Ads, Facebook Ads, Meta Ads Manager
Google Analytics, GA4; Google Tag Manager; Google Search Console, Search Console; Email marketing; Mailchimp; Marketing automation
Social media marketing; Social media management; Content marketing; Influencer marketing; Market research; Lead generation; A/B testing
HubSpot; Salesforce; Zoho; CRM; Klaviyo; Ahrefs; SEMrush
Sales; B2B sales; Business development; Account management; Negotiation; Customer service; Customer support; Telesales, cold calling
Accounting; Bookkeeping; Accounts payable; Accounts receivable; Bank reconciliation, bank reconciliations, account reconciliations
Payroll; Taxation; VAT; Auditing, internal audit, external audit; Financial reporting; Financial analysis; Financial modelling, financial modeling
Budgeting; Forecasting; Management accounting, management accounts; Cost accounting; IFRS; Cash flow management
QuickBooks; Xero; MYOB; Sage; Tally; ACCA; CIMA; CPA; CFA; Chartered Accountant, CA Sri Lanka
ERP; SAP; IFS ERP, IFS Cloud, IFS Applications; Odoo; Microsoft Dynamics, Dynamics 365; Oracle ERP, Oracle Fusion; NetSuite
Procurement; Supply chain management, supply chain; Inventory management; Logistics; Warehouse management; Enterprise asset management
Recruitment, talent acquisition; Onboarding; Performance management; Employee relations; HRIS; Labour law
Data entry; Teaching, lecturing; Curriculum development; Technical writing; Translation; Event management; Quality assurance; Six Sigma
Solution architecture; System design; Object-oriented programming, OOP; Data structures; Algorithms; Design patterns; Embedded systems; IoT
"""
# Knowing the first always includes the second.
_IMPLIES = {
    "React": ("JavaScript",),
    "React Native": ("React", "JavaScript"),
    "Angular": ("JavaScript",),
    "Vue.js": ("JavaScript",),
    "Next.js": ("React", "JavaScript"),
    "Node.js": ("JavaScript",),
    "Express.js": ("Node.js", "JavaScript"),
    "NestJS": ("Node.js", "TypeScript", "JavaScript"),
    "TypeScript": ("JavaScript",),
    "Django": ("Python",),
    "Flask": ("Python",),
    "FastAPI": ("Python",),
    "pandas": ("Python",),
    "NumPy": ("Python",),
    "Spring Boot": ("Java", "Spring"),
    "Spring": ("Java",),
    "Hibernate": ("Java",),
    "Laravel": ("PHP",),
    "Symfony": ("PHP",),
    "Flutter": ("Dart",),
    "Tailwind CSS": ("CSS",),
    "Sass": ("CSS",),
    "MySQL": ("SQL",),
    "PostgreSQL": ("SQL",),
    "SQL Server": ("SQL",),
    "SQLite": ("SQL",),
    "T-SQL": ("SQL",),
    "PL/SQL": ("SQL",),
    "Kubernetes": ("Docker",),
    "GitHub": ("Git",),
    "GitLab": ("Git",),
    "Bitbucket": ("Git",),
    "Xero": ("Accounting",),
    "QuickBooks": ("Accounting",),
    "Bookkeeping": ("Accounting",),
}
# Everyday business words count as skills only in adverts from these fields. Elsewhere they
# usually name a department or a benefit: "work with Sales", "payroll support".
_FIELD_WORDS = [
    (
        {"finance", "administration"},
        "Accounting,Bookkeeping,Payroll,Taxation,VAT,Auditing,Budgeting",
    ),
    ({"finance", "administration"}, "Logistics,Procurement,Inventory management"),
    ({"finance", "sales", "product"}, "Forecasting"),
    ({"sales", "marketing"}, "Sales,B2B sales,Lead generation,Negotiation,Branding"),
    ({"sales", "marketing"}, "Account management,Business development"),
    ({"sales", "administration"}, "Customer service,Customer support"),
    ({"hr"}, "Recruitment,Onboarding,Performance management,Employee relations,Labour law"),
    ({"teaching"}, "Teaching"),
    ({"tech"}, "Technical support,Troubleshooting,Networking,Quality assurance"),
    ({"design", "marketing"}, "Animation,Photography"),
]
_FIELDS = {name: fields for fields, names in _FIELD_WORDS for name in names.split(",")}


def counts_in(name: str, field: str | None) -> bool:
    return field is None or name not in _FIELDS or field in _FIELDS[name]


# Single letters and "Go" count only inside a list, such as "Python, R, SQL" or "C/C++".
_LIST_ONLY = {"Go", "R", "C"}
# Nearly every advert asks for these, so they say nothing about the fit.
SOFT = re.compile(
    r"\b(communicat\w*|team\s?work\w*|team player|leadership|problem[- ]solving|time management|"
    r"interpersonal|adaptab\w*|creativ\w*|critical thinking|organi[sz]ational|self[- ]motivat\w*|"
    r"hard ?working|punctual\w*|flexib\w*|multi-?tasking|presentation|attention to detail)\b",
    re.I,
)


def _entries() -> dict[str, list[str]]:
    entries = {}
    for entry in re.split(r"[;\n]", _VOCABULARY.strip()):
        names = [name.strip() for name in entry.split(",") if name.strip()]
        entries[names[0].lstrip("=")] = names
    return entries


VOCABULARY = _entries()


def _plain(text: str) -> str:
    """Spaces and hyphens are written either way: "problem-solving", "e mail"."""
    return re.sub(r"[\s-]+", " ", text)


# In a list of skills, "react" or "excel" can only be the skill.
_SPELLINGS = {
    _plain(spelling).lstrip("=").lower(): name
    for name, spellings in VOCABULARY.items()
    for spelling in spellings
}


class Finder:
    """Finds the vocabulary plus extra skill names the user wrote."""

    def __init__(self, extra: Iterable[str] = ()) -> None:
        self._loose: dict[str, tuple[str, re.Pattern[str]]] = {}
        self._strict: dict[str, tuple[str, re.Pattern[str]]] = {}
        for name, spellings in VOCABULARY.items():
            for spelling in spellings:
                if spelling.lstrip("=") not in _LIST_ONLY:
                    self._add(name, spelling.lstrip("="), strict=spelling.startswith("="))
        for name in extra:
            if _plain(name).lower() not in self._loose:
                self._add(name, name, strict=len(name) <= 3)
        letters = "|".join(sorted(_LIST_ONLY, key=len, reverse=True))
        self._listed = re.compile(rf"(?:^|[,/(]\s?|, (?:and|or) )({letters})(?=\s?(?:[,/)]|$))")

    def _add(self, name: str, spelling: str, strict: bool) -> None:
        key = _plain(spelling) if strict else _plain(spelling).lower()
        pattern = re.compile(rf"(?<![\w+#]){re.escape(key)}(?![\w+#])")
        (self._strict if strict else self._loose)[key] = (name, pattern)

    def find(self, text: str) -> list[str]:
        """Skill names in order of first appearance."""
        found: dict[str, None] = {}
        for names in self.find_lines([text]):
            found.update(dict.fromkeys(names))
        return list(found)

    def find_lines(self, lines: Iterable[str]) -> list[list[str]]:
        """The same for each line. Looking through the whole text first keeps this fast."""
        plain = [_plain(line) for line in lines]
        whole = "\n".join(plain)
        lowered = whole.lower()
        loose = [(key, *entry) for key, entry in self._loose.items() if key in lowered]
        strict = [(key, *entry) for key, entry in self._strict.items() if key in whole]
        return [self._find(line, loose, strict) for line in plain]

    def _find(
        self,
        line: str,
        loose: list[tuple[str, str, re.Pattern[str]]],
        strict: list[tuple[str, str, re.Pattern[str]]],
    ) -> list[str]:
        hits = []
        for text, entries in ((line.lower(), loose), (line, strict)):
            for key, name, pattern in entries:
                if key not in text:
                    continue
                hits += [(m.start(), -m.end(), name) for m in pattern.finditer(text)]
        hits += [(m.start(1), -m.end(1), m[1]) for m in self._listed.finditer(line)]
        found: dict[str, None] = {}
        reached = 0
        for start, negative_end, name in sorted(hits):
            if -negative_end <= reached:
                continue  # Part of a longer name, such as "SQL" in "SQL Server".
            if line.startswith("Excel", start) and re.match(r"Excel (?:in|at|as)\b", line[start:]):
                continue  # "Excel in a fast-paced team"
            reached = -negative_end
            found[name] = None
        return list(found)


def implied(names: Iterable[str]) -> dict[str, str]:
    """Skill -> the known skill that includes it."""
    result: dict[str, str] = {}
    for name in names:
        for other in _IMPLIES.get(name, ()):
            result.setdefault(other, name)
    return result


@lru_cache(maxsize=4)
def finder(extra: tuple[str, ...]) -> Finder:
    return Finder(extra)


def own_skills(entries: Iterable[str]) -> tuple[list[str], tuple[str, ...]]:
    """Normalise the profile's skill list. Returns the names, and those not in the vocabulary."""
    basic = finder(())
    names: dict[str, None] = {}
    custom: dict[str, None] = {}
    for entry in entries:
        for part in re.split(r"[(),;]", entry):
            text = part.strip()
            exact = _SPELLINGS.get(_plain(text).lower())
            known = [exact] if exact else basic.find(text)
            if known:
                names.update(dict.fromkeys(known))
            elif len(text) > 1 and not SOFT.search(text):
                names[text] = custom[text] = None
    return list(names), tuple(custom)
