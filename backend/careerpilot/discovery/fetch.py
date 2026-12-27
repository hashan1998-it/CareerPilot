"""Polite, limited HTTP for the approved job sources only. Never fetches user-supplied URLs."""

import threading
import time
from dataclasses import dataclass, field
from functools import cached_property

import httpx

# Approved sources (docs/JOB_SOURCES.md) and the seconds to leave between requests to each.
# TopJobs, XpressJobs, ikman, LinkedIn, Indeed and Wellfound must not be added without permission.
HOSTS = {
    "itpro.lk": 10.0,
    "remoteok.com": 2.0,
    "weworkremotely.com": 2.0,
    "api.lever.co": 1.0,
    "api.smartrecruiters.com": 1.0,
    "boards-api.greenhouse.io": 1.0,
}
USER_AGENT = "job-feed-reader/1.0"
MAX_BYTES = 20 * 1024 * 1024
DEADLINE = 60.0
RETRY_AFTER_SECONDS = (5.0, 20.0)
MAX_WAIT = 60.0

transport: httpx.BaseTransport | None = None  # Replaced by tests, which never use the network.


class FetchError(Exception):
    """A source could not be read. The message is shown to the user."""


class NotFoundError(FetchError):
    pass


class Stopped(Exception):
    """CareerPilot is closing."""


@dataclass
class Fetcher:
    stop: threading.Event = field(default_factory=threading.Event)
    _next: dict[str, float] = field(default_factory=dict)

    @cached_property
    def _client(self) -> httpx.Client:
        """Made on first use: loading the certificates would slow down every start of the app."""
        return httpx.Client(
            transport=transport,
            timeout=20,
            follow_redirects=False,  # A redirect could lead away from the approved host.
            headers={"User-Agent": USER_AGENT},
        )

    def close(self) -> None:
        if "_client" in self.__dict__:
            self._client.close()

    def get(self, url: str, params: dict[str, str | int] | None = None) -> bytes:
        target = httpx.URL(url)
        if target.scheme != "https" or target.host not in HOSTS:
            raise FetchError("This address is not an approved job source.")
        for pause in (*RETRY_AFTER_SECONDS, None):
            self._wait_turn(target.host)
            retry_after = None
            try:
                with self._client.stream("GET", target, params=params) as response:
                    status = response.status_code
                    if status == 200:
                        return _read(response)
                    retry_after = response.headers.get("retry-after")
            except httpx.TransportError:
                problem = "The site did not respond."
            else:
                if status in (404, 410):
                    raise NotFoundError("The site no longer has this address.")
                if status != 429 and status < 500:
                    raise FetchError(f"The site refused the request (code {status}).")
                problem = f"The site is busy or has a problem (code {status})."
            if pause is None:
                break
            if retry_after and retry_after.isdigit():
                if int(retry_after) > MAX_WAIT:
                    break
                pause = max(pause, float(retry_after))
            self._sleep(pause)
        raise FetchError(problem)

    def _wait_turn(self, host: str) -> None:
        now = time.monotonic()
        self._sleep(self._next.get(host, now) - now)
        self._next[host] = time.monotonic() + HOSTS[host]

    def _sleep(self, seconds: float) -> None:
        if self.stop.wait(max(seconds, 0)):
            raise Stopped


def _read(response: httpx.Response) -> bytes:
    started = time.monotonic()
    data = bytearray()
    for chunk in response.iter_bytes():
        data += chunk
        if len(data) > MAX_BYTES:
            raise FetchError("The reply was too large.")
        if time.monotonic() - started > DEADLINE:
            raise FetchError("The site was too slow.")
    return bytes(data)


def parse_error() -> FetchError:
    return FetchError("The reply was not in the expected format.")
