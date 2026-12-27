"""Synthetic job feeds in the same shape as the real ones. All jobs and employers are invented."""

import html
import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx

NOW = datetime.now(UTC).replace(microsecond=0)
DAY = timedelta(days=1)


def itpro_item(number, title, company="Example Tech (Pvt) Ltd", place="Colombo", body="", age=1):
    url = f"https://itpro.lk/job/{number}/synthetic/"
    body = body or f"<p>Synthetic advert for {title}.</p><ul><li>Python</li><li>SQL</li></ul>"
    return f"""<item><title>{html.escape(title)} at {html.escape(company)}</title>
    <link>{url}</link><guid>{url}</guid><description>Location: {place}</description>
    <content:encoded><![CDATA[<strong>Company:</strong> {company}<br>
    <strong>Job Type:</strong> Full-time<br><br><strong>Description:</strong><br>{body}<br><br>
    <a href="{url}">Apply for this job</a>]]></content:encoded>
    <pubDate>{format_datetime(NOW - age * DAY)}</pubDate>
    <dc:creator>{html.escape(company)}</dc:creator></item>"""


def rss(*items):
    return (
        '<?xml version="1.0" encoding="utf-8"?><rss version="2.0" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
        f"{''.join(items)}</channel></rss>"
    )


def wwr_item(slug, heading, region="Anywhere in the World", expires=20, countries=""):
    url = f"https://weworkremotely.com/remote-jobs/{slug}"
    return f"""<item><title>{heading}</title><region>{region}</region>
    <country>{countries}</country><type>Full-Time</type>
    <description>&lt;p&gt;Synthetic &amp;amp; remote&lt;/p&gt;</description>
    <pubDate>{format_datetime(NOW - DAY)}</pubDate>
    <expires_at>{format_datetime(NOW + expires * DAY)}</expires_at>
    <guid>{url}</guid><link>{url}?utm_source=rss</link></item>"""


def remoteok_job(number, title, company="Example Remote", location="Worldwide", **extra):
    return {
        "id": str(number),
        "position": title,
        "company": company,
        "location": location,
        "date": (NOW - 2 * DAY).isoformat(),
        "description": "<p>It hasn\u00e2\u0080\u0099t changed</p>",
        "salary_min": 0,
        "salary_max": 0,
        "url": f"https://remoteOK.com/remote-jobs/{number}",
    } | extra


def lever_job(number, title, location="Colombo", country="LK", **extra):
    return {
        "id": f"synthetic-{number}",
        "text": title,
        "country": country,
        "workplaceType": "hybrid",
        "categories": {"location": location, "commitment": "Full Time"},
        "createdAt": int((NOW - 3 * DAY).timestamp() * 1000),
        "description": "<div><h1>About the Role</h1><p>Synthetic role.</p></div>",
        "lists": [{"text": "You bring", "content": "<li>Care</li>"}],
        "additional": "",
        "hostedUrl": f"https://jobs.lever.co/example/synthetic-{number}",
    } | extra


def greenhouse_job(number, title, location="Sri Lanka"):
    return {
        "id": number,
        "title": title,
        "location": {"name": location},
        "absolute_url": f"https://job-boards.greenhouse.io/example/jobs/{number}",
        "first_published": (NOW - 4 * DAY).isoformat(),
        "application_deadline": None,
        "content": html.escape("<p>Synthetic <strong>Greenhouse</strong> role</p>"),
    }


def smart_job(number, title, remote=False):
    return {
        "id": str(number),
        "name": title,
        "releasedDate": "2026-12-21T06:38:21.679Z",
        "location": {
            "city": "Colombo", "country": "lk", "remote": remote, "hybrid": False,
            "fullLocation": "Colombo, Western Province, Sri Lanka",
        },
        "typeOfEmployment": {"label": "Full-time"},
    }  # fmt: skip


def smart_detail(job):
    return job | {
        "postingUrl": f"https://jobs.smartrecruiters.com/Example/{job['id']}",
        "jobAd": {
            "sections": {
                "companyDescription": {"title": "Company Description", "text": "<p>Invented</p>"},
                "jobDescription": {"title": "Job Description", "text": "<p>Do things</p>"},
            }
        },
    }


class FakeSites:
    """Answers like the job sites. Tests change `replies` or raise problems by host."""

    def __init__(self):
        self.requests = []
        self.itpro = [
            itpro_item(1, "Software Engineer"),
            itpro_item(2, "QA Engineer & Tester", place="Remote"),
        ]
        self.wwr = [wwr_item("a", "Example Remote: Data Analyst")]
        self.remoteok = [remoteok_job(1, "Data Engineer", location="US Only")]
        self.lever = {"dijital-team-pty-ltd": [lever_job(1, "Accountant")]}
        self.smart = {"IFS1": [smart_job(1, "Consultant")]}
        self.greenhouse = {"infuse": [greenhouse_job(1, "Deal Desk Specialist")]}
        self.override = {}

    def __call__(self, request):
        self.requests.append(request)
        host, path = request.url.host, request.url.path
        if host in self.override:
            reply = self.override[host]
            reply = reply(request) if callable(reply) else reply
            if isinstance(reply, Exception):
                raise reply
            return reply
        if host == "itpro.lk":
            return httpx.Response(200, text=rss(*self.itpro))
        if host == "weworkremotely.com":
            return httpx.Response(200, text=rss(*self.wwr))
        if host == "remoteok.com":
            return httpx.Response(200, json=[{"legal": "Link back"}, *self.remoteok])
        if host == "api.lever.co":
            jobs = self.lever.get(path.split("/")[-1], [])
            skip = int(request.url.params["skip"])
            return httpx.Response(200, json=jobs[skip : skip + 100])
        if host == "api.smartrecruiters.com":
            _, _, _, board, _, *job = path.split("/")
            jobs = self.smart.get(board, [])
            if job:
                match = [item for item in jobs if item["id"] == job[0]]
                return httpx.Response(200, json=smart_detail(match[0]))
            offset = int(request.url.params["offset"])
            return httpx.Response(
                200, json={"totalFound": len(jobs), "content": jobs[offset : offset + 100]}
            )
        if host == "boards-api.greenhouse.io":
            return httpx.Response(200, json={"jobs": self.greenhouse.get(path.split("/")[-2], [])})
        raise AssertionError(f"Unexpected request to {json.dumps(host)}")

    def count(self, host):
        return sum(request.url.host == host for request in self.requests)
