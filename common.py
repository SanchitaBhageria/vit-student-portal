"""Shared constants and small helpers."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

SUBJECTS = ["Mathematics", "Literature", "Computer Science", "Physics", "Chemistry",
            "Electronics", "Mechanical", "General Interest", "Other"]

OUTLET_TYPES = ["Mess", "Canteen", "Restaurant / Cafe", "Vending machine", "Snack / Coffee counter"]

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def now_ist():
    return datetime.now(IST)


def stamp():
    """Timestamp string used for 'last updated' fields."""
    return now_ist().strftime("%Y-%m-%d %H:%M")
