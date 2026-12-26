"""Refresh the "Harrogate · Weather" page: see lh_weather.py for the rules.

    python3 refresh_harrogate.py page.html harrogate.json out.html

weather-template/areas/harrogate/refresh.json names this file (mode "page_script"), so
weather-template/refresh_data.py calls refresh(page, src, now) on the current page.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lh_weather  # noqa: E402

AREA = "harrogate"


def refresh(html, src, now):
    return lh_weather.refresh(AREA, html, src, now)


if __name__ == "__main__":
    sys.exit(lh_weather.main(AREA, sys.argv))
