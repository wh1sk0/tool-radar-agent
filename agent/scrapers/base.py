from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class RawItem:
    url: str
    title: str
    content: str
    source: str
    date_published: Optional[date] = None
