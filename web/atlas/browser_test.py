"""Exercise each captured native result and exact receipt download, including mobile."""
import hashlib
import json
from urllib.request import urlopen
import sys
from playwright.sync_api import sync_playwright


def main(base):
    with urlopen(base + "data/atlas.json", timeout=20) as result:
        experiments = json.load(result)
    with sync_playwright() as browser:
        chromium = browser.chromium.launch()
        page = chromium.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base, wait_until="networkidle")
        page.locator("#fixture").wait_for()
        for experiment in experiments:
            data = experiment["input"]
            solution = experiment["receipt"]["result"]["solution"]
            page.select_option("#fixture", experiment["id"])
            for i in range(data.get("scenarios", 1)):
                if data.get("scenarios"):
                    page.select_option("#scenario", str(i))
                power = solution["load"] if isinstance(solution["load"], list) else solution["load"]["power"]
                tariff = data["scenario_tariff"][i] if "scenarios" in data else data["tariff"]
                assert page.locator("#charge").inner_text() == str(sum(a*b for a,b in zip(power,tariff)))
                assert page.locator("#span").inner_text() == str(solution["makespan"]) + " slots"
                assert page.locator("#timeline tr").count() == data["n"] + 1
                assert page.locator("#timeline td.active").count() == sum(data["duration"])
                assert page.locator("#slots tr").count() == data["horizon"] + 1
                assert page.locator("#witness").inner_text() == "Verified"
            with page.expect_download() as info:
                page.locator("#receipt").click()
            with open(info.value.path(), "rb") as file:
                assert hashlib.sha256(file.read()).hexdigest() == experiment["file_sha256"]
        page.set_viewport_size({"width": 375, "height": 800})
        page.select_option("#fixture", "night")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert page.locator("#charge").is_visible()
        assert not errors, errors
        chromium.close()
    print("Native single/pool/shared schedules, every scenario tariff, timeline, exact receipt exports and mobile verified.")


if __name__ == "__main__":
    main(sys.argv[1])
