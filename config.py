# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

import os
from dotenv import load_dotenv

load_dotenv()


def _ids(v: str) -> set[int]:
    return {int(x) for x in v.replace(" ", "").split(",") if x.strip().isdigit()}


TOKEN = os.getenv("DISCORD_TOKEN", "")
DEFAULT_PREFIX = os.getenv("DEFAULT_PREFIX", "+")
OWNER_IDS = _ids(os.getenv("OWNER_IDS", ""))
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://dsc.gg/vestrlbot")
LOGO_URL = os.getenv("LOGO_URL", "")
BANNER_URL = os.getenv("BANNER_URL", "")
PRIVACY_URL = os.getenv("PRIVACY_URL", "")
TERMS_URL = os.getenv("TERMS_URL", "")
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "")

AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")

BOT_NAME = "ZarKs"
COLOR = 0x9333EA
CREDITS = "FerenX Development"
# Markdown heading for each category line on the help home page. "" = compact (no gap),
# "### " = bigger emojis but much more spacing between lines. TITLE_HEADING is the category page title.
HOME_HEADING = ""
TITLE_HEADING = "## "

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
