from .base import ATSAdapter, RawJob, strip_html
from .greenhouse import GreenhouseAdapter
from .lever import LeverAdapter
from .ashby import AshbyAdapter
from .workable import WorkableAdapter
from .smartrecruiters import SmartRecruitersAdapter
from .personio import PersonioAdapter
from .recruitee import RecruiteeAdapter
from .custom import CustomAdapter, add_portal, custom_adapter, load_portals, remove_portal

ADAPTERS: dict[str, ATSAdapter] = {
    "greenhouse": GreenhouseAdapter(),
    "lever": LeverAdapter(),
    "ashby": AshbyAdapter(),
    "workable": WorkableAdapter(),
    "smartrecruiters": SmartRecruitersAdapter(),
    "personio": PersonioAdapter(),
    "recruitee": RecruiteeAdapter(),
}


def resolve_adapter(name: str) -> ATSAdapter | None:
    return ADAPTERS.get(name) or custom_adapter(name)


__all__ = [
    "ADAPTERS",
    "ATSAdapter",
    "CustomAdapter",
    "RawJob",
    "add_portal",
    "custom_adapter",
    "load_portals",
    "remove_portal",
    "resolve_adapter",
    "strip_html",
]
